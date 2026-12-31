from __future__ import annotations

import os
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from desktop_tidy.application import DesktopCleanerApplication, _ProgramUsageSignals
from desktop_tidy.domain.defaults import build_default_configuration
from desktop_tidy.domain.workspace import WorkspaceModel
from desktop_tidy.persistence.config_store import ConfigurationStore
from desktop_tidy.services.program_usage import ProgramUsageStore
from desktop_tidy.services.program_usage_monitor import ProgramLaunch
from tests.test_qt_item_grid import close_desktop_logger_handlers


class _FakeProgramUsageMonitor:
    def __init__(self, on_launch, on_status) -> None:
        self._on_launch = on_launch
        self._on_status = on_status
        self.started = False
        self.stop_calls: list[float] = []

    def start(self) -> None:
        self.started = True
        self._on_status("active")

    def stop(self, *, timeout: float = 2.0) -> None:
        self.stop_calls.append(timeout)

    def emit_launch(self, launch: ProgramLaunch) -> None:
        self._on_launch(launch)


class _FakeProgramUsageMonitorFactory:
    def __init__(self) -> None:
        self.monitor: _FakeProgramUsageMonitor | None = None

    def __call__(self, on_launch, on_status) -> _FakeProgramUsageMonitor:
        self.monitor = _FakeProgramUsageMonitor(on_launch, on_status)
        return self.monitor


class ProgramUsageApplicationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.qt_app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        close_desktop_logger_handlers()

    def test_program_usage_signal_dispatches_worker_event_on_qt_thread(self) -> None:
        bridge = _ProgramUsageSignals()
        callback_threads: list[int] = []
        main_thread = threading.get_ident()
        launch = ProgramLaunch(
            executable=Path(r"C:\Apps\Editor.exe"),
            display_name="Editor",
            launched_at=datetime.now(timezone.utc),
        )
        bridge.launched.connect(
            lambda _launch: callback_threads.append(threading.get_ident())
        )

        worker = threading.Thread(target=lambda: bridge.launched.emit(launch))
        worker.start()
        worker.join(1.0)
        type(self).qt_app.processEvents()

        self.assertEqual(callback_threads, [main_thread])

    def test_standalone_recent_settings_cannot_overwrite_runtime_ranking(self) -> None:
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
            root = Path(tmp)
            desktop = root / "desktop"
            desktop.mkdir()
            executable = root / "Editor.exe"
            executable.write_bytes(b"exe")
            store = ConfigurationStore(root / "DesktopCleaner" / "config.json")
            app = DesktopCleanerApplication(
                build_default_configuration(desktop),
                store=store,
            )
            app.program_usage_store.record_launch(executable, "Editor")
            app._sync_home_dashboard_settings()
            home = app.model.home_tab()
            self.assertIsNotNone(home)
            expected = list(home.widget_settings["module_settings"]["recent"]["program_usage_items"])

            app._merge_standalone_home_settings(
                "recent",
                {
                    "program_usage_items": [
                        {"name": "Stale", "path": r"C:\Stale.exe", "launch_count": 99}
                    ],
                    "module_settings": {
                        "recent": {
                            "program_usage_items": [
                                {
                                    "name": "Stale",
                                    "path": r"C:\Stale.exe",
                                    "launch_count": 99,
                                }
                            ]
                        }
                    },
                },
            )

            self.assertEqual(home.widget_settings["module_settings"]["recent"]["program_usage_items"], expected)

    def test_home_sync_uses_selected_program_usage_window(self) -> None:
        class CapturingStore:
            def __init__(self) -> None:
                self.calls: list[dict[str, object]] = []

            def ranked_snapshot(self, **kwargs):
                self.calls.append(dict(kwargs))
                return []

        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
            root = Path(tmp)
            desktop = root / "desktop"
            desktop.mkdir()
            config = build_default_configuration(desktop)
            home = WorkspaceModel(config).ensure_home_tab()
            home.widget_settings.setdefault("module_settings", {}).setdefault("recent", {})["program_usage_window_days"] = 30
            usage_store = CapturingStore()

            app = DesktopCleanerApplication(
                config,
                store=ConfigurationStore(root / "DesktopCleaner" / "config.json"),
                program_usage_store=usage_store,
            )

            self.assertEqual(usage_store.calls[-1]["days"], 30)
            app._on_about_to_quit()

    def test_program_launch_updates_home_in_place_and_monitor_stops_on_exit(self) -> None:
        with TemporaryDirectory() as tmp, patch.dict(os.environ, {"LOCALAPPDATA": tmp}):
            root = Path(tmp)
            desktop = root / "desktop"
            desktop.mkdir()
            executable = root / "Editor.exe"
            executable.write_bytes(b"exe")
            store = ConfigurationStore(root / "DesktopCleaner" / "config.json")
            usage_store = ProgramUsageStore(root / "DesktopCleaner" / "program-usage.json")
            monitor_factory = _FakeProgramUsageMonitorFactory()
            app = DesktopCleanerApplication(
                build_default_configuration(desktop),
                store=store,
                program_usage_store=usage_store,
                program_usage_monitor_factory=monitor_factory,
            )
            monitor = monitor_factory.monitor
            self.assertIsNotNone(monitor)
            self.assertTrue(monitor.started)
            home_widget = app.panel._widget_content

            monitor.emit_launch(
                ProgramLaunch(
                    executable=executable,
                    display_name="Editor",
                    launched_at=datetime.now(timezone.utc),
                )
            )
            type(self).qt_app.processEvents()

            home = app.model.home_tab()
            self.assertIsNotNone(home)
            items = home.widget_settings["module_settings"]["recent"].get("program_usage_items")
            self.assertEqual(items[0]["name"], "Editor")
            self.assertEqual(items[0]["launch_count"], 1)
            self.assertIs(app.panel._widget_content, home_widget)
            self.assertEqual(home_widget._settings["module_settings"]["recent"]["program_usage_items"], items)

            app._on_about_to_quit()

            self.assertEqual(monitor.stop_calls, [2.0])


if __name__ == "__main__":
    unittest.main()
