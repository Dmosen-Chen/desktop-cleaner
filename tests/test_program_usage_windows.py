from __future__ import annotations

import unittest
from pathlib import Path

from desktop_tidy.services.program_usage_monitor import ProcessStartEvent
from desktop_tidy.services.windows_program_usage import (
    WindowsProcessSnapshotSource,
    WindowsProgramInspector,
)


class _SequenceSnapshotter:
    def __init__(self, snapshots: list[dict[int, tuple[int, str]]]) -> None:
        self._snapshots = list(snapshots)

    def __call__(self) -> dict[int, tuple[int, str]]:
        return self._snapshots.pop(0) if self._snapshots else {}


class WindowsProgramBoundaryTests(unittest.TestCase):
    def test_program_inspector_requires_path_and_reports_window_visibility(self) -> None:
        executable = Path(r"C:\Apps\Editor.exe")
        inspector = WindowsProgramInspector(
            executable_resolver=lambda process_id: executable if process_id == 9 else None,
            visible_window_checker=lambda process_id: process_id == 9,
            display_name_resolver=lambda path: "Text Editor" if path == executable else "",
        )

        info = inspector.inspect(9)

        self.assertIsNotNone(info)
        self.assertEqual(info.executable, executable)
        self.assertEqual(info.display_name, "Text Editor")
        self.assertTrue(info.has_visible_window)
        self.assertIsNone(inspector.inspect(10))

    def test_snapshot_source_reports_only_processes_started_after_subscription(self) -> None:
        source = WindowsProcessSnapshotSource(
            snapshotter=_SequenceSnapshotter(
                [
                    {10: (2, "Existing.exe")},
                    {10: (2, "Existing.exe"), 11: (2, "Editor.exe")},
                    {11: (2, "Editor.exe"), 12: (3, "OtherSession.exe")},
                ]
            ),
            sleeper=lambda _seconds: None,
        )

        self.assertEqual(source.next_event(250), ProcessStartEvent(11, 2, "Editor.exe"))
        self.assertEqual(
            source.next_event(250),
            ProcessStartEvent(12, 3, "OtherSession.exe"),
        )
        self.assertIsNone(source.next_event(250))

if __name__ == "__main__":
    unittest.main()
