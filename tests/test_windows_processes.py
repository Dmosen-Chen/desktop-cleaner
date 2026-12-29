from __future__ import annotations

import json
from pathlib import Path


def test_parse_processes_reads_parent_and_executable_path() -> None:
    from scripts.windows_processes import parse_processes

    payload = json.dumps([{"ProcessId": 101, "ParentProcessId": 50, "ExecutablePath": r"D:\\code\\tool\\dist\\DesktopCleaner.exe", "CreationDate": "20260712230029.000000+060"}])
    processes = parse_processes(payload)

    assert len(processes) == 1
    assert processes[0].pid == 101
    assert processes[0].parent_pid == 50
    assert processes[0].executable_path == Path(r"D:\code\tool\dist\DesktopCleaner.exe")


def test_stop_processes_catches_child_that_appears_after_parent_exit() -> None:
    from scripts.windows_processes import WindowsProcess, stop_processes_until_absent

    parent = WindowsProcess(101, 50, Path(r"D:\code\tool\dist\DesktopCleaner.exe"))
    child = WindowsProcess(202, 101, Path(r"D:\code\tool\dist\DesktopCleaner.exe"))

    class FakeManager:
        def __init__(self) -> None:
            self.snapshots = [[parent], [child], []]
            self.terminated: list[tuple[int, ...]] = []

        def list_by_name(self, _name: str):
            return self.snapshots.pop(0)

        def terminate(self, pids) -> None:
            self.terminated.append(tuple(pids))

    manager = FakeManager()
    stop_processes_until_absent(manager, name="DesktopCleaner.exe", timeout=1.0, poll_interval=0.0, sleep=lambda _seconds: None)

    assert manager.terminated == [(101,), (202,)]


def test_target_path_matching_is_case_insensitive() -> None:
    from scripts.windows_processes import executable_paths_match

    assert executable_paths_match(Path(r"D:\CODE\TOOL\dist\DesktopCleaner.exe"), Path(r"d:\code\tool\DIST\desktopcleaner.exe"))
