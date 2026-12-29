from __future__ import annotations

from pathlib import Path
from unittest.mock import patch


def test_terminate_ignores_pids_that_exit_between_query_and_stop() -> None:
    from scripts.windows_processes import WindowsProcessManager

    commands: list[list[str]] = []

    class Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def runner(command, **_kwargs):
        commands.append(command)
        return Result()

    with patch("scripts.windows_processes.sys.platform", "win32"):
        WindowsProcessManager(runner=runner).terminate([202, 101])

    script = commands[0][-1]
    assert "Get-Process -Id @(101,202) -ErrorAction SilentlyContinue" in script
    assert "| Stop-Process -Force -ErrorAction Stop" in script


def test_windows_executable_comparison_is_case_insensitive_on_every_host() -> None:
    from scripts.windows_processes import executable_paths_match

    with (
        patch("scripts.windows_processes.os.path.abspath", side_effect=lambda path: str(path)),
        patch("scripts.windows_processes.os.path.normcase", side_effect=lambda path: str(path)),
    ):
        assert executable_paths_match(
            Path("C:/APP/DesktopCleaner.exe"),
            Path("c:/app/desktopcleaner.exe"),
        )
