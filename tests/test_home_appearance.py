from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMenu

from desktop_tidy.widgets.home import HomeDashboardWidget


class HomeCardAppearanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        for widget in self.app.topLevelWidgets():
            widget.deleteLater()
        self.app.processEvents()

    def _widget(self, **extra: object) -> tuple[HomeDashboardWidget, list[dict[str, object]]]:
        settings: dict[str, object] = {
            "modules": ["recent", "weather"],
            "module_layout": {
                "recent": {"x": 0, "y": 0, "w": 4, "h": 2},
                "weather": {"x": 4, "y": 0, "w": 2, "h": 1},
            },
            "module_settings": {},
            "layout_locked": True,
            "reduced_motion": True,
        }
        settings.update(extra)
        widget = HomeDashboardWidget(settings)
        emitted: list[dict[str, object]] = []
        widget.settings_changed.connect(emitted.append)
        widget.resize(1040, 640)
        widget.show()
        self.app.processEvents()
        return widget, emitted

    def _assert_non_overlapping(self, layout: dict[str, dict[str, int]]) -> None:
        occupied: set[tuple[int, int]] = set()
        for item in layout.values():
            cells = {
                (row, column)
                for row in range(item["y"], item["y"] + item["h"])
                for column in range(item["x"], item["x"] + item["w"])
            }
            self.assertFalse(occupied & cells)
            occupied |= cells
            self.assertGreaterEqual(item["x"], 0)
            self.assertLessEqual(item["x"] + item["w"], 8)

    def test_single_card_appearance_override_does_not_touch_other_cards(self) -> None:
        widget, emitted = self._widget()
        recent = widget._module_cards_by_id["recent"]
        weather = widget._module_cards_by_id["weather"]
        self.assertEqual(recent.property("card_accent"), "")
        self.assertEqual(weather.property("card_accent"), "")

        changed = widget.set_module_appearance(
            "recent", {"accent_color": "#FF9F43", "opacity": 0.9, "radius": 6}
        )

        self.assertTrue(changed)
        self.assertEqual(recent.property("card_accent"), "#ff9f43")
        self.assertEqual(recent.property("card_opacity"), "0.90")
        self.assertEqual(recent.property("card_radius"), "6")
        self.assertEqual(weather.property("card_accent"), "")
        self.assertEqual(weather.property("card_opacity"), "")
        self.assertIn('[card_accent="#ff9f43"]', widget.styleSheet())
        self.assertEqual(
            emitted[-1]["module_appearance"],
            {"recent": {"accent_color": "#ff9f43", "opacity": 0.9, "radius": 6}},
        )

    def test_updating_and_clearing_appearance_keeps_other_overrides(self) -> None:
        widget, emitted = self._widget(
            module_appearance={"recent": {"accent_color": "#34d3c0", "opacity": 0.85}}
        )
        recent = widget._module_cards_by_id["recent"]
        self.assertEqual(recent.property("card_accent"), "#34d3c0")

        self.assertTrue(widget.update_module_appearance("recent", "accent_color", None))
        self.assertEqual(recent.property("card_accent"), "")
        self.assertEqual(recent.property("card_opacity"), "0.85")
        self.assertEqual(
            emitted[-1]["module_appearance"],
            {"recent": {"opacity": 0.85}},
        )

        self.assertTrue(widget.set_module_appearance("recent", None))
        self.assertNotIn("module_appearance", emitted[-1])
        self.assertEqual(recent.property("card_opacity"), "")

    def test_density_override_rebuilds_card_with_new_metrics(self) -> None:
        widget, _emitted = self._widget()
        before = widget._module_cards_by_id["recent"]

        changed = widget.set_module_appearance(
            "recent", {"density": "compact", "accent_color": "#ff6b8b"}
        )

        self.assertTrue(changed)
        self.app.processEvents()
        rebuilt = widget._module_cards_by_id["recent"]
        self.assertIsNot(rebuilt, before)
        self.assertEqual(rebuilt.property("card_density"), "compact")
        self.assertEqual(rebuilt.property("card_accent"), "#ff6b8b")
        self.assertIn('[card_density="compact"]', widget.styleSheet())

    def test_tier_switch_reflows_neighbours_and_persists_layout(self) -> None:
        widget, emitted = self._widget()
        self.assertEqual(widget.module_tier("recent"), "M")

        changed = widget.set_module_tier("recent", "L")

        self.assertTrue(changed)
        self.assertEqual(widget._module_layout["recent"], {"x": 0, "y": 0, "w": 8, "h": 2})
        self._assert_non_overlapping(widget._module_layout)
        self.assertEqual(widget.module_tier("recent"), "L")
        self.assertEqual(
            emitted[-1]["module_layout"]["recent"],
            {"x": 0, "y": 0, "w": 8, "h": 2},
        )

        self.assertFalse(widget.set_module_tier("recent", "huge"))
        self.assertFalse(widget.set_module_tier("unknown", "S"))

    def test_context_menu_exposes_tiers_and_appearance_submenus(self) -> None:
        widget, _emitted = self._widget(
            module_appearance={"recent": {"accent_color": "#8b7cf6"}}
        )
        menu = widget._build_module_context_menu("recent")
        self.assertIsNotNone(menu)
        titles = [action.text() for action in menu.actions()]
        self.assertIn("尺寸档位", titles)
        self.assertIn("单卡外观", titles)

        menus = {submenu.title(): submenu for submenu in menu.findChildren(QMenu)}
        tier_menu = menus["尺寸档位"]
        tiers = {action.text(): action for action in tier_menu.actions()}
        self.assertEqual(set(tiers), {"S 紧凑", "M 标准", "L 宽屏"})
        self.assertTrue(tiers["M 标准"].isChecked())
        self.assertFalse(tiers["L 宽屏"].isChecked())

        appearance_menu = menus["单卡外观"]
        submenu_titles = [action.text() for action in appearance_menu.actions()]
        self.assertEqual(
            submenu_titles,
            ["强调色", "不透明度", "圆角", "密度", "", "恢复默认外观"],
        )
        accent_menu = menus["强调色"]
        accents = {action.text(): action for action in accent_menu.actions()}
        self.assertTrue(accents["紫"].isChecked())
        self.assertFalse(accents["系统蓝"].isChecked())
        self.assertTrue(appearance_menu.actions()[-1].isEnabled())
        menu.deleteLater()


if __name__ == "__main__":
    unittest.main()
