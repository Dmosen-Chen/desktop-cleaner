from __future__ import annotations

from pathlib import Path

import pytest


class FakeClock:
    def __init__(self) -> None:
        self.value = 0.0

    def monotonic(self) -> float:
        return self.value

    def sleep(self, seconds: float) -> None:
        self.value += max(seconds, 0.1)


def _process(pid: int, parent_pid: int, artifact: Path):
    from scripts.windows_processes import WindowsProcess

    return WindowsProcess(pid, parent_pid, artifact)


def test_smoke_refuses_to_start_when_an_instance_already_exists(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeTestError, run_smoke_session

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    launched = False

    class Manager:
        def list_by_name(self, _name: str):
            return [_process(10, 1, artifact)]

        def terminate(self, _pids) -> None:
            raise AssertionError("pre-existing process must not be terminated")

    def launch(*_args, **_kwargs):
        nonlocal launched
        launched = True
        raise AssertionError("launcher must not run")

    with pytest.raises(SmokeTestError, match="already running"):
        run_smoke_session(artifact, tmp_path / "local-app-data", process_manager=Manager(), launcher=launch)

    assert not launched


def test_smoke_refuses_to_start_when_a_visible_qt_python_probe_exists(
    tmp_path: Path,
) -> None:
    from scripts.smoke_exe import SmokeTestError, run_smoke_session

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    launched = False

    class Manager:
        def list_by_name(self, _name: str):
            return []

        def terminate(self, _pids) -> None:
            raise AssertionError("pre-existing probe must not be terminated")

    def launch(*_args, **_kwargs):
        nonlocal launched
        launched = True
        raise AssertionError("launcher must not run")

    with pytest.raises(SmokeTestError, match="Qt Python test/probe"):
        run_smoke_session(
            artifact,
            tmp_path / "local-app-data",
            process_manager=Manager(),
            launcher=launch,
            probe_window_detector=lambda: [137112, 141720],
        )

    assert not launched


def test_smoke_tracks_child_and_cleans_every_owned_process(tmp_path: Path) -> None:
    from scripts.smoke_exe import run_smoke_session

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    local_app_data = tmp_path / "isolated"
    clock = FakeClock()

    class Launched:
        pid = 101

    class Manager:
        def __init__(self) -> None:
            self.launched = False
            self.terminated: list[tuple[int, ...]] = []
            self.stopped: set[int] = set()

        def list_by_name(self, _name: str):
            if not self.launched:
                return []
            processes = [_process(101, 50, artifact), _process(202, 101, artifact)]
            return [process for process in processes if process.pid not in self.stopped]

        def terminate(self, pids) -> None:
            stopped = tuple(pids)
            self.terminated.append(stopped)
            self.stopped.update(stopped)

    manager = Manager()

    def launch(_command, *, env, cwd):
        assert env["LOCALAPPDATA"] == str(local_app_data)
        assert env["TEMP"] == str(local_app_data / "runtime-temp")
        assert env["TMP"] == str(local_app_data / "runtime-temp")
        assert (local_app_data / "runtime-temp").is_dir()
        assert env["DESKTOP_TIDY_DISABLE_STARTUP_REGISTRATION"] == "1"
        assert cwd == str(artifact.parent)
        manager.launched = True
        app_dir = local_app_data / "DesktopCleaner"
        (app_dir / "logs").mkdir(parents=True)
        (app_dir / "config.json").write_text("{}", encoding="utf-8")
        (app_dir / "logs" / "desktop-cleaner.log").write_text("2026-07-12 INFO startup complete\n", encoding="utf-8")
        return Launched()

    run_smoke_session(
        artifact,
        local_app_data,
        process_manager=manager,
        launcher=launch,
        monotonic=clock.monotonic,
        sleep=clock.sleep,
        startup_timeout=2.0,
        stable_seconds=0.3,
        poll_interval=0.1,
    )

    assert manager.terminated
    assert set().union(*(set(call) for call in manager.terminated)) == {101, 202}
    assert manager.list_by_name("DesktopCleaner.exe") == []


def test_smoke_cleans_processes_when_log_contains_an_error(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeTestError, run_smoke_session

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    local_app_data = tmp_path / "isolated"
    clock = FakeClock()

    class Launched:
        pid = 101

    class Manager:
        launched = False
        stopped = False

        def list_by_name(self, _name: str):
            if not self.launched or self.stopped:
                return []
            return [_process(101, 50, artifact), _process(202, 101, artifact)]

        def terminate(self, _pids) -> None:
            self.stopped = True

    manager = Manager()

    def launch(_command, *, env, cwd):
        manager.launched = True
        app_dir = Path(env["LOCALAPPDATA"]) / "DesktopCleaner"
        (app_dir / "logs").mkdir(parents=True)
        (app_dir / "config.json").write_text("{}", encoding="utf-8")
        (app_dir / "logs" / "desktop-cleaner.log").write_text("2026-07-12 ERROR unhandled exception\n", encoding="utf-8")
        return Launched()

    with pytest.raises(SmokeTestError, match="ERROR"):
        run_smoke_session(
            artifact,
            local_app_data,
            process_manager=manager,
            launcher=launch,
            monotonic=clock.monotonic,
            sleep=clock.sleep,
            startup_timeout=2.0,
            stable_seconds=0.2,
            poll_interval=0.1,
        )

    assert manager.stopped


def test_isolated_smoke_removes_temp_data_only_after_successful_cleanup(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeCleanupError, run_isolated_smoke

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    workspace = tmp_path / "smoke-workspace"
    workspace.mkdir()
    events: list[str] = []

    def successful_session(_artifact: Path, local_app_data: Path, **_kwargs) -> None:
        assert local_app_data == workspace
        events.append("processes-stopped")

    def remove_workspace(path: Path) -> None:
        events.append("temp-removed")
        path.rmdir()

    run_isolated_smoke(
        artifact,
        make_temp_dir=lambda: workspace,
        remove_tree=remove_workspace,
        session_runner=successful_session,
        real_local_app_data=tmp_path / "real-local-app-data",
    )
    assert events == ["processes-stopped", "temp-removed"]

    failed_workspace = tmp_path / "failed-smoke-workspace"
    failed_workspace.mkdir()

    def failed_cleanup(_artifact: Path, _local_app_data: Path, **_kwargs) -> None:
        raise SmokeCleanupError("child remains")

    with pytest.raises(SmokeCleanupError):
        run_isolated_smoke(
            artifact,
            make_temp_dir=lambda: failed_workspace,
            remove_tree=lambda path: path.rmdir(),
            session_runner=failed_cleanup,
            real_local_app_data=tmp_path / "real-local-app-data",
        )
    assert failed_workspace.exists()


def test_isolated_smoke_does_not_modify_real_configuration(tmp_path: Path) -> None:
    from scripts.smoke_exe import SmokeTestError, run_isolated_smoke

    artifact = tmp_path / "DesktopCleaner.exe"
    artifact.write_bytes(b"exe")
    real_local_app_data = tmp_path / "real"
    real_config = real_local_app_data / "DesktopCleaner" / "config.json"
    real_config.parent.mkdir(parents=True)
    real_config.write_text('{"tabs": ["custom"]}', encoding="utf-8")
    workspace = tmp_path / "smoke"
    workspace.mkdir()

    def mutating_session(_artifact: Path, _local_app_data: Path, **_kwargs) -> None:
        real_config.write_text("{}", encoding="utf-8")

    with pytest.raises(SmokeTestError, match="real DesktopCleaner configuration changed"):
        run_isolated_smoke(
            artifact,
            make_temp_dir=lambda: workspace,
            remove_tree=lambda path: path.rmdir(),
            session_runner=mutating_session,
            real_local_app_data=real_local_app_data,
        )
