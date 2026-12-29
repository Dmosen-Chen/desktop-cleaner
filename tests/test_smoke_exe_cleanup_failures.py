from __future__ import annotations

from pathlib import Path
import re

import pytest


def test_process_query_failure_during_cleanup_is_a_cleanup_error(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeCleanupError, run_smoke_session
    from scripts.windows_processes import ProcessQueryError, WindowsProcess

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    local_app_data = tmp_path / "isolated"

    class Launched:
        pid = 101

    class Manager:
        launched = False

        def list_by_name(self, _name: str):
            if not self.launched:
                return []
            return [
                WindowsProcess(101, 50, artifact),
                WindowsProcess(202, 101, artifact),
            ]

        def terminate(self, _pids) -> None:
            raise ProcessQueryError("access denied")

    manager = Manager()

    def launch(_command, *, env, cwd):
        manager.launched = True
        app_dir = Path(env["LOCALAPPDATA"]) / "DesktopCleaner"
        (app_dir / "logs").mkdir(parents=True)
        (app_dir / "config.json").write_text("{}", encoding="utf-8")
        (app_dir / "logs" / "desktop-cleaner.log").write_text(
            "2026-07-12 INFO startup complete\n", encoding="utf-8"
        )
        return Launched()

    with pytest.raises(SmokeCleanupError, match="access denied"):
        run_smoke_session(
            artifact,
            local_app_data,
            process_manager=manager,
            launcher=launch,
            startup_timeout=0.1,
            stable_seconds=0.0,
            poll_interval=0.0,
        )


def test_cleanup_error_reports_retained_temp_directory(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeCleanupError, run_isolated_smoke

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    workspace = tmp_path / "retained-smoke"
    workspace.mkdir()

    def fail_cleanup(_artifact: Path, _workspace: Path, **_kwargs) -> None:
        raise SmokeCleanupError("child remains")

    with pytest.raises(SmokeCleanupError, match=re.escape(str(workspace))):
        run_isolated_smoke(
            artifact,
            make_temp_dir=lambda: workspace,
            session_runner=fail_cleanup,
            real_local_app_data=tmp_path / "real",
        )

    assert workspace.exists()
