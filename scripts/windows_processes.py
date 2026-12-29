"""Windows process discovery and reliable process-tree cleanup helpers."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Callable, Iterable


class ProcessQueryError(RuntimeError):
    """Raised when Windows process discovery or termination fails."""


class ProcessCleanupError(ProcessQueryError):
    """Raised when matching processes remain after the cleanup timeout."""


@dataclass(frozen=True)
class WindowsProcess:
    pid: int
    parent_pid: int
    executable_path: Path | None
    creation_date: str = ""


def parse_processes(payload: str) -> list[WindowsProcess]:
    """Parse the compact JSON emitted by the PowerShell process query."""

    if not payload.strip():
        return []
    loaded = json.loads(payload)
    if loaded is None:
        return []
    rows = loaded if isinstance(loaded, list) else [loaded]
    processes: list[WindowsProcess] = []
    for row in rows:
        path_value = row.get("ExecutablePath")
        processes.append(
            WindowsProcess(
                pid=int(row["ProcessId"]),
                parent_pid=int(row.get("ParentProcessId") or 0),
                executable_path=Path(path_value) if path_value else None,
                creation_date=str(row.get("CreationDate") or ""),
            )
        )
    return processes


def executable_paths_match(left: Path | None, right: Path | None) -> bool:
    if left is None or right is None:
        return False
    left_path = os.path.normcase(os.path.abspath(left)).casefold()
    right_path = os.path.normcase(os.path.abspath(right)).casefold()
    return left_path == right_path


class WindowsProcessManager:
    """Small PowerShell-backed adapter kept injectable for deterministic tests."""

    def __init__(self, runner: Callable[..., subprocess.CompletedProcess[str]] | None = None):
        self._runner = runner or subprocess.run

    def list_by_name(self, name: str) -> list[WindowsProcess]:
        if sys.platform != "win32":
            return []
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name):
            raise ValueError(f"invalid process name: {name!r}")
        script = (
            f"Get-CimInstance Win32_Process -Filter \"Name='{name}'\" "
            "| Select-Object ProcessId,ParentProcessId,ExecutablePath,CreationDate "
            "| ConvertTo-Json -Compress"
        )
        result = self._run(script)
        return parse_processes(result.stdout)

    def terminate(self, pids: Iterable[int]) -> None:
        unique_pids = sorted({int(pid) for pid in pids if int(pid) > 0})
        if not unique_pids:
            return
        if sys.platform != "win32":
            raise ProcessQueryError("process termination is supported only on Windows")
        pid_list = ",".join(str(pid) for pid in unique_pids)
        self._run(
            f"Get-Process -Id @({pid_list}) -ErrorAction SilentlyContinue "
            "| Stop-Process -Force -ErrorAction Stop",
            tolerate_empty_output=True,
        )

    def _run(
        self, script: str, *, tolerate_empty_output: bool = False
    ) -> subprocess.CompletedProcess[str]:
        command = [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            script,
        ]
        result = self._runner(command, capture_output=True, text=True)
        if result.returncode != 0:
            detail = (result.stderr or result.stdout or "PowerShell command failed").strip()
            raise ProcessQueryError(detail)
        if not tolerate_empty_output and result.stdout is None:
            raise ProcessQueryError("PowerShell process query returned no output stream")
        return result


def stop_processes_until_absent(
    manager,
    *,
    name: str,
    target_path: Path | None = None,
    owned_pids: Iterable[int] = (),
    timeout: float = 15.0,
    poll_interval: float = 0.2,
    monotonic: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Repeatedly stop matches so late PyInstaller children cannot escape cleanup."""

    known_pids = {int(pid) for pid in owned_pids}
    deadline = monotonic() + timeout
    while True:
        processes = manager.list_by_name(name)
        if target_path is None:
            matches = processes
        else:
            matches = [
                process
                for process in processes
                if process.pid in known_pids
                or process.parent_pid in known_pids
                or executable_paths_match(process.executable_path, target_path)
            ]
        if not matches:
            return

        known_pids.update(process.pid for process in matches)
        manager.terminate(process.pid for process in matches)
        if monotonic() >= deadline:
            remaining = ", ".join(str(process.pid) for process in matches)
            raise ProcessCleanupError(
                f"processes did not exit before timeout: {remaining}"
            )
        sleep(poll_interval)
