"""Launch the packaged executable in isolation and clean its full process tree."""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Callable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from desktop_tidy.services.startup import DISABLE_STARTUP_REGISTRATION_ENV
from scripts.windows_processes import (
    ProcessQueryError,
    WindowsProcessManager,
    executable_paths_match,
    stop_processes_until_absent,
)

PROCESS_NAME = "DesktopCleaner.exe"
ERROR_MARKERS = (
    "Traceback (most recent call last)",
    " ERROR ",
    "Could not parse stylesheet",
)


class SmokeTestError(RuntimeError):
    """Raised when the packaged executable does not pass its smoke test."""


class SmokeCleanupError(SmokeTestError):
    """Raised when a smoke process remains alive; temp evidence is retained."""


def visible_qt_python_probe_pids() -> list[int]:
    """Return visible top-level Qt windows left by ad hoc Python GUI probes."""

    if sys.platform != "win32":
        return []

    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(
        wintypes.BOOL,
        wintypes.HWND,
        wintypes.LPARAM,
    )
    pids: set[int] = set()

    def inspect_window(hwnd, _lparam) -> bool:
        if not user32.IsWindowVisible(hwnd):
            return True

        title_length = user32.GetWindowTextLengthW(hwnd)
        if title_length <= 0:
            return True
        title_buffer = ctypes.create_unicode_buffer(title_length + 1)
        user32.GetWindowTextW(hwnd, title_buffer, len(title_buffer))
        if title_buffer.value.strip().casefold() not in {"python", "pythonw"}:
            return True

        class_buffer = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, class_buffer, len(class_buffer))
        window_class = class_buffer.value.casefold()
        if not window_class.startswith("qt") or "qwindow" not in window_class:
            return True

        process_id = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        if process_id.value:
            pids.add(int(process_id.value))
        return True

    callback = callback_type(inspect_window)
    if not user32.EnumWindows(callback, 0):
        raise SmokeTestError("could not enumerate visible windows before smoke test")
    return sorted(pids)


def _file_fingerprint(path: Path) -> str | None:
    if not path.exists():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scan_logs(log_dir: Path) -> None:
    for log_path in sorted(log_dir.glob("*.log")):
        text = log_path.read_text(encoding="utf-8", errors="replace")
        for marker in ERROR_MARKERS:
            if marker in text:
                raise SmokeTestError(
                    f"smoke log contains {marker.strip()!r}: {log_path.name}"
                )


