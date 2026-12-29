from __future__ import annotations

import os
from pathlib import Path


def test_build_environment_excludes_unrelated_path_directories() -> None:
    from scripts.build_pyinstaller import controlled_build_environment

    source = {
        "PATH": os.pathsep.join(
            [
                r"C:\Users\me\.cache\codex\poppler\bin",
                r"D:\code\anaconda\Library\bin",
            ]
        ),
        "SystemRoot": r"C:\Windows",
        "KEEP_ME": "yes",
    }

    result = controlled_build_environment(
        source,
        python_executable=Path(r"D:\Python313\python.exe"),
    )

    assert result["PATH"].split(os.pathsep) == [
        r"D:\Python313",
        r"D:\Python313\Scripts",
        r"C:\Windows\System32",
        r"C:\Windows",
    ]
    assert result["KEEP_ME"] == "yes"


def test_build_runner_invokes_pyinstaller_once_with_controlled_path() -> None:
    from scripts.build_pyinstaller import run_build

    calls: list[tuple[list[str], dict[str, str]]] = []

    class Result:
        returncode = 0

    def runner(command, *, env, check):
        assert check is False
        calls.append((command, env))
        return Result()

    exit_code = run_build(
        runner=runner,
        source_environment={
            "PATH": r"C:\foreign\dlls",
            "SystemRoot": r"C:\Windows",
        },
        python_executable=Path(r"D:\Python313\python.exe"),
    )

    assert exit_code == 0
    assert calls == [
        (
            [
                r"D:\Python313\python.exe",
                "-m",
                "PyInstaller",
                "--noconfirm",
                "--clean",
                "DesktopCleaner.spec",
            ],
            {
                "PATH": os.pathsep.join(
                    [
                        r"D:\Python313",
                        r"D:\Python313\Scripts",
                        r"C:\Windows\System32",
                        r"C:\Windows",
                    ]
                ),
                "SystemRoot": r"C:\Windows",
            },
        )
    ]


def test_build_runner_supports_isolated_candidate_output() -> None:
    from scripts.build_pyinstaller import run_build

    commands: list[list[str]] = []

    class Result:
        returncode = 0

    def runner(command, *, env, check):
        assert env["PATH"]
        assert check is False
        commands.append(command)
        return Result()

    run_build(
        runner=runner,
        source_environment={"SystemRoot": r"C:\Windows"},
        python_executable=Path(r"D:\Python313\python.exe"),
        pyinstaller_arguments=[
            "--distpath",
            r"D:\release candidates\rc2",
            "--workpath",
            r"D:\build work\rc2",
        ],
    )

    assert commands == [
        [
            r"D:\Python313\python.exe",
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--distpath",
            r"D:\release candidates\rc2",
            "--workpath",
            r"D:\build work\rc2",
            "DesktopCleaner.spec",
        ]
    ]
