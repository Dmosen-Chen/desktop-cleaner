from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QSlider, QSpinBox, QWidget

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

    def _select_appearance_module(self, window: SettingsWindow, module_id: str) -> None:
        row = window._home_appearance_module_ids.index(module_id)
        window._home_appearance_list.setCurrentRow(row)
        self.app.processEvents()

    def test_appearance_inspector_round_trip_into_module_appearance(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        window = SettingsWindow(config)
        self._open_appearance(window)

        inherit = window.findChild(QPushButton, "HomeAppearanceAccent-recent-inherit")
        accent = window.findChild(QPushButton, "HomeAppearanceAccent-recent-ff9f43")
        opacity = window.findChild(QSlider, "HomeAppearanceOpacity-recent")
        radius = window.findChild(QSlider, "HomeAppearanceRadius-recent")
        density = window.findChild(QPushButton, "HomeAppearanceDensity-recent-compact")
        state = window.findChild(QLabel, "HomeAppearanceState-recent")
        preview = window.findChild(QWidget, "HomeAppearancePreview-recent")

        self.assertTrue(inherit.isChecked())
        self.assertEqual(opacity.value(), 89)
        self.assertFalse(opacity.property("overridden"))
        self.assertEqual(radius.value(), 16)
        self.assertFalse(radius.property("overridden"))
        self.assertEqual(state.text(), "继承全局")
        self.assertTrue(preview.isVisible())

        accent.click()
        opacity.setValue(95)
        radius.setValue(6)
        density.click()
        self.app.processEvents()

        self.assertEqual(window._home_preview_colors()["recent"], "#ff9f43")
        self.assertEqual(state.text(), "已覆盖 4 项")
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
        self.assertTrue(
            reopened.findChild(QPushButton, "HomeAppearanceAccent-recent-ff9f43").isChecked()
        )
        opacity = reopened.findChild(QSlider, "HomeAppearanceOpacity-recent")
        radius = reopened.findChild(QSlider, "HomeAppearanceRadius-recent")
        self.assertEqual(opacity.value(), 95)
        self.assertTrue(opacity.property("overridden"))
        self.assertEqual(radius.value(), 6)
        self.assertTrue(radius.property("overridden"))
        self.assertTrue(
            reopened.findChild(QPushButton, "HomeAppearanceDensity-recent-compact").isChecked()
        )

        self._select_appearance_module(reopened, "weather")
        self.assertTrue(
            reopened.findChild(QPushButton, "HomeAppearanceAccent-weather-inherit").isChecked()
        )

        # Reset actions clear single overrides; choosing 继承 clears the accent.
        self._select_appearance_module(reopened, "recent")
        reopened.findChild(QPushButton, "HomeAppearanceResetOpacity-recent").click()
        reopened.findChild(QPushButton, "HomeAppearanceAccent-recent-inherit").click()
        self.app.processEvents()
        self.assertTrue(reopened._save())
        recent_payload = home_tab.widget_settings["module_appearance"]["recent"]
        self.assertNotIn("opacity", recent_payload)
        self.assertNotIn("accent_color", recent_payload)
        self.assertEqual(recent_payload, {"radius": 6, "density": "compact"})

    def test_tier_buttons_update_size_spinboxes_preview_and_saved_layout(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        window = SettingsWindow(config)
        window.show()
        self.app.processEvents()

        tier_m = window.findChild(QPushButton, "HomeSettingsModuleTier-recent-M")
        tier_l = window.findChild(QPushButton, "HomeSettingsModuleTier-recent-L")
        custom = window.findChild(QPushButton, "HomeSettingsModuleCustom-recent")
        width = window.findChild(QSpinBox, "HomeSettingsModuleWidth-recent")
        height = window.findChild(QSpinBox, "HomeSettingsModuleHeight-recent")
        preview = window.findChild(QWidget, "HomeLayoutPreview")
        self.assertTrue(tier_m.isChecked())
        self.assertFalse(custom.isChecked())
        self.assertEqual((width.value(), height.value()), (4, 2))

        tier_l.click()
        self.app.processEvents()

        self.assertTrue(tier_l.isChecked())
        self.assertFalse(tier_m.isChecked())
        self.assertEqual((width.value(), height.value()), (8, 2))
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

    def test_manual_size_switches_row_to_custom_mode(self) -> None:
        window = SettingsWindow(build_default_configuration(r"D:\Preview\Desktop"))
        self.assertTrue(window.select_section("主标签页设置"))
        window.show()
        self.app.processEvents()

        tier_m = window.findChild(QPushButton, "HomeSettingsModuleTier-recent-M")
        custom = window.findChild(QPushButton, "HomeSettingsModuleCustom-recent")
        width = window.findChild(QSpinBox, "HomeSettingsModuleWidth-recent")
        size_label = window.findChild(QLabel, "HomeSettingsModuleSize-recent")
        custom_row = window.findChild(QWidget, "HomeSettingsModuleCustomRow-recent")

        width.setValue(3 if width.value() != 3 else 5)
        self.app.processEvents()

        self.assertTrue(custom.isChecked())
        self.assertFalse(tier_m.isChecked())
        self.assertTrue(custom_row.isVisible())
        self.assertIn("×", size_label.text())

        tier_m.click()
        self.app.processEvents()
        self.assertFalse(custom.isChecked())
        self.assertFalse(custom_row.isVisible())
        self.assertEqual(width.value(), 4)


if __name__ == "__main__":
    unittest.main()
