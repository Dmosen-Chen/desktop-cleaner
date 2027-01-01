from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QComboBox, QPushButton, QSpinBox, QWidget

from desktop_tidy.domain.defaults import build_default_configuration
from desktop_tidy.domain.workspace import WorkspaceModel
from desktop_tidy.ui.settings_window import SettingsWindow


class HomeAppearanceSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, SettingsWindow):
                widget.hide()
                widget.deleteLater()
        self.app.processEvents()

    def _open_appearance(self, window: SettingsWindow) -> None:
        self.assertTrue(window.select_section("主标签页设置"))
        window.show()
        window.findChild(QPushButton, "HomeSettingsSection-appearance").click()
        self.app.processEvents()

    def test_appearance_controls_round_trip_into_module_appearance(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        window = SettingsWindow(config)
        self._open_appearance(window)

        accent = window.findChild(QComboBox, "HomeAppearanceAccent-recent")
        opacity = window.findChild(QComboBox, "HomeAppearanceOpacity-recent")
        radius = window.findChild(QComboBox, "HomeAppearanceRadius-recent")
        density = window.findChild(QComboBox, "HomeAppearanceDensity-recent")
        self.assertEqual(accent.currentData(), "")
        self.assertEqual(opacity.currentData(), "")
        self.assertEqual(radius.currentData(), "")
        self.assertEqual(density.currentData(), "")

        accent.setCurrentIndex(accent.findData("#ff9f43"))
        opacity.setCurrentIndex(opacity.findData(0.95))
        radius.setCurrentIndex(radius.findData(6))
        density.setCurrentIndex(density.findData("compact"))
        self.app.processEvents()

        self.assertEqual(window._home_preview_colors()["recent"], "#ff9f43")
        self.assertTrue(window.has_pending_changes())
        self.assertTrue(window._save())

        saved = home_tab.widget_settings["module_appearance"]
        self.assertEqual(
            saved["recent"],
            {
                "accent_color": "#ff9f43",
                "opacity": 0.95,
                "radius": 6,
                "density": "compact",
            },
        )
        self.assertEqual(set(saved), {"recent"})

        reopened = SettingsWindow(config)
        self._open_appearance(reopened)
        self.assertEqual(
            reopened.findChild(QComboBox, "HomeAppearanceAccent-recent").currentData(),
            "#ff9f43",
        )
        self.assertEqual(
            reopened.findChild(QComboBox, "HomeAppearanceOpacity-recent").currentData(),
            0.95,
        )
        self.assertEqual(
            reopened.findChild(QComboBox, "HomeAppearanceRadius-recent").currentData(),
            6,
        )
        self.assertEqual(
            reopened.findChild(QComboBox, "HomeAppearanceDensity-recent").currentData(),
            "compact",
        )
        self.assertEqual(
            reopened.findChild(QComboBox, "HomeAppearanceAccent-weather").currentData(),
            "",
        )

        # Choosing 继承全局 again clears the override from the saved settings.
        accent = reopened.findChild(QComboBox, "HomeAppearanceAccent-recent")
        accent.setCurrentIndex(accent.findData(""))
        self.app.processEvents()
        self.assertTrue(reopened._save())
        self.assertNotIn(
            "accent_color",
            home_tab.widget_settings["module_appearance"]["recent"],
        )

    def test_tier_combo_updates_size_spinboxes_preview_and_saved_layout(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        window = SettingsWindow(config)
        window.show()
        self.app.processEvents()

        tier = window.findChild(QComboBox, "HomeSettingsModuleTier-recent")
        width = window.findChild(QSpinBox, "HomeSettingsModuleWidth-recent")
        height = window.findChild(QSpinBox, "HomeSettingsModuleHeight-recent")
        preview = window.findChild(QWidget, "HomeLayoutPreview")
        self.assertIsNotNone(tier)
        self.assertEqual(tier.currentData(), "M")
        self.assertEqual((width.value(), height.value()), (4, 2))

        tier.setCurrentIndex(tier.findData("L"))
        self.app.processEvents()

        self.assertEqual((width.value(), height.value()), (8, 2))
        self.assertEqual(tier.currentData(), "L")
        self.assertEqual(preview.layout_snapshot()["recent"]["w"], 8)
        self.assertTrue(window._save())

        layout = home_tab.widget_settings["module_layout"]
        self.assertEqual(layout["recent"]["w"], 8)
        self.assertEqual(layout["recent"]["h"], 2)
        occupied: set[tuple[int, int]] = set()
        for item in layout.values():
            cells = {
                (row, column)
                for row in range(item["y"], item["y"] + item["h"])
                for column in range(item["x"], item["x"] + item["w"])
            }
            self.assertFalse(occupied & cells)
            occupied |= cells

    def test_manual_size_shows_custom_tier(self) -> None:
        window = SettingsWindow(build_default_configuration(r"D:\Preview\Desktop"))
        window.show()
        self.app.processEvents()

        tier = window.findChild(QComboBox, "HomeSettingsModuleTier-recent")
        width = window.findChild(QSpinBox, "HomeSettingsModuleWidth-recent")
        width.setValue(3 if width.value() != 3 else 5)
        self.app.processEvents()

        self.assertEqual(tier.currentData(), "")
        self.assertEqual(tier.currentText(), "自定义")


if __name__ == "__main__":
    unittest.main()
