from __future__ import annotations

import threading
import time
import unittest
from pathlib import Path

from desktop_tidy.services.program_usage import (
    ProcessStartEvent,
    ProgramLaunch,
    ProgramLaunchPolicy,
    ProgramWindowInfo,
    WindowsProgramUsageMonitor,
)


class _FakeProcessStartSource:
    def __init__(self, events: list[ProcessStartEvent]) -> None:
        self.events = list(events)
        self.closed = False

    def next_event(self, timeout_ms: int) -> ProcessStartEvent | None:
        if self.events:
            return self.events.pop(0)
        time.sleep(min(0.01, timeout_ms / 1000))
        return None

    def close(self) -> None:
        self.closed = True


class ProgramUsageMonitorTests(unittest.TestCase):
    def test_policy_filters_non_programs_other_sessions_and_background_helpers(self) -> None:
        own_path = Path(r"C:\Apps\DesktopCleaner.exe")
        policy = ProgramLaunchPolicy(
            current_session_id=4,
            own_executable=own_path,
            dedupe_seconds=30,
        )
        visible_app = ProgramWindowInfo(Path(r"C:\Apps\Editor.exe"), "Editor", True)

        self.assertIsNotNone(
            policy.accept(ProcessStartEvent(10, 4, "Editor.exe"), visible_app, observed_at=100.0)
        )
        self.assertIsNone(
            policy.accept(ProcessStartEvent(11, 5, "Editor.exe"), visible_app, observed_at=140.0)
        )
        self.assertIsNone(
            policy.accept(
                ProcessStartEvent(12, 4, "DesktopCleaner.exe"),
                ProgramWindowInfo(own_path, "DesktopCleaner", True),
                observed_at=140.0,
            )
        )
        self.assertIsNone(
            policy.accept(
                ProcessStartEvent(13, 4, "explorer.exe"),
                ProgramWindowInfo(Path(r"C:\Windows\explorer.exe"), "Explorer", True),
                observed_at=140.0,
            )
        )
        self.assertIsNone(
            policy.accept(
                ProcessStartEvent(14, 4, "app-updater.exe"),
                ProgramWindowInfo(Path(r"C:\Apps\app-updater.exe"), "Updater", True),
                observed_at=140.0,
            )
        )
        self.assertIsNone(
            policy.accept(
                ProcessStartEvent(15, 4, "viewer.exe"),
                ProgramWindowInfo(Path(r"C:\Apps\viewer.exe"), "Viewer", False),
                observed_at=140.0,
            )
        )
        self.assertIsNone(
            policy.accept(
                ProcessStartEvent(16, 4, "notes.pdf"),
                ProgramWindowInfo(Path(r"C:\Files\notes.pdf"), "Notes", True),
                observed_at=140.0,
            )
        )

    def test_policy_deduplicates_multi_process_launches_for_thirty_seconds(self) -> None:
        policy = ProgramLaunchPolicy(current_session_id=4, dedupe_seconds=30)
        info = ProgramWindowInfo(Path(r"C:\Apps\Browser.exe"), "Browser", True)

        first = policy.accept(ProcessStartEvent(20, 4, "Browser.exe"), info, observed_at=100.0)
        duplicate = policy.accept(
            ProcessStartEvent(21, 4, "Browser.exe"), info, observed_at=129.9
        )
        later = policy.accept(ProcessStartEvent(22, 4, "Browser.exe"), info, observed_at=130.0)

        self.assertIsInstance(first, ProgramLaunch)
        self.assertIsNone(duplicate)
        self.assertIsInstance(later, ProgramLaunch)

    def test_monitor_waits_for_visible_window_and_stops_source_cleanly(self) -> None:
        source = _FakeProcessStartSource([ProcessStartEvent(30, 4, "Editor.exe")])
        inspections = [
            ProgramWindowInfo(Path(r"C:\Apps\Editor.exe"), "Editor", False),
            ProgramWindowInfo(Path(r"C:\Apps\Editor.exe"), "Editor", True),
        ]
        launched: list[ProgramLaunch] = []
        statuses: list[str] = []
        ready = threading.Event()

        def inspect(_process_id: int) -> ProgramWindowInfo | None:
            if inspections:
                return inspections.pop(0)
            return ProgramWindowInfo(Path(r"C:\Apps\Editor.exe"), "Editor", True)

        def on_launch(launch: ProgramLaunch) -> None:
            launched.append(launch)
            ready.set()

        monitor = WindowsProgramUsageMonitor(
            on_launch,
            on_status=statuses.append,
            source_factory=lambda: source,
            inspector=inspect,
            current_session_id=4,
            poll_interval_seconds=0.01,
            confirmation_timeout_seconds=0.2,
        )

        monitor.start()
        self.assertTrue(ready.wait(1.0))
        monitor.stop(timeout=1.0)

        self.assertEqual([entry.display_name for entry in launched], ["Editor"])
        self.assertIn("active", statuses)
        self.assertTrue(source.closed)
        self.assertFalse(monitor.is_running)

    def test_monitor_reports_unavailable_when_event_source_cannot_start(self) -> None:
        statuses: list[str] = []
        attempted = threading.Event()

        def fail_source() -> _FakeProcessStartSource:
            attempted.set()
            raise RuntimeError("WMI unavailable")

        monitor = WindowsProgramUsageMonitor(
            lambda _launch: None,
            on_status=statuses.append,
            source_factory=fail_source,
            inspector=lambda _process_id: None,
            current_session_id=4,
            poll_interval_seconds=0.01,
        )

        monitor.start()
        self.assertTrue(attempted.wait(1.0))
        monitor.stop(timeout=1.0)

        self.assertIn("unavailable", statuses)
        self.assertFalse(monitor.is_running)


if __name__ == "__main__":
    unittest.main()
