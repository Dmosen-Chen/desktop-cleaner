from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QComboBox, QMessageBox, QPushButton

from desktop_tidy.domain.defaults import build_default_configuration
from desktop_tidy.domain.workspace import WorkspaceModel
from desktop_tidy.ui.settings_window import SettingsWindow


class ProgramUsageSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, SettingsWindow):
                widget.hide()
                widget.deleteLater()
        type(self).app.processEvents()

    def test_home_settings_can_confirm_clearing_program_usage(self) -> None:
        window = SettingsWindow(build_default_configuration(r"D:\\Preview\\Desktop"))
        spy = QSignalSpy(window.home_program_usage_clear_requested)
        button = window.findChild(QPushButton, "HomeProgramUsageClearButton")
        self.assertIsNotNone(button)

        with patch.object(
            QMessageBox,
            "exec",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        self.assertEqual(spy.count(), 1)

    def test_home_settings_persists_program_usage_window(self) -> None:
        config = build_default_configuration(r"D:\\Preview\\Desktop")
        home = WorkspaceModel(config).ensure_home_tab()
        home.widget_settings.setdefault("module_settings", {}).setdefault("recent", {})["program_usage_window_days"] = 30
        window = SettingsWindow(config)

        combo = window.findChild(QComboBox, "HomeProgramUsageWindowCombo")
        self.assertIsNotNone(combo)
        self.assertEqual(combo.currentData(), 30)

        combo.setCurrentIndex(combo.findData(7))
        window._save()

        self.assertEqual(
            home.widget_settings["module_settings"]["recent"]["program_usage_window_days"], 7
        )


if __name__ == "__main__":
    unittest.main()
