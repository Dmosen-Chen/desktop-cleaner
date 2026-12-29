"""Threaded program-launch monitoring with injectable Windows boundaries."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Protocol

from desktop_tidy.services.logging_setup import get_logger, log_exception


@dataclass(frozen=True)
class ProcessStartEvent:
    process_id: int
    session_id: int
    process_name: str


@dataclass(frozen=True)
class ProgramWindowInfo:
    executable: Path
    display_name: str
    has_visible_window: bool


@dataclass(frozen=True)
class ProgramLaunch:
    executable: Path
    display_name: str
    launched_at: datetime


class ProcessStartSource(Protocol):
    def next_event(self, timeout_ms: int) -> ProcessStartEvent | None: ...

    def close(self) -> None: ...


class ProgramLaunchPolicy:
    """Filter process events and collapse multi-process launch bursts."""

    _EXCLUDED_EXECUTABLES = {
        "applicationframehost.exe",
        "conhost.exe",
        "crashpad_handler.exe",
        "desktopcleaner.exe",
        "dwm.exe",
        "explorer.exe",
        "msiexec.exe",
        "runtimebroker.exe",
        "searchhost.exe",
        "shellexperiencehost.exe",
        "sihost.exe",
        "startmenuexperiencehost.exe",
        "svchost.exe",
        "taskhostw.exe",
    }
    _EXCLUDED_NAME_PARTS = (
        "crashreport",
        "installer",
        "setup",
        "unins",
        "update",
        "updater",
    )

    def __init__(
        self,
        *,
        current_session_id: int,
        own_executable: Path | None = None,
        dedupe_seconds: float = 30.0,
    ) -> None:
        self.current_session_id = int(current_session_id)
        self.own_executable = (
            self._canonical_path(own_executable) if own_executable is not None else ""
        )
        self.dedupe_seconds = max(0.0, float(dedupe_seconds))
        self._last_emitted: dict[str, float] = {}

    def accepts_session(self, event: ProcessStartEvent) -> bool:
        return int(event.session_id) == self.current_session_id

    def accept(
        self,
        event: ProcessStartEvent,
        info: ProgramWindowInfo,
        *,
        observed_at: float,
        launched_at: datetime | None = None,
    ) -> ProgramLaunch | None:
        if not self.accepts_session(event) or not info.has_visible_window:
            return None
        executable = Path(info.executable).resolve()
        if executable.suffix.casefold() != ".exe":
            return None
        process_name = (event.process_name or executable.name).casefold()
        executable_name = executable.name.casefold()
        if is_program_usage_noise(process_name, executable_name):
            return None
        key = self._canonical_path(executable)
        if self.own_executable and key == self.own_executable:
            return None
        previous = self._last_emitted.get(key)
        if previous is not None and observed_at - previous < self.dedupe_seconds:
            return None
        self._last_emitted[key] = observed_at
        occurred_at = launched_at or datetime.now(timezone.utc)
        if occurred_at.tzinfo is None:
            occurred_at = occurred_at.astimezone()
        return ProgramLaunch(
            executable=executable,
            display_name=info.display_name.strip() or executable.stem,
            launched_at=occurred_at,
        )

    @staticmethod
    def _canonical_path(path: Path) -> str:
        return os.path.normcase(os.path.normpath(str(Path(path).resolve()))).casefold()


def is_program_usage_noise(*names: str) -> bool:
    normalized = [str(name or "").casefold() for name in names]
    return any(
        name in ProgramLaunchPolicy._EXCLUDED_EXECUTABLES
        or any(part in name for part in ProgramLaunchPolicy._EXCLUDED_NAME_PARTS)
        for name in normalized
    )


class WindowsProgramUsageMonitor:
    """Confirm process starts as visible programs on a stoppable worker thread."""

    def __init__(
        self,
        on_launch: Callable[[ProgramLaunch], None],
        *,
        on_status: Callable[[str], None] | None = None,
        source_factory: Callable[[], ProcessStartSource],
        inspector: Callable[[int], ProgramWindowInfo | None],
        current_session_id: int,
        own_executable: Path | None = None,
        poll_interval_seconds: float = 0.25,
        confirmation_timeout_seconds: float = 8.0,
        dedupe_seconds: float = 30.0,
    ) -> None:
        self._on_launch = on_launch
        self._on_status = on_status or (lambda _status: None)
        self._source_factory = source_factory
        self._inspector = inspector
        self._poll_interval = max(0.01, float(poll_interval_seconds))
        self._confirmation_timeout = max(
            self._poll_interval,
            float(confirmation_timeout_seconds),
        )
        self._policy = ProgramLaunchPolicy(
            current_session_id=current_session_id,
            own_executable=own_executable,
            dedupe_seconds=dedupe_seconds,
        )
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.is_running:
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="DesktopCleanerProgramUsage",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout: float = 2.0) -> None:
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(max(0.0, float(timeout)))

    def _run(self) -> None:
        source: ProcessStartSource | None = None
        pending: dict[int, tuple[ProcessStartEvent, float]] = {}
        try:
            source = self._source_factory()
            self._notify_status("active")
            while not self._stop_event.is_set():
                event = source.next_event(int(self._poll_interval * 1000))
                now = time.monotonic()
                if event is not None and self._policy.accepts_session(event):
                    pending[event.process_id] = (
                        event,
                        now + self._confirmation_timeout,
                    )
                for process_id, (candidate, deadline) in list(pending.items()):
                    info = self._inspector(process_id)
                    if info is not None and info.has_visible_window:
                        launch = self._policy.accept(
                            candidate,
                            info,
                            observed_at=now,
                        )
                        if launch is not None:
                            self._on_launch(launch)
                        pending.pop(process_id, None)
                    elif now >= deadline:
                        pending.pop(process_id, None)
        except Exception as exc:
            self._notify_status("unavailable")
            log_exception("program usage monitor unavailable", exc)
        finally:
            if source is not None:
                try:
                    source.close()
                except Exception as exc:
                    get_logger().warning(
                        "program usage event source cleanup failed: %s",
                        type(exc).__name__,
                    )

    def _notify_status(self, status: str) -> None:
        try:
            self._on_status(status)
        except Exception as exc:
            get_logger().warning(
                "program usage status callback failed: %s",
                type(exc).__name__,
            )