def run_smoke_session(
    artifact: Path,
    local_app_data: Path,
    *,
    process_manager=None,
    launcher: Callable[..., object] = subprocess.Popen,
    probe_window_detector: Callable[[], Sequence[int]] = visible_qt_python_probe_pids,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    startup_timeout: float = 15.0,
    stable_seconds: float = 5.0,
    poll_interval: float = 0.2,
) -> None:
    """Run one isolated smoke session and always clean all owned processes."""

    artifact = Path(artifact).resolve()
    if not artifact.is_file() or artifact.stat().st_size == 0:
        raise SmokeTestError(f"artifact is missing or empty: {artifact}")

    manager = process_manager or WindowsProcessManager()
    preexisting = manager.list_by_name(PROCESS_NAME)
    if preexisting:
        pids = ", ".join(str(process.pid) for process in preexisting)
        raise SmokeTestError(
            f"DesktopCleaner is already running (PID {pids}); smoke test aborted"
        )

    probe_pids = sorted({int(pid) for pid in probe_window_detector() if int(pid) > 0})
    if probe_pids:
        pids = ", ".join(str(pid) for pid in probe_pids)
        raise SmokeTestError(
            f"visible Qt Python test/probe window detected (PID {pids}); "
            "close it before running the smoke test"
        )

    local_app_data = Path(local_app_data)
    local_app_data.mkdir(parents=True, exist_ok=True)
    app_dir = local_app_data / "DesktopCleaner"
    config_path = app_dir / "config.json"
    log_path = app_dir / "logs" / "desktop-cleaner.log"
    runtime_temp = local_app_data / "runtime-temp"
    runtime_temp.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["LOCALAPPDATA"] = str(local_app_data)
    environment["TEMP"] = str(runtime_temp)
    environment["TMP"] = str(runtime_temp)
    environment[DISABLE_STARTUP_REGISTRATION_ENV] = "1"

    launched_pid: int | None = None
    owned_pids: set[int] = set()
    primary_error: BaseException | None = None
    try:
        launched = launcher(
            [str(artifact)],
            env=environment,
            cwd=str(artifact.parent),
        )
        launched_pid = int(getattr(launched, "pid"))
        owned_pids.add(launched_pid)
        deadline = monotonic() + startup_timeout
        stable_since: float | None = None
        child_seen = False

        while True:
            now = monotonic()
            current = manager.list_by_name(PROCESS_NAME)
            matching = []
            for process in current:
                belongs_to_session = (
                    process.pid in owned_pids
                    or process.parent_pid in owned_pids
                    or executable_paths_match(process.executable_path, artifact)
                )
                if not belongs_to_session:
                    continue
                if process.pid != launched_pid and process.parent_pid in owned_pids:
                    child_seen = True
                owned_pids.add(process.pid)
                matching.append(process)

            ready = bool(matching) and child_seen and config_path.exists() and log_path.exists()
            if ready:
                stable_since = stable_since if stable_since is not None else now
                if now - stable_since >= stable_seconds:
                    break
            else:
                stable_since = None

            if now >= deadline:
                missing = []
                if not matching:
                    missing.append("running process")
                if not child_seen:
                    missing.append("PyInstaller child process")
                if not config_path.exists():
                    missing.append("isolated config")
                if not log_path.exists():
                    missing.append("startup log")
                raise SmokeTestError(
                    "smoke startup timed out waiting for " + ", ".join(missing)
                )
            sleep(poll_interval)

        _scan_logs(log_path.parent)
    except BaseException as exc:
        primary_error = exc
    finally:
        if launched_pid is not None:
            try:
                stop_processes_until_absent(
                    manager,
                    name=PROCESS_NAME,
                    target_path=artifact,
                    owned_pids=owned_pids,
                    timeout=15.0,
                    poll_interval=poll_interval,
                    monotonic=monotonic,
                    sleep=sleep,
                )
            except ProcessQueryError as exc:
                raise SmokeCleanupError(str(exc)) from exc

    if primary_error is not None:
        raise primary_error


def run_isolated_smoke(
    artifact: Path,
    *,
    make_temp_dir: Callable[[], Path | str] | None = None,
    remove_tree: Callable[[Path], None] = shutil.rmtree,
    session_runner: Callable[..., None] = run_smoke_session,
    real_local_app_data: Path | None = None,
    process_manager=None,
    startup_timeout: float = 15.0,
    stable_seconds: float = 5.0,
) -> None:
    """Protect real config and retain temp evidence only when cleanup is unsafe."""

    artifact = Path(artifact).resolve()
    real_root = Path(
        real_local_app_data
        if real_local_app_data is not None
        else os.environ.get("LOCALAPPDATA") or Path.home()
    )
    real_config = real_root / "DesktopCleaner" / "config.json"
    before = _file_fingerprint(real_config)
    workspace = Path(
        make_temp_dir()
        if make_temp_dir is not None
        else tempfile.mkdtemp(prefix="desktop-cleaner-smoke-")
    )

    error: BaseException | None = None
    try:
        session_runner(
            artifact,
            workspace,
            process_manager=process_manager,
            startup_timeout=startup_timeout,
            stable_seconds=stable_seconds,
        )
    except SmokeCleanupError as exc:
        raise SmokeCleanupError(
            f"{exc}; temp data retained at {workspace}"
        ) from exc
    except BaseException as exc:
        error = exc

    remove_tree(workspace)
    after = _file_fingerprint(real_config)
    if after != before:
        raise SmokeTestError("real DesktopCleaner configuration changed during smoke test")
    if error is not None:
        raise error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifact",
        type=Path,
        default=Path("dist/DesktopCleaner.exe"),
    )
    parser.add_argument("--startup-timeout", type=float, default=15.0)
    parser.add_argument("--stable-seconds", type=float, default=5.0)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        run_isolated_smoke(
            args.artifact,
            startup_timeout=args.startup_timeout,
            stable_seconds=args.stable_seconds,
        )
    except (OSError, ProcessQueryError, SmokeTestError) as exc:
        print(f"[smoke] {exc}", file=sys.stderr)
        return 1
    print("[smoke] DesktopCleaner.exe remained stable and exited cleanly.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
