"""Windows adapters for system-wide foreground program launch tracking."""

from __future__ import annotations

import ctypes
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

from desktop_tidy.services.program_usage_monitor import (
    ProcessStartEvent,
    ProgramLaunch,
    ProgramWindowInfo,
    WindowsProgramUsageMonitor,
)


class WindowsProcessSnapshotSource:
    """Detect newly-created processes by polling Toolhelp snapshots."""

    def __init__(
        self,
        *,
        snapshotter: Callable[[], dict[int, tuple[int, str]]] | None = None,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if snapshotter is None and sys.platform != "win32":
            raise RuntimeError("Windows process snapshots are unavailable")
        self._snapshotter = snapshotter or snapshot_windows_processes
        self._sleeper = sleeper
        self._known_process_ids = set(self._snapshotter())
        self._pending: list[ProcessStartEvent] = []
        self._closed = False

    def next_event(self, timeout_ms: int) -> ProcessStartEvent | None:
        if self._closed:
            return None
        if self._pending:
            return self._pending.pop(0)
        self._sleeper(max(0, int(timeout_ms)) / 1000.0)
        current = self._snapshotter()
        new_process_ids = sorted(set(current) - self._known_process_ids)
        self._known_process_ids = set(current)
        self._pending.extend(
            ProcessStartEvent(
                process_id=process_id,
                session_id=int(current[process_id][0]),
                process_name=str(current[process_id][1] or ""),
            )
            for process_id in new_process_ids
        )
        return self._pending.pop(0) if self._pending else None

    def close(self) -> None:
        self._closed = True
        self._pending.clear()


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def snapshot_windows_processes() -> dict[int, tuple[int, str]]:
    """Return PID -> (session ID, executable name) without admin privileges."""

    if sys.platform != "win32":
        raise RuntimeError("Windows process snapshots are unavailable")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_snapshot = kernel32.CreateToolhelp32Snapshot
    create_snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    create_snapshot.restype = wintypes.HANDLE
    process_first = kernel32.Process32FirstW
    process_first.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    process_first.restype = wintypes.BOOL
    process_next = kernel32.Process32NextW
    process_next.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    process_next.restype = wintypes.BOOL
    process_session = kernel32.ProcessIdToSessionId
    process_session.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    process_session.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL

    snapshot = create_snapshot(0x00000002, 0)
    invalid_handle = ctypes.c_void_p(-1).value
    if not snapshot or int(snapshot) == invalid_handle:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot failed")
    processes: dict[int, tuple[int, str]] = {}
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        if not process_first(snapshot, ctypes.byref(entry)):
            error = ctypes.get_last_error()
            if error == 18:
                return processes
            raise OSError(error, "Process32FirstW failed")
        while True:
            process_id = int(entry.th32ProcessID)
            session_id = wintypes.DWORD()
            if process_id > 0 and process_session(
                process_id,
                ctypes.byref(session_id),
            ):
                processes[process_id] = (int(session_id.value), str(entry.szExeFile))
            if not process_next(snapshot, ctypes.byref(entry)):
                break
        return processes
    finally:
        close_handle(snapshot)


class WindowsProgramInspector:
    """Resolve a process executable and confirm that it owns a visible window."""

    def __init__(
        self,
        *,
        executable_resolver: Callable[[int], Path | None] | None = None,
        visible_window_checker: Callable[[int], bool] | None = None,
        display_name_resolver: Callable[[Path], str] | None = None,
    ) -> None:
        self._executable_resolver = executable_resolver or resolve_process_executable
        self._visible_window_checker = (
            visible_window_checker or has_visible_top_level_window
        )
        self._display_name_resolver = display_name_resolver or program_display_name

    def inspect(self, process_id: int) -> ProgramWindowInfo | None:
        executable = self._executable_resolver(int(process_id))
        if executable is None:
            return None
        path = Path(executable)
        return ProgramWindowInfo(
            executable=path,
            display_name=self._display_name_resolver(path) or path.stem,
            has_visible_window=bool(self._visible_window_checker(int(process_id))),
        )


def current_windows_session_id() -> int:
    if sys.platform != "win32":
        raise RuntimeError("Windows session lookup is unavailable")
    session_id = wintypes.DWORD()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel32.ProcessIdToSessionId(os.getpid(), ctypes.byref(session_id)):
        raise OSError(ctypes.get_last_error(), "ProcessIdToSessionId failed")
    return int(session_id.value)


def resolve_process_executable(process_id: int) -> Path | None:
    if sys.platform != "win32":
        return None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    open_process.restype = wintypes.HANDLE
    query_name = kernel32.QueryFullProcessImageNameW
    query_name.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    query_name.restype = wintypes.BOOL
    close_handle = kernel32.CloseHandle
    close_handle.argtypes = [wintypes.HANDLE]
    close_handle.restype = wintypes.BOOL
    handle = open_process(0x1000, False, int(process_id))
    if not handle:
        return None
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if not query_name(handle, 0, buffer, ctypes.byref(size)):
            return None
        return Path(buffer.value).resolve()
    finally:
        close_handle(handle)


def has_visible_top_level_window(process_id: int) -> bool:
    if sys.platform != "win32":
        return False
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found = False
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def inspect_window(window: int, _parameter: int) -> bool:
        nonlocal found
        owner_process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner_process_id))
        if int(owner_process_id.value) != int(process_id):
            return True
        if not user32.IsWindowVisible(window) or user32.GetWindow(window, 4):
            return True
        if user32.GetWindowLongW(window, -20) & 0x00000080:
            return True
        rectangle = wintypes.RECT()
        if not user32.GetWindowRect(window, ctypes.byref(rectangle)):
            return True
        if rectangle.right <= rectangle.left or rectangle.bottom <= rectangle.top:
            return True
        if _window_is_cloaked(window):
            return True
        found = True
        return False

    callback = callback_type(inspect_window)
    user32.EnumWindows(callback, 0)
    return found


def _window_is_cloaked(window: int) -> bool:
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        cloaked = wintypes.DWORD()
        result = dwmapi.DwmGetWindowAttribute(
            window,
            14,
            ctypes.byref(cloaked),
            ctypes.sizeof(cloaked),
        )
        return result == 0 and bool(cloaked.value)
    except (AttributeError, OSError):
        return False


def program_display_name(executable: Path) -> str:
    try:
        import win32api  # type: ignore[import-not-found]

        translations = win32api.GetFileVersionInfo(
            str(executable),
            r"\VarFileInfo\Translation",
        )
        for language, codepage in translations or []:
            prefix = f"\\StringFileInfo\\{language:04x}{codepage:04x}"
            for field in ("ProductName", "FileDescription"):
                value = win32api.GetFileVersionInfo(
                    str(executable),
                    f"{prefix}\\{field}",
                )
                if str(value or "").strip():
                    return str(value).strip()
    except Exception:
        pass
    return executable.stem


def create_windows_program_usage_monitor(
    on_launch: Callable[[ProgramLaunch], None],
    *,
    on_status: Callable[[str], None] | None = None,
) -> WindowsProgramUsageMonitor:
    inspector = WindowsProgramInspector()
    return WindowsProgramUsageMonitor(
        on_launch,
        on_status=on_status,
        source_factory=WindowsProcessSnapshotSource,
        inspector=inspector.inspect,
        current_session_id=current_windows_session_id(),
        own_executable=Path(sys.executable),
    )
