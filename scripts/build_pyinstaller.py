"""Run PyInstaller without inheriting unrelated DLL search directories."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
from typing import Callable, Mapping, Sequence


def controlled_build_environment(
    source: Mapping[str, str] | None = None,
    *,
    python_executable: Path | None = None,
) -> dict[str, str]:
    environment = dict(os.environ if source is None else source)
    executable = Path(python_executable or sys.executable)
    system_root_value = environment.get("SystemRoot") or environment.get("WINDIR")
    if not system_root_value:
        raise RuntimeError("SystemRoot is required for a Windows executable build")

    system_root = Path(system_root_value)
    path_entries = (
        executable.parent,
        executable.parent / "Scripts",
        system_root / "System32",
        system_root,
    )
    environment["PATH"] = os.pathsep.join(str(path) for path in path_entries)
    return environment


def run_build(
    *,
    runner: Callable[..., object] = subprocess.run,
    source_environment: Mapping[str, str] | None = None,
    python_executable: Path | None = None,
    pyinstaller_arguments: Sequence[str] = (),
) -> int:
    executable = Path(python_executable or sys.executable)
    command = [
        str(executable),
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        *pyinstaller_arguments,
        "DesktopCleaner.spec",
    ]
    result = runner(
        command,
        env=controlled_build_environment(
            source_environment,
            python_executable=executable,
        ),
        check=False,
    )
    return int(getattr(result, "returncode"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distpath", type=Path)
    parser.add_argument("--workpath", type=Path)
    args = parser.parse_args(argv)
    pyinstaller_arguments: list[str] = []
    if args.distpath is not None:
        pyinstaller_arguments.extend(("--distpath", str(args.distpath)))
    if args.workpath is not None:
        pyinstaller_arguments.extend(("--workpath", str(args.workpath)))
    return run_build(pyinstaller_arguments=pyinstaller_arguments)


if __name__ == "__main__":
    raise SystemExit(main())
