from __future__ import annotations

import json
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QAction, QColor, QImage
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QToolButton,
    QWidget,
)

from desktop_tidy.services.token_usage import read_usage
from desktop_tidy.ui.widget_plugins import BuiltinWidgetRegistry, UnknownWidgetPlugin
from desktop_tidy.widgets.ai_usage import AiUsageWidget
from desktop_tidy.widgets.dashboard_modules import DashboardModuleDefinition, default_dashboard_modules
from desktop_tidy.widgets.home import HomeDashboardWidget
from desktop_tidy.widgets.models import WidgetDefinition, WidgetVisualPreset
from desktop_tidy.widgets.registry import BuiltinWidgetRegistry as ModularWidgetRegistry


class WidgetPluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _show_home_editor(self, widget: HomeDashboardWidget) -> None:
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        if widget.property("layout_locked"):
            QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

    def _widget_rect_in(self, root: QWidget, child: QWidget) -> QRect:
        top_left = root.mapFromGlobal(child.mapToGlobal(QPoint(0, 0)))
        return QRect(top_left, child.size())

    def _widget_top_in(self, root: QWidget, child: QWidget) -> int:
        return root.mapFromGlobal(child.mapToGlobal(QPoint(0, 0))).y()

    def _wait_until(self, predicate, *, timeout_ms: int = 500) -> bool:
        for _ in range(max(1, timeout_ms // 10)):
            if predicate():
                return True
            QTest.qWait(10)
        return bool(predicate())

    def _home_grid_positions(
        self, widget: HomeDashboardWidget
    ) -> dict[str, tuple[int, int, int, int]]:
        grid = widget._module_grid
        return {
            grid.itemAt(index).widget().objectName(): grid.getItemPosition(index)
            for index in range(grid.count())
        }

    def test_clock_plugin_is_registered_and_creates_widget(self) -> None:
        registry = BuiltinWidgetRegistry()
        plugin = registry.get("clock")

        widget = plugin.create_widget(plugin.default_settings())

        self.assertEqual(plugin.id, "clock")
        self.assertEqual(plugin.display_name, "时间面板")
        self.assertTrue(widget.findChildren(QLabel))
        self.assertLessEqual(widget.maximumWidth(), 340)
        self.assertLessEqual(widget.maximumHeight(), 190)

    def test_unknown_widget_type_uses_safe_placeholder(self) -> None:
        registry = BuiltinWidgetRegistry()
        plugin = registry.get("missing-widget")

        self.assertIsInstance(plugin, UnknownWidgetPlugin)
        widget = plugin.create_widget({})
        label = widget.findChild(QLabel)
        self.assertIsNotNone(label)
        self.assertIn("未知功能面板", label.text())
        self.assertIn("missing-widget", label.text())

    def test_modular_registry_exposes_widget_definitions(self) -> None:
        registry = ModularWidgetRegistry()

        definitions = registry.available()
        clock = next(definition for definition in definitions if definition.id == "clock")

        self.assertIsInstance(clock, WidgetDefinition)
        self.assertEqual(clock.display_name, "时间面板")
        self.assertEqual(clock.default_width, 320)
        self.assertEqual(clock.default_height, 190)
        self.assertEqual(clock.max_width, 340)
        self.assertEqual(clock.max_height, 190)

    def test_registry_separates_global_home_from_standalone_widgets(self) -> None:
        registry = ModularWidgetRegistry()

        standalone_ids = [definition.id for definition in registry.available_standalone_widgets()]
        home = registry.home_plugin()

        self.assertEqual(
            standalone_ids,
            [
                "clock",
                "home-recent",
                "home-schedule",
                "home-bookmarks",
                "home-calendar",
                "home-weather",
                "home-world_time",
                "home-ai_usage",
            ],
        )
        self.assertEqual(home.id, "home")
        self.assertEqual(home.definition().display_name, "主标签页")

    def test_standalone_home_recent_uses_interactive_renderer(self) -> None:
        plugin = ModularWidgetRegistry().get("home-recent")
        settings = plugin.default_settings()
        settings["program_usage_items"] = [
            {
                "name": "Editor",
                "path": "C:/Users/Test/Editor.exe",
                "source": "windows-usage",
                "launch_count": 3,
            }
        ]

        widget = plugin.create_widget(settings)
        widget.resize(420, 320)
        widget.show()
        type(self).app.processEvents()

        self.assertIsInstance(widget, HomeDashboardWidget)
        open_button = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        self.assertIsNotNone(open_button)
        open_spy = QSignalSpy(widget.item_open_requested)
        QTest.mouseClick(open_button, Qt.MouseButton.LeftButton)
        self.assertEqual(open_spy.at(0)[0], "C:/Users/Test/Editor.exe")


    def test_standalone_home_modules_start_at_panel_origin(self) -> None:
        registry = ModularWidgetRegistry()

        for widget_id in (
            "home-recent",
            "home-schedule",
            "home-bookmarks",
            "home-calendar",
            "home-weather",
            "home-world_time",
            "home-ai_usage",
        ):
            widget = registry.get(widget_id).create_widget({})
            widget.resize(420, 320)
            widget.show()
            type(self).app.processEvents()

            card = next(iter(widget._module_cards_by_id.values()))
            self.assertEqual(card.y(), 0, widget_id)

    def test_home_component_menu_updates_saved_selection(self) -> None:
        home = HomeDashboardWidget({"modules": ["calendar"], "layout_locked": True})
        menu = home.findChild(QPushButton, "HomeComponentsButton").menu()
        menu.aboutToShow.emit()
        actions = {action.data(): action for action in menu.actions()}
        self.assertTrue(actions["calendar"].isChecked())
        saved = QSignalSpy(home.settings_changed)
        for module_id in ("world_time", "ai_usage"):
            self.assertFalse(actions[module_id].isChecked())
            actions[module_id].trigger()
            self.assertIn(module_id, home._module_cards_by_id)
        restored = HomeDashboardWidget(saved.at(saved.count() - 1)[0])
        menu = restored.findChild(QPushButton, "HomeComponentsButton").menu()
        menu.aboutToShow.emit()
        selected = [action.data() for action in menu.actions() if action.isChecked()]
        self.assertEqual(selected, ["calendar", "world_time", "ai_usage"])
        actions["ai_usage"].trigger()
        self.assertEqual(saved.at(saved.count() - 1)[0]["modules"], ["calendar", "world_time"])
        self.assertTrue(home.property("layout_locked"))

    def test_usage_total_tracks_period_and_missing_import(self) -> None:
        card = AiUsageWidget(None)
        card._finish({"codex": {"2020-04-01": 120}, "deepseek": {}}, "")
        card.period.setCurrentText("累计")
        self.assertEqual(card.total.text(), "120")
        self.assertEqual(card.values["deepseek"].text(), "待导入")
        card._finish({"codex": {"2020-04-01": 120}, "deepseek": {"2020-04-02": 30}}, "")
        self.assertEqual(card.total.text(), "150")
        card.period.setCurrentText("今日")
        self.assertEqual(card.total.text(), "0")

    def test_read_usage_tracks_latest_rate_limits(self) -> None:
        def event(ts: str, week: float, five: float, total: int) -> str:
            return json.dumps({
                "timestamp": ts,
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"total_token_usage": {"total_tokens": total, "input_tokens": total - 100}},
                    "rate_limits": {
                        "plan_type": "plus",
                        "primary": {"used_percent": five, "window_minutes": 300, "resets_at": 1798656807},
                        "secondary": {"used_percent": week, "window_minutes": 10080, "resets_at": 1799243607},
                        "credits": {"balance": "0"},
                    },
                },
            }) + "\n"

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session = root / "sessions" / "2026" / "12" / "rollout-test.jsonl"
            session.parent.mkdir(parents=True)
            session.write_text(
                json.dumps({"timestamp": "2026-12-30T10:00:00Z", "type": "session_meta",
                            "payload": {"model_provider": "openai"}}) + "\n"
                + event("2026-12-30T10:01:00Z", 10.0, 20.0, 1000)
                + event("2026-12-30T11:00:00Z", 14.0, 87.0, 2500),
                encoding="utf-8",
            )
            db = root / "usage.sqlite3"
            first = read_usage(db, root)
            self.assertEqual(sum(first["codex"].values()), 2500)
            self.assertEqual(first["limits"]["timestamp"], "2026-12-30T11:00:00Z")
            self.assertEqual(first["limits"]["plan_type"], "plus")
            self.assertEqual(first["limits"]["weekly"]["used_percent"], 14.0)
            self.assertEqual(first["limits"]["weekly"]["resets_at"], 1799243607)
            self.assertEqual(first["limits"]["five_hour"]["used_percent"], 87.0)
            again = read_usage(db, root)
            self.assertEqual(sum(again["codex"].values()), 2500)
            self.assertEqual(again["limits"]["timestamp"], "2026-12-30T11:00:00Z")

    def test_usage_card_displays_weekly_quota_and_reset(self) -> None:
        reset = datetime.now().replace(microsecond=0) + timedelta(days=6, hours=3)
        card = AiUsageWidget(None)
        card._finish({"codex": {}, "deepseek": {}, "limits": None}, "")
        self.assertEqual(card.quota.text(), "—")
        self.assertEqual(card.quota_reset.text(), "等待 Codex 记录")
        card._finish({
            "codex": {}, "deepseek": {},
            "limits": {
                "plan_type": "plus", "credits": "0",
                "five_hour": {"used_percent": 13.0, "resets_at": int(reset.timestamp()) - 6 * 86400},
                "weekly": {"used_percent": 14.0, "resets_at": int(reset.timestamp())},
            },
        }, "")
        self.assertEqual(card.quota.text(), "86%")
        self.assertEqual(card.quota_reset.text(), f"重置 {reset.strftime('%m/%d %H:%M')}")
        self.assertIn("已用 14%", card.quota.toolTip())
        self.assertIn("5 小时额度剩余 87%", card.quota.toolTip())

    def test_clock_definition_exposes_reusable_visual_metadata(self) -> None:
        registry = ModularWidgetRegistry()

        clock = registry.get("clock").definition()

        self.assertIsInstance(clock.visual, WidgetVisualPreset)
        self.assertEqual(clock.visual.preset_id, "quiet-clock")
        self.assertEqual(clock.visual_preset, "quiet-clock")
        self.assertEqual(clock.accent_color, clock.visual.accent_color)
        self.assertEqual(clock.preview_background, clock.visual.background)
        self.assertEqual(clock.default_width, clock.visual.recommended_width)
        self.assertEqual(clock.default_height, clock.visual.recommended_height)
        self.assertTrue(clock.preview_background)
        self.assertTrue(clock.preview_foreground)
        self.assertTrue(clock.preview_secondary_foreground)
        self.assertIn("#", clock.preview_background)

    def test_clock_widget_keeps_transparent_desktop_style(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("clock")
        definition = plugin.definition()

        widget = plugin.create_widget(plugin.default_settings())

        self.assertNotIn(definition.visual.background, widget.styleSheet())
        self.assertEqual(widget.minimumWidth(), definition.visual.min_width)
        self.assertEqual(widget.maximumWidth(), definition.visual.max_width)

    def test_home_dashboard_plugin_is_registered_and_creates_modules(self) -> None:
        registry = ModularWidgetRegistry()

        plugin = registry.get("home")
        definition = plugin.definition()
        settings = plugin.default_settings()
        settings["program_usage_items"] = [
            {
                "name": "Editor",
                "path": r"D:\Apps\Editor.exe",
                "kind": "file",
                "launch_count": 4,
            }
        ]
        widget = plugin.create_widget(settings)

        self.assertEqual(plugin.id, "home")
        self.assertEqual(definition.display_name, "主标签页")
        self.assertEqual(definition.visual.preset_id, "home-dashboard")
        self.assertIsInstance(widget, QWidget)
        self.assertEqual(widget.objectName(), "HomeDashboardWidgetRoot")
        label_text = "\n".join(label.text() for label in widget.findChildren(QLabel))
        button_text = "\n".join(button.text() for button in widget.findChildren(QPushButton))
        tool_button_text = "\n".join(
            button.text() for button in widget.findChildren(QToolButton)
        )
        for expected in ("常用程序", "今日日程", "网络收藏", "月历", "天气"):
            self.assertIn(expected, label_text)
        self.assertIn("Editor", tool_button_text)
        self.assertIn("4 次", tool_button_text)
        self.assertNotIn("占位", label_text)
        self.assertNotIn("主标签页", label_text)
        self.assertIsNone(widget.findChild(QWidget, "HomeModuleCard-time"))
        self.assertIsNotNone(widget.findChild(QWidget, "HomeHeroPanel"))

    def test_home_modules_use_dashboard_definitions_not_widget_definitions(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")

        definitions = plugin.module_definitions()

        self.assertTrue(definitions)
        self.assertTrue(all(isinstance(entry, DashboardModuleDefinition) for entry in definitions))
        self.assertTrue(all(not isinstance(entry, WidgetDefinition) for entry in definitions))
        self.assertEqual(
            [entry.id for entry in definitions],
            ["recent", "schedule", "bookmarks", "calendar", "weather", "world_time", "ai_usage", "module_manager"],
        )
        self.assertEqual(definitions[0].size, "wide")
        self.assertEqual(definitions[0].preferred_span, 2)
        self.assertEqual(definitions[0].render_mode, "wide")
        self.assertEqual(
            (definitions[0].layout_default_w, definitions[0].layout_default_h),
            (4, 2),
        )
        self.assertEqual(
            (definitions[1].layout_default_w, definitions[1].layout_default_h),
            (4, 3),
        )
        self.assertEqual(definitions[1].layout_max_w, 8)
        self.assertEqual(
            (definitions[3].layout_default_w, definitions[3].layout_default_h),
            (4, 2),
        )
        self.assertEqual(definitions[1].empty_policy, "compact")
        self.assertGreater(definitions[0].priority, definitions[-1].priority)

    def test_home_module_definitions_create_real_module_widgets(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        settings = plugin.default_settings()
        settings["program_usage_items"] = [
            {
                "name": "Editor",
                "path": r"D:\Apps\Editor.exe",
                "kind": "file",
                "launch_count": 4,
            }
        ]

        widgets = [definition.create_widget(settings) for definition in plugin.module_definitions()]

        self.assertTrue(widgets)
        self.assertTrue(all(isinstance(widget, QWidget) for widget in widgets))
        labels = "\n".join(
            label.text()
            for widget in widgets
            for label in widget.findChildren(QLabel)
        )
        self.assertIn("Editor · 4 次", labels)
        self.assertIn("今天没有提醒", labels)

    def test_home_module_fallback_factories_read_module_settings(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        settings = {
            "bookmarks": [{"title": "Legacy", "url": "https://legacy.test"}],
            "weather": {"city": "Legacy", "summary": "Old"},
            "module_settings": {
                "bookmarks": {
                    "bookmarks": [
                        {"title": "Module Link", "url": "https://module.test"}
                    ]
                },
                "weather": {
                    "weather": {"city": "Module City", "summary": "Module Weather"}
                },
            },
        }
        definitions = {entry.id: entry for entry in plugin.module_definitions()}

        widgets = [
            definitions["bookmarks"].create_widget(settings),
            definitions["weather"].create_widget(settings),
        ]

        labels = "\n".join(
            label.text()
            for widget in widgets
            for label in widget.findChildren(QLabel)
        )
        self.assertIn("Module Link", labels)
        self.assertIn("Module City", labels)
        self.assertIn("Module Weather", labels)
        self.assertNotIn("Legacy", labels)

    def test_home_schedule_fallback_module_only_shows_today_reminders(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        today = date.today()
        tomorrow = today + timedelta(days=1)
        settings = {
            "module_settings": {
                "schedule": {
                    "reminders": [
                        {"date": today.isoformat(), "text": "09:00 today"},
                        {"date": tomorrow.isoformat(), "text": "10:00 tomorrow"},
                    ]
                }
            }
        }
        schedule = next(
            definition for definition in plugin.module_definitions() if definition.id == "schedule"
        )

        widget = schedule.create_widget(settings)

        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("09:00 today", labels)
        self.assertNotIn("10:00 tomorrow", labels)

    def test_home_dashboard_treats_invalid_reminder_dates_as_today(self) -> None:
        widget = HomeDashboardWidget(
            {
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {"date": "not-a-date", "text": "09:00 recover config"}
                        ]
                    }
                },
                "reduced_motion": True,
            }
        )

        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("09:00", labels)
        self.assertIn("recover config", labels)

    def test_home_dashboard_can_render_registered_custom_module_without_core_branch(self) -> None:
        def factory(settings, definition, compact, render_mode):
            widget = QLabel(str(settings.get("custom_value", definition.empty_state)))
            widget.setObjectName("HomeModuleCard-custom")
            widget.setProperty("render_mode", render_mode)
            widget.setProperty("compact", compact)
            return widget

        custom = DashboardModuleDefinition(
            id="custom",
            display_name="自定义模块",
            size="normal",
            empty_state="没有内容",
            factory=factory,
        )

        widget = HomeDashboardWidget(
            {"modules": ["custom"], "custom_value": "模块内容", "reduced_motion": True},
            module_definitions=(custom,),
        )
        widget.resize(900, 500)
        widget.show()
        type(self).app.processEvents()

        module = widget.findChild(QLabel, "HomeModuleCard-custom")
        self.assertIsNotNone(module)
        self.assertEqual(module.text(), "模块内容")
        self.assertEqual(widget.property("dashboard_mode"), "medium")

    def test_home_plugin_default_settings_use_overridden_module_definitions(self) -> None:
        custom = DashboardModuleDefinition(
            id="custom",
            display_name="自定义模块",
            size="normal",
            empty_state="没有内容",
            default_visible=True,
        )

        class CustomHomePlugin(ModularWidgetRegistry().home_plugin().__class__):
            def module_definitions(self):
                return (custom,)

        plugin = CustomHomePlugin()

        self.assertEqual(plugin.default_settings()["modules"], ["custom"])

    def test_home_dashboard_reflows_at_width_breakpoints(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        widget = plugin.create_widget(plugin.default_settings())
        widget.show()
        type(self).app.processEvents()

        widget.resize(1100, 700)
        type(self).app.processEvents()
        self.assertEqual(widget.property("layout_units"), 8)
        self.assertEqual(widget.property("layout_columns"), 8)
        self.assertEqual(widget.property("dashboard_mode"), "wide")

        widget.resize(820, 700)
        type(self).app.processEvents()
        self.assertEqual(widget.property("layout_units"), 4)
        self.assertEqual(widget.property("layout_columns"), 4)
        self.assertEqual(widget.property("dashboard_mode"), "medium")

        widget.resize(640, 700)
        type(self).app.processEvents()
        self.assertEqual(widget.property("layout_units"), 1)
        self.assertEqual(widget.property("layout_columns"), 1)
        self.assertEqual(widget.property("dashboard_mode"), "compact")
        self.assertTrue(widget.property("compact_modules"))

    def test_home_dashboard_responsive_geometries_do_not_overlap(self) -> None:
        plugin = ModularWidgetRegistry().get("home")
        widget = plugin.create_widget(plugin.default_settings())
        widget.show()

        for width in (820, 640):
            widget.resize(width, 900)
            type(self).app.processEvents()
            cards = list(widget._module_widgets)
            overlaps = [
                (first.property("module_id"), second.property("module_id"))
                for index, first in enumerate(cards)
                for second in cards[index + 1 :]
                if first.geometry().intersects(second.geometry())
            ]
            self.assertEqual(overlaps, [], f"width={width}: {overlaps}")

    def test_home_dashboard_scrolls_when_module_reaches_last_grid_row(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather"],
                "module_layout": {"weather": {"x": 0, "y": 6, "w": 2, "h": 1}},
                "reduced_motion": True,
            }
        )
        widget.resize(widget.maximumWidth(), widget.maximumHeight())
        widget.show()
        type(self).app.processEvents()

        scroll = widget.findChild(QScrollArea, "HomeDashboardScroll")
        self.assertIsNotNone(scroll)
        self.assertGreater(scroll.verticalScrollBar().maximum(), 0)

    def test_home_dashboard_wide_layout_fills_final_row_and_compacts_empty_cards(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        widget = plugin.create_widget(plugin.default_settings())
        widget.resize(1500, 900)
        widget.show()
        type(self).app.processEvents()

        hero = widget.findChild(QWidget, "HomeHeroPanel")
        self.assertIsNotNone(hero)
        self.assertEqual((hero.minimumHeight(), hero.maximumHeight()), (60, 60))

        schedule = widget.findChild(QWidget, "HomeModuleCard-schedule")
        self.assertIsNotNone(schedule)
        self.assertFalse(schedule.property("compact_empty"))
        self.assertEqual(schedule.property("height_units"), 2)
        self.assertEqual(schedule.maximumHeight(), 276)

        grid = widget._module_grid
        positions = {
            grid.itemAt(index).widget().objectName(): grid.getItemPosition(index)
            for index in range(grid.count())
        }
        weather = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(weather)
        self.assertTrue(weather.property("compact_empty"))
        self.assertEqual(widget.property("layout_units"), 8)
        _row, _column, recent_rows, recent_span = positions["HomeModuleCard-recent"]
        self.assertEqual((recent_span, recent_rows), (4, 2))
        schedule_position = positions["HomeModuleCard-schedule"]
        self.assertEqual((schedule_position[3], schedule_position[2]), (8, 2))
        _row, _column, _row_span, weather_span = positions["HomeModuleCard-weather"]
        self.assertEqual(weather_span, 2)

    def test_home_plugin_default_settings_use_v3_schedule_first_layout(self) -> None:
        plugin = ModularWidgetRegistry().get("home")

        settings = plugin.default_settings()

        self.assertEqual(settings["layout_preset_version"], 3)
        self.assertEqual(
            settings["module_layout"]["recent"],
            {"x": 0, "y": 2, "w": 4, "h": 2},
        )
        self.assertEqual(
            settings["module_layout"]["schedule"],
            {"x": 0, "y": 0, "w": 8, "h": 2},
        )
        self.assertEqual(
            settings["module_layout"]["calendar"],
            {"x": 4, "y": 2, "w": 4, "h": 2},
        )

    def test_home_plugin_preserves_existing_saved_layout_on_upgrade(self) -> None:
        plugin = ModularWidgetRegistry().get("home")
        custom_layout = {
            "recent": {"x": 4, "y": 1, "w": 2, "h": 2},
            "schedule": {"x": 0, "y": 0, "w": 4, "h": 2},
            "calendar": {"x": 0, "y": 3, "w": 3, "h": 2},
        }

        widget = plugin.create_widget(
            {
                "modules": ["recent", "schedule", "calendar"],
                "module_layout": custom_layout,
                "layout_preset_version": 2,
                "reduced_motion": True,
            }
        )

        self.assertEqual(widget._module_layout, custom_layout)

    def test_home_hero_is_minimal_status_bar_with_chinese_date(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        hero = widget.findChild(QWidget, "HomeHeroPanel")
        date_label = widget.findChild(QLabel, "HomeHeroDate")

        self.assertIsNotNone(hero)
        self.assertEqual((hero.minimumHeight(), hero.maximumHeight()), (60, 60))
        self.assertIsNone(widget.findChild(QLabel, "HomeDashboardTitle"))
        self.assertRegex(date_label.text(), r"\d+月\d+日 · 周[一二三四五六日]")
    def test_home_dashboard_module_area_stays_within_unit_width_limit(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1600, 900)
        widget.show()
        type(self).app.processEvents()

        module_area = widget.findChild(QWidget, "HomeModuleArea")
        self.assertIsNotNone(module_area)
        self.assertLessEqual(module_area.width(), 1236)
        self.assertEqual(widget.property("layout_units"), 8)

    def test_home_modules_stay_near_hero_instead_of_sinking_to_bottom(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["calendar", "recent"],
                "reduced_motion": True,
            }
        )
        widget.resize(1600, 900)
        widget.show()
        type(self).app.processEvents()

        hero = widget.findChild(QWidget, "HomeHeroPanel")
        calendar_card = widget.findChild(QWidget, "HomeModuleCard-calendar")
        recent_card = widget.findChild(QWidget, "HomeModuleCard-recent")
        self.assertIsNotNone(hero)
        self.assertIsNotNone(calendar_card)
        self.assertIsNotNone(recent_card)

        hero_bottom = self._widget_top_in(widget, hero) + hero.height()
        first_module_top = min(
            self._widget_top_in(widget, calendar_card),
            self._widget_top_in(widget, recent_card),
        )
        self.assertLessEqual(first_module_top - hero_bottom, 28)

    def test_home_calendar_uses_compact_summary_when_height_is_one_unit(self) -> None:
        widget = HomeDashboardWidget(
            {
                "module_spans": {"calendar": {"w": 3, "h": 1}},
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        calendar_card = widget.findChild(QWidget, "HomeModuleCard-calendar")
        self.assertIsNotNone(calendar_card)
        self.assertEqual(calendar_card.property("presentation"), "strip")
        self.assertEqual(calendar_card.property("height_units"), 1)
        day_buttons = [
            button
            for button in calendar_card.findChildren(QPushButton)
            if button.objectName().startswith("HomeCalendarDay-")
        ]
        self.assertEqual(len(day_buttons), 7)

    def test_home_cards_expose_stable_visual_priority_and_presentation(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule", "recent", "calendar"],
                "module_layout": {
                    "schedule": {"x": 0, "y": 0, "w": 8, "h": 2},
                    "recent": {"x": 0, "y": 2, "w": 4, "h": 2},
                    "calendar": {"x": 4, "y": 2, "w": 4, "h": 2},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1500, 900)
        widget.show()
        type(self).app.processEvents()

        schedule = widget.findChild(QWidget, "HomeModuleCard-schedule")
        recent = widget.findChild(QWidget, "HomeModuleCard-recent")
        calendar_card = widget.findChild(QWidget, "HomeModuleCard-calendar")

        self.assertEqual(schedule.property("visual_priority"), "primary")
        self.assertEqual(schedule.property("presentation"), "expanded")
        self.assertEqual(recent.property("visual_priority"), "secondary")
        self.assertEqual(recent.property("presentation"), "expanded")
        self.assertEqual(calendar_card.property("visual_priority"), "secondary")
        self.assertEqual(calendar_card.property("presentation"), "expanded")
        self.assertIn(
            'HomeModuleCard[visual_priority="primary"]',
            widget.styleSheet(),
        )

        before = {
            card.objectName(): (
                QRect(card.geometry()),
                card.property("visual_priority"),
                card.property("presentation"),
            )
            for card in (schedule, recent, calendar_card)
        }
        widget._set_layout_locked(False)
        type(self).app.processEvents()
        widget._set_layout_locked(True)
        type(self).app.processEvents()
        after = {
            card.objectName(): (
                QRect(card.geometry()),
                card.property("visual_priority"),
                card.property("presentation"),
            )
            for card in (schedule, recent, calendar_card)
        }
        self.assertEqual(after, before)

    def test_home_layered_cards_render_visible_background_pixels(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule", "recent"],
                "module_layout": {
                    "schedule": {"x": 0, "y": 0, "w": 8, "h": 2},
                    "recent": {"x": 0, "y": 2, "w": 4, "h": 2},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1500, 900)
        widget.show()
        type(self).app.processEvents()

        alphas = []
        for object_name in ("HomeModuleCard-schedule", "HomeModuleCard-recent"):
            card = widget.findChild(QWidget, object_name)
            image = QImage(card.size(), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QColor(0, 0, 0, 0))
            card.render(image)
            sample = image.pixelColor(max(1, card.width() - 24), card.height() // 2)
            alphas.append(sample.alpha())

        self.assertGreater(alphas[0], 180)
        self.assertGreater(alphas[1], 160)
        self.assertGreater(alphas[0], alphas[1])

    def test_home_schedule_expanded_card_highlights_next_event(self) -> None:
        now = datetime.now()
        next_event = now + timedelta(hours=1)
        selected_date = next_event.date().isoformat()
        start = next_event.strftime("%H:%M")
        end = (now + timedelta(hours=2)).strftime("%H:%M")
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule"],
                "selected_date": selected_date,
                "module_layout": {"schedule": {"x": 0, "y": 0, "w": 8, "h": 2}},
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {
                                "id": "next-event",
                                "kind": "event",
                                "date": selected_date,
                                "title": "完成界面检查",
                                "start_time": start,
                                "end_time": end,
                                "color": "rose",
                                "alert_minutes": 10,
                            }
                        ]
                    }
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1500, 900)
        widget.show()
        type(self).app.processEvents()

        focus = widget.findChild(QWidget, "HomeScheduleNextFocus")
        list_host = widget.findChild(QWidget, "HomeScheduleTimeList")

        self.assertIsNotNone(focus)
        self.assertIsNotNone(list_host)
        labels = "\n".join(label.text() for label in focus.findChildren(QLabel))
        self.assertIn("接下来", labels)
        self.assertIn("完成界面检查", labels)

    def test_home_dashboard_uses_quieter_card_radius(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        style = widget.styleSheet()

        self.assertIn("border-radius: 14px", style)
        self.assertNotIn("border-radius: 18px", style)

    def test_home_cards_paint_their_surface_inside_scroll_area(self) -> None:
        host = QWidget()
        host.setStyleSheet("background: #ff00ff;")
        host.resize(1400, 800)
        widget = HomeDashboardWidget(
            {"modules": ["recent"], "reduced_motion": True},
            host,
        )
        widget.setGeometry(0, 0, 1284, 800)
        host.show()
        widget.show()
        type(self).app.processEvents()

        image = host.grab().toImage()
        hero = widget.findChild(QWidget, "HomeHeroPanel")
        recent = widget.findChild(QWidget, "HomeModuleCard-recent")
        self.assertIsNotNone(hero)
        self.assertIsNotNone(recent)

        for card in (hero, recent):
            sample = card.mapTo(host, card.rect().center())
            red, green, blue, _alpha = image.pixelColor(sample).getRgb()
            self.assertLess(max(red, green, blue), 96)

    def test_home_recent_empty_state_is_short_and_action_oriented(self) -> None:
        widget = HomeDashboardWidget(
            {
                "program_usage_items": [],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )

        card = widget.findChild(QWidget, "HomeModuleCard-recent")
        self.assertIsNotNone(card)
        labels = "\n".join(label.text() for label in card.findChildren(QLabel))

        self.assertIsNone(widget.findChild(QPushButton, "HomeRecentRefreshButton"))
        self.assertIn("尚未积累启动记录", labels)

    def test_home_recent_source_text_reflects_seven_day_launch_window(self) -> None:
        widget = HomeDashboardWidget(
            {
                "program_usage_items": [
                    {
                        "name": "Editor",
                        "path": "C:/Apps/Editor.exe",
                        "launch_count": 3,
                    }
                ],
                "reduced_motion": True,
            }
        )
        card = widget.findChild(QWidget, "HomeModuleCard-recent")
        self.assertIsNotNone(card)
        labels = "\n".join(label.text() for label in card.findChildren(QLabel))
        self.assertIn("统计：近 7 天启动次数", labels)

    def test_home_bookmarks_empty_state_requests_settings_from_card(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.home_settings_requested)

        button = widget.findChild(QPushButton, "HomeBookmarkAddButton")
        self.assertIsNotNone(button)
        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))

        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        self.assertEqual(settings_spy.count(), 1)
        self.assertEqual(settings_spy.at(0)[0], "bookmarks")

    def test_home_weather_empty_state_stays_compact_with_configure_action(self) -> None:
        widget = HomeDashboardWidget({"weather": {}, "reduced_motion": True})

        card = widget.findChild(QWidget, "HomeModuleCard-weather")

        self.assertIsNotNone(card)
        self.assertTrue(card.property("compact_empty"))
        self.assertLessEqual(card.maximumHeight(), 132)
        self.assertIsNotNone(widget.findChild(QPushButton, "HomeWeatherConfigureButton"))

    def test_home_schedule_title_uses_selected_date_when_not_today(self) -> None:
        today = date.today()
        selected = today + timedelta(days=1)
        widget = HomeDashboardWidget(
            {
                "selected_date": selected.isoformat(),
                "reduced_motion": True,
            }
        )

        schedule = widget.findChild(QWidget, "HomeModuleCard-schedule")
        self.assertIsNotNone(schedule)
        labels = "\n".join(label.text() for label in schedule.findChildren(QLabel))

        self.assertIn(f"{selected:%m-%d} 日程", labels)
        self.assertIn("选中日期", labels)
        self.assertNotIn("今日日程", labels)

    def test_home_dashboard_editor_updates_visible_module_order(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")
        widget = plugin.create_widget(plugin.default_settings())
        spy = QSignalSpy(widget.settings_changed)

        widget.set_module_visible("weather", False)

        self.assertEqual(spy.count(), 1)
        settings = spy.at(0)[0]
        self.assertNotIn("weather", settings["modules"])

        spy = QSignalSpy(widget.settings_changed)
        widget.set_module_visible("weather", True)
        widget.move_module("weather", -1)

        self.assertGreaterEqual(spy.count(), 2)
        latest = spy.at(spy.count() - 1)[0]
        modules = latest["modules"]
        self.assertLess(modules.index("weather"), len(modules) - 1)

    def test_home_dashboard_has_lock_button_instead_of_editor(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        self.assertIsNone(widget.findChild(QPushButton, "HomeEditButton"))
        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))
        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        self.assertTrue(widget.property("layout_locked"))
        self.assertEqual(lock_button.text(), "")
        self.assertFalse(lock_button.icon().isNull())
        locked_icon_key = lock_button.icon().cacheKey()

        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertFalse(latest["layout_locked"])
        self.assertFalse(widget.property("layout_locked"))
        self.assertEqual(lock_button.text(), "")
        self.assertFalse(lock_button.icon().isNull())
        self.assertNotEqual(lock_button.icon().cacheKey(), locked_icon_key)

    def test_home_locking_after_committed_move_preserves_layout(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather"],
                "module_layout": {
                    "weather": {"x": 0, "y": 0, "w": 2, "h": 1}
                },
                "reduced_motion": True,
            }
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._set_layout_locked(False)
        self.assertTrue(widget._set_module_position("weather", 2, 1))
        widget._set_layout_locked(True, emit=True)

        self.assertEqual(
            widget._module_layout["weather"],
            {"x": 2, "y": 1, "w": 2, "h": 1},
        )
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(
            latest["module_layout"]["weather"],
            {"x": 2, "y": 1, "w": 2, "h": 1},
        )

    def test_home_hero_weather_uses_structured_status_group(self) -> None:
        widget = HomeDashboardWidget(
            {
                "weather": {"city": "Bristol", "summary": "等待天气数据"},
                "reduced_motion": True,
            }
        )

        status = widget.findChild(QWidget, "HomeHeroWeatherStatus")
        city = widget.findChild(QLabel, "HomeHeroWeatherCity")
        summary = widget.findChild(QLabel, "HomeHeroWeatherSummary")

        self.assertIsNotNone(status)
        self.assertIsNotNone(city)
        self.assertIsNotNone(summary)
        self.assertEqual(city.text(), "Bristol")
        self.assertEqual(summary.text(), "等待天气数据")
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()
        city_center = city.mapTo(status, city.rect().center()).y()
        summary_center = summary.mapTo(status, summary.rect().center()).y()
        self.assertLessEqual(abs(city_center - summary_center), 12)
        self.assertLessEqual(status.height(), 48)
        self.assertGreaterEqual(status.width(), 160)
        self.assertLessEqual(status.width(), 280)
        self.assertGreater(status.width(), status.height() * 4)

    def test_home_lock_toggle_preserves_module_geometry_and_layout(self) -> None:
        items = [
            {
                "name": f"Application {index}.lnk",
                "path": fr"D:\\Desktop\\Application {index}.lnk",
                "kind": "file",
                "source": "app",
            }
            for index in range(8)
        ]
        widget = HomeDashboardWidget(
            {
                "modules": ["recent", "schedule", "calendar"],
                "module_layout": {
                    "recent": {"x": 0, "y": 0, "w": 3, "h": 3},
                    "schedule": {"x": 3, "y": 0, "w": 2, "h": 1},
                    "calendar": {"x": 5, "y": 0, "w": 3, "h": 2},
                },
                "recent_items": items,
                "layout_locked": False,
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        cards = {
            module_id: widget.findChild(QWidget, f"HomeModuleCard-{module_id}")
            for module_id in ("recent", "schedule", "calendar")
        }
        self.assertTrue(all(card is not None for card in cards.values()))
        before_geometry = {
            module_id: QRect(card.geometry())
            for module_id, card in cards.items()
        }
        before_layout = {
            module_id: dict(item)
            for module_id, item in widget._module_layout.items()
        }

        widget._set_layout_locked(True, emit=True)
        type(self).app.processEvents()

        self.assertEqual(
            {
                module_id: QRect(card.geometry())
                for module_id, card in cards.items()
            },
            before_geometry,
        )
        self.assertEqual(widget._module_layout, before_layout)
        self.assertEqual(settings_spy.count(), 1)
        latest = settings_spy.at(0)[0]
        self.assertTrue(latest["layout_locked"])
        self.assertEqual(latest["module_layout"], before_layout)

    def test_home_recent_extra_height_stays_below_content(self) -> None:
        items = [
            {
                "name": f"Application {index}",
                "path": fr"D:\\Apps\\Application {index}.exe",
                "kind": "file",
                "source": "windows-usage",
                "launch_count": 8 - index,
            }
            for index in range(8)
        ]
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {
                    "recent": {"x": 0, "y": 0, "w": 3, "h": 3},
                },
                "program_usage_items": items,
                "layout_locked": False,
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-recent")
        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        self.assertIsNotNone(card)
        self.assertIsNotNone(grid)
        source = next(
            label
            for label in card.findChildren(QLabel)
            if label.text().startswith("统计：")
        )

        self.assertLessEqual(source.height(), source.sizeHint().height() + 4)
        self.assertLessEqual(grid.y() - (source.y() + source.height()), 12)
        self.assertGreaterEqual(card.height() - (grid.y() + grid.height()), 72)

    def test_home_lock_controls_fade_without_moving_cards(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {
                    "recent": {"x": 0, "y": 0, "w": 3, "h": 2},
                },
                "layout_locked": True,
                "reduced_motion": False,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-recent")
        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-recent")
        self.assertIsNotNone(card)
        self.assertIsNotNone(handle)
        geometry = QRect(card.geometry())

        widget._set_layout_locked(False)
        type(self).app.processEvents()

        self.assertEqual(card.geometry(), geometry)
        self.assertTrue(handle.isVisible())
        self.assertIsNotNone(handle.graphicsEffect())
        self.assertTrue(self._wait_until(lambda: handle.graphicsEffect() is None))

        widget._set_layout_locked(True)
        type(self).app.processEvents()

        self.assertEqual(card.geometry(), geometry)
        self.assertTrue(handle.isVisible())
        self.assertIsNotNone(handle.graphicsEffect())
        self.assertTrue(
            self._wait_until(
                lambda: not handle.isVisible() and handle.graphicsEffect() is None
            )
        )

    def test_home_event_filter_ignores_events_during_teardown(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "layout_locked": True,
                "reduced_motion": True,
            }
        )
        card = widget.findChild(QWidget, "HomeModuleCard-recent")
        self.assertIsNotNone(card)
        original_locked = widget._layout_locked

        del widget._layout_locked
        try:
            self.assertFalse(widget.eventFilter(card, QEvent(QEvent.Type.MouseMove)))
        finally:
            widget._layout_locked = original_locked

    def test_home_schedule_empty_state_uses_date_context_and_settings_action(self) -> None:
        today = date.today()
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule"],
                "module_layout": {
                    "schedule": {"x": 0, "y": 0, "w": 2, "h": 2},
                },
                "selected_date": today.isoformat(),
                "reduced_motion": True,
            }
        )
        settings_spy = QSignalSpy(widget.home_settings_requested)
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-schedule")
        day_number = widget.findChild(QLabel, "HomeScheduleDateNumber")
        date_context = widget.findChild(QLabel, "HomeScheduleDateContext")
        empty_state = widget.findChild(QWidget, "HomeScheduleEmptyState")
        add_button = widget.findChild(QPushButton, "HomeScheduleAddButton")

        self.assertIsNotNone(card)
        self.assertFalse(card.property("compact_empty"))
        self.assertIsNotNone(day_number)
        self.assertEqual(day_number.text(), str(today.day))
        self.assertIsNotNone(date_context)
        self.assertIn(f"{today.month}月", date_context.text())
        self.assertIsNotNone(empty_state)
        self.assertGreater(empty_state.height(), 100)
        self.assertIsNotNone(add_button)

        QTest.mouseClick(add_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        self.assertEqual(settings_spy.count(), 1)
        self.assertEqual(settings_spy.at(0)[0], "schedule")


    def test_home_module_order_changes_without_inline_editor(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        widget.move_module("schedule", 1)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))

    def test_home_inline_setting_changes_do_not_create_editor(self) -> None:
        widget = HomeDashboardWidget(
            {"selected_date": "2026-06-07", "reduced_motion": True}
        )
        widget._add_reminder("09:00 Standup")
        widget._add_bookmark("Docs", "https://docs.test")
        widget._save_weather("London", "Cloudy")
        type(self).app.processEvents()

        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))

    def test_home_module_drag_handles_only_show_when_layout_unlocked(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-weather")
        self.assertIsNotNone(handle)
        self.assertFalse(handle.isVisible())

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-weather")
        self.assertIsNotNone(handle)
        self.assertTrue(handle.isVisible())

    def test_home_modules_can_be_freely_dragged_to_grid_position_when_unlocked(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather"],
                "module_spans": {"weather": {"w": 2, "h": 1}},
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-weather")
        self.assertIsNotNone(handle)
        center = handle.rect().center()
        delta = QPoint(
            int(round(widget._module_unit_step() * 2)),
            int(round(widget._module_height_step())),
        )
        release_pos = widget.mapFromGlobal(handle.mapToGlobal(center + delta))

        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(handle, center + delta, delay=10)
        type(self).app.processEvents()

        positions = self._home_grid_positions(widget)
        row, column, _row_span, _column_span = positions["HomeModuleCard-weather"]
        self.assertEqual((row, column), (1, 2))
        self.assertEqual(settings_spy.count(), 0)

        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=release_pos)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_layout"]["weather"]["x"], 2)
        self.assertEqual(latest["module_layout"]["weather"]["y"], 1)

    def test_home_module_free_drag_does_not_move_neighbor_module(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather", "recent"],
                "module_spans": {
                    "weather": {"w": 2, "h": 1},
                    "recent": {"w": 4, "h": 1},
                },
                "module_positions": {
                    "weather": {"x": 0, "y": 0},
                    "recent": {"x": 4, "y": 0},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(card)
        start = card.rect().center()
        delta = QPoint(0, int(round(widget._module_height_step())))
        release_pos = widget.mapFromGlobal(card.mapToGlobal(start + delta))

        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(card, start + delta, delay=10)
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=release_pos)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        positions = self._home_grid_positions(widget)
        weather_row, weather_column, _row_span, weather_span = positions["HomeModuleCard-weather"]
        recent_row, recent_column, _row_span, recent_span = positions["HomeModuleCard-recent"]
        self.assertEqual((weather_row, weather_column, weather_span), (1, 0, 2))
        self.assertEqual((recent_row, recent_column, recent_span), (0, 4, 4))
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["modules"], ["weather", "recent"])
        self.assertEqual(latest["module_layout"]["recent"]["x"], 4)
        self.assertEqual(latest["module_layout"]["recent"]["y"], 0)
        self.assertEqual(latest["module_layout"]["recent"]["w"], 4)

    def test_home_drag_conflict_keeps_last_legal_preview_position(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather", "recent"],
                "module_layout": {
                    "weather": {"x": 0, "y": 0, "w": 2, "h": 1},
                    "recent": {"x": 4, "y": 0, "w": 4, "h": 1},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-weather")
        self.assertIsNotNone(handle)
        center = handle.rect().center()
        legal_delta = QPoint(0, int(round(widget._module_height_step())))
        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=center)
        QTest.mouseMove(handle, center + legal_delta, delay=10)
        type(self).app.processEvents()
        self.assertEqual(widget._module_layout["weather"]["y"], 1)

        invalid_release = widget._module_drag_start_global + QPoint(
            int(round(widget._module_unit_step() * 4)),
            0,
        )
        widget._update_module_drag_for_global_pos(invalid_release)
        self.assertTrue(widget._drag_outline.isVisible())
        self.assertEqual(widget.cursor().shape(), Qt.CursorShape.ForbiddenCursor)
        self.assertEqual(widget._drag_outline.geometry(), widget._module_cards_by_id["weather"].geometry())
        widget._finish_module_drag(commit=True, global_pos=invalid_release)
        type(self).app.processEvents()

        self.assertEqual(widget._module_layout["weather"]["x"], 0)
        self.assertEqual(widget._module_layout["weather"]["y"], 1)
        self.assertGreaterEqual(settings_spy.count(), 1)
        self.assertTrue(widget._drag_outline.isHidden())
        saved_count = settings_spy.count()
        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=center)
        widget._update_module_drag_for_global_pos(widget._module_drag_start_global - legal_delta)
        self.assertEqual(widget._module_layout["weather"]["y"], 0)
        QTest.keyClick(widget, Qt.Key.Key_Escape)
        self.assertFalse(widget._module_drag_source_id)
        self.assertEqual(widget._module_layout["weather"]["y"], 1)
        self.assertEqual(settings_spy.count(), saved_count)

    def test_home_module_edge_resize_snaps_to_unit_width(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(card)

        start = QPoint(card.width() - 2, card.height() // 2)
        release_pos = widget.mapFromGlobal(card.mapToGlobal(start + QPoint(-220, 0)))
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(card, start + QPoint(-220, 0), delay=10)
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=release_pos)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_layout"]["weather"]["w"], 1)
        self.assertEqual(latest["module_layout"]["weather"]["h"], 1)

        grid = widget._module_grid
        positions = {
            grid.itemAt(index).widget().objectName(): grid.getItemPosition(index)
            for index in range(grid.count())
        }
        _row, _column, _row_span, weather_span = positions["HomeModuleCard-weather"]
        self.assertEqual(weather_span, 1)

    def test_home_module_edge_resize_previews_grid_before_release(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["weather", "recent"],
                "module_spans": {
                    "weather": {"w": 2, "h": 1},
                    "recent": {"w": 4, "h": 1},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(card)
        start = QPoint(card.width() - 2, card.height() // 2)
        release_pos = widget.mapFromGlobal(card.mapToGlobal(start + QPoint(-220, 0)))

        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(card, start + QPoint(-220, 0), delay=10)
        type(self).app.processEvents()

        positions = self._home_grid_positions(widget)
        _row, _column, _row_span, weather_span = positions["HomeModuleCard-weather"]
        self.assertEqual(weather_span, 1)
        self.assertEqual(settings_spy.count(), 0)

        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=release_pos)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_layout"]["weather"]["w"], 1)

    def test_home_module_grid_does_not_force_final_row_to_fill_width(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["calendar", "recent"],
                "module_spans": {
                    "calendar": {"w": 3, "h": 2},
                    "recent": {"w": 4, "h": 1},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        positions = self._home_grid_positions(widget)
        _row, _column, _row_span, calendar_span = positions["HomeModuleCard-calendar"]
        _row, _column, _row_span, recent_span = positions["HomeModuleCard-recent"]
        self.assertEqual(calendar_span, 3)
        self.assertEqual(recent_span, 4)

    def test_home_module_resize_does_not_change_neighbor_span(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["calendar", "recent"],
                "module_spans": {
                    "calendar": {"w": 3, "h": 2},
                    "recent": {"w": 4, "h": 1},
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        changed = widget._set_module_span("calendar", width=2, height=2)
        type(self).app.processEvents()

        self.assertTrue(changed)
        positions = self._home_grid_positions(widget)
        _row, _column, _row_span, calendar_span = positions["HomeModuleCard-calendar"]
        _row, _column, _row_span, recent_span = positions["HomeModuleCard-recent"]
        self.assertEqual(calendar_span, 2)
        self.assertEqual(recent_span, 4)

    def test_home_module_edge_resize_is_limited_to_current_row_units(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(card)

        start = QPoint(card.width() - 2, card.height() // 2)
        release_pos = widget.mapFromGlobal(card.mapToGlobal(start + QPoint(2000, 0)))
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(card, start + QPoint(2000, 0), delay=10)
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=release_pos)
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertLessEqual(latest["module_layout"]["weather"]["w"], 8)

    def test_home_module_custom_unit_width_is_restored_from_settings(self) -> None:
        widget = HomeDashboardWidget(
            {"module_spans": {"weather": 1}, "reduced_motion": True}
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        grid = widget._module_grid
        positions = {
            grid.itemAt(index).widget().objectName(): grid.getItemPosition(index)
            for index in range(grid.count())
        }
        _row, _column, _row_span, weather_span = positions["HomeModuleCard-weather"]
        self.assertEqual(weather_span, 1)

    def test_home_module_drag_release_outside_card_clears_drag_state(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()

        lock_button = widget.findChild(QPushButton, "HomeLayoutLockButton")
        self.assertIsNotNone(lock_button)
        QTest.mouseClick(lock_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-weather")
        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(handle)
        self.assertIsNotNone(card)

        QTest.mousePress(handle, Qt.MouseButton.LeftButton, pos=handle.rect().center())
        QTest.mouseMove(handle, handle.rect().center() + QPoint(24, 0), delay=10)
        QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
        type(self).app.processEvents()

        self.assertEqual(widget._module_drag_source_id, "")
        self.assertFalse(widget._module_drag_started)
        self.assertFalse(card.property("dragging"))

    def test_home_dashboard_has_no_inline_editor_to_overlap_cards(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))
        self.assertIsNone(widget.findChild(QPushButton, "HomeEditButton"))

    def test_home_main_cards_do_not_expose_editor_inputs(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        self.assertIsNone(widget.findChild(QLineEdit, "HomeReminderInput"))
        self.assertIsNone(widget.findChild(QLineEdit, "HomeBookmarkTitleInput"))
        self.assertIsNone(widget.findChild(QLineEdit, "HomeBookmarkUrlInput"))
        self.assertIsNone(widget.findChild(QLineEdit, "HomeWeatherCityInput"))
        self.assertIsNone(widget.findChild(QLineEdit, "HomeWeatherSummaryInput"))
        self.assertIsNone(widget.findChild(QPushButton, "HomeReminderAddButton"))
        self.assertIsNone(widget.findChild(QPushButton, "HomeWeatherSaveButton"))

    def test_home_dashboard_reduced_motion_disables_entry_animation(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")

        widget = plugin.create_widget({"reduced_motion": True})

        self.assertTrue(widget.property("reduced_motion"))
        self.assertIsNone(widget.graphicsEffect())

    def test_home_dashboard_uses_readable_chinese_text(self) -> None:
        registry = ModularWidgetRegistry()
        plugin = registry.get("home")

        definition = plugin.definition()
        widget = plugin.create_widget(plugin.default_settings())
        label_text = "\n".join(label.text() for label in widget.findChildren(QLabel))

        self.assertEqual(definition.display_name, "主标签页")
        self.assertIn("今天", label_text)
        self.assertIn("常用程序", label_text)
        self.assertIn("今日日程", label_text)
        self.assertIn("网络收藏", label_text)
        self.assertIn("天气", label_text)
        self.assertNotIn("涓", label_text)
        self.assertNotIn("锟", label_text)

    def test_home_recent_items_use_48px_icon_grid_and_hide_shortcut_suffix(self) -> None:
        items = [
            {
                "name": f"Application {index}",
                "path": fr"D:\Apps\Application {index}.exe",
                "kind": "file",
                "source": "windows-usage",
                "launch_count": 8 - index,
            }
            for index in range(8)
        ]
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {"recent": {"x": 0, "y": 0, "w": 3, "h": 2}},
                "program_usage_items": items,
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        buttons = [
            button
            for button in grid.findChildren(QToolButton)
            if button.objectName().startswith("HomeProgramUsageOpen-")
        ]

        self.assertEqual(len(buttons), 6)
        self.assertEqual(buttons[0].iconSize(), QSize(48, 48))
        self.assertFalse(buttons[0].icon().isNull())
        self.assertNotIn(".exe", buttons[0].text().lower())
        self.assertEqual(grid.property("column_count"), 3)
        self.assertEqual(grid.property("visible_item_count"), 6)
        self.assertEqual(grid.property("hidden_item_count"), 2)

    def test_home_recent_icon_grid_uses_one_column_at_one_unit_width(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {"recent": {"x": 0, "y": 0, "w": 1, "h": 2}},
                "program_usage_items": [
                    {"name": "One", "path": "D:/One.exe", "launch_count": 2},
                    {"name": "Two", "path": "D:/Two.exe", "launch_count": 1},
                ],
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")

        self.assertIsNotNone(grid)
        self.assertEqual(grid.property("column_count"), 1)

    def test_home_recent_icon_grid_capacity_tracks_module_width_and_height(self) -> None:
        items = [
            {
                "name": f"Application {index}",
                "path": fr"D:\Apps\Application {index}.exe",
                "launch_count": 8 - index,
            }
            for index in range(8)
        ]
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {"recent": {"x": 0, "y": 0, "w": 2, "h": 1}},
                "program_usage_items": items,
                "reduced_motion": True,
            }
        )
        widget.resize(1280, 760)
        widget.show()
        type(self).app.processEvents()

        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        self.assertIsNotNone(grid)
        self.assertEqual(grid.property("visible_item_count"), 2)
        self.assertEqual(grid.property("hidden_item_count"), 6)

        widget._set_module_span("recent", width=4, height=2)
        type(self).app.processEvents()
        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        self.assertEqual(grid.property("visible_item_count"), 8)
        self.assertEqual(grid.property("hidden_item_count"), 0)
    def test_home_recent_item_button_exposes_path_tooltip_for_duplicate_names(self) -> None:
        widget = HomeDashboardWidget(
            {
                "program_usage_items": [
                    {"name": "Editor", "path": r"D:\Work\Editor.exe", "launch_count": 2},
                    {"name": "Editor", "path": r"E:\Archive\Editor.exe", "launch_count": 1},
                ],
                "reduced_motion": True,
            }
        )

        first = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        second = widget.findChild(QToolButton, "HomeProgramUsageOpen-1")
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertIn("2 次", first.text())
        self.assertIn(r"D:\Work\Editor.exe", first.toolTip())
        self.assertIn(r"E:\Archive\Editor.exe", second.toolTip())

    def test_home_card_edit_affordance_only_appears_when_unlocked(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "layout_locked": True,
                "reduced_motion": True,
            }
        )
        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-recent")
        inline = widget._inline_button("操作", widget)

        self.assertIsNotNone(handle)
        self.assertTrue(handle.isHidden())
        self.assertGreaterEqual(inline.minimumHeight(), 32)

        widget._set_layout_locked(False)
        type(self).app.processEvents()

        handle = widget.findChild(QPushButton, "HomeModuleDragHandle-recent")
        self.assertFalse(handle.isHidden())

    def test_home_recent_item_button_exposes_recent_source_in_tooltip(self) -> None:
        widget = HomeDashboardWidget(
            {
                "program_usage_items": [
                    {
                        "name": "Editor",
                        "path": r"D:\Apps\Editor.exe",
                        "launch_count": 5,
                    },
                    {
                        "name": "Terminal",
                        "path": r"D:\Apps\Terminal.exe",
                        "launch_count": 2,
                    },
                ],
                "reduced_motion": True,
            }
        )

        first_button = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        second_button = widget.findChild(QToolButton, "HomeProgramUsageOpen-1")
        self.assertIsNotNone(first_button)
        self.assertIsNotNone(second_button)
        self.assertIn("近 7 天启动 5 次", first_button.toolTip())
        self.assertIn("近 7 天启动 2 次", second_button.toolTip())

    def test_home_recent_module_displays_program_usage_window_hint(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        label_text = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("统计：近 7 天启动次数", label_text)

    def test_home_recent_item_button_emits_open_request(self) -> None:
        widget = HomeDashboardWidget(
            {
                "program_usage_items": [
                    {"name": "Editor", "path": r"D:\Apps\Editor.exe", "launch_count": 3}
                ],
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        spy = QSignalSpy(widget.item_open_requested)

        button = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        self.assertIsNotNone(button)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        self.assertEqual(spy.count(), 1)
        self.assertEqual(spy.at(0)[0], r"D:\Apps\Editor.exe")

    def test_home_recent_has_no_manual_refresh_button(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        button = widget.findChild(QPushButton, "HomeRecentRefreshButton")
        self.assertIsNone(button)

    def test_home_recent_clear_button_is_not_exposed_for_windows_recent(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        button = widget.findChild(QPushButton, "HomeRecentClearButton")
        self.assertIsNone(button)

    def test_home_bookmarks_can_add_open_and_delete(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)
        open_spy = QSignalSpy(widget.url_open_requested)

        widget._add_bookmark("OpenAI", "https://openai.com")
        type(self).app.processEvents()

        self.assertGreaterEqual(settings_spy.count(), 1)
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["bookmarks"]["bookmarks"], [{"title": "OpenAI", "url": "https://openai.com"}])

        open_button = widget.findChild(QPushButton, "HomeBookmarkOpen-0")
        delete_action = widget.findChild(QAction, "HomeBookmarkDelete-0")
        self.assertIsNotNone(open_button)
        self.assertIsNotNone(delete_action)

        QTest.mouseClick(open_button, Qt.MouseButton.LeftButton)
        self.assertEqual(open_spy.count(), 1)
        self.assertEqual(open_spy.at(0)[0], "https://openai.com")

        menu_button = widget.findChild(QPushButton, "HomeBookmarkMenu-0")
        self.assertIn(delete_action, menu_button.menu().actions())
        delete_action.trigger()
        type(self).app.processEvents()
        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["bookmarks"]["bookmarks"], [])

    def test_home_details_expand_switch_and_restore_in_all_widths(self) -> None:
        selected = date.today().isoformat()
        widget = HomeDashboardWidget({
            "reminders": [
                {"kind": "task", "id": str(i), "date": selected, "title": f"Task {i}"}
                for i in range(20)
            ],
            "bookmarks": [{"title": f"Page {i}", "url": f"https://example.org/{i}"} for i in range(18)],
            "reduced_motion": True,
        })
        widget.show()
        changes = QSignalSpy(widget.settings_changed)
        opened = QSignalSpy(widget.url_open_requested)
        for width, columns in ((620, 1), (880, 4), (1200, 8)):
            with self.subTest(columns=columns):
                widget.resize(width, 720)
                self.app.processEvents()
                cards = widget._module_cards_by_id
                self.assertEqual(widget._layout_columns, columns)
                original = {key: card.geometry() for key, card in cards.items()}
                weather = cards["weather"]
                cards["schedule"].findChild(QPushButton, "HomeDetailsToggle").click()
                self.app.processEvents()
                self.assertGreater(cards["schedule"].height(), original["schedule"].height())
                self.assertGreater(cards["recent"].y(), original["recent"].y())
                self.assertIsNotNone(cards["schedule"].findChild(QPushButton, "HomeScheduleTaskDone-19"))
                cards["bookmarks"].findChild(QPushButton, "HomeDetailsToggle").click()
                self.app.processEvents()
                self.assertEqual(cards["schedule"].geometry(), original["schedule"])
                scroll = cards["bookmarks"].findChild(QScrollArea, "HomeExpandedScroll")
                self.assertGreater(scroll.verticalScrollBar().maximum(), 0)
                last = cards["bookmarks"].findChild(QPushButton, "HomeBookmarkOpen-17")
                scroll.ensureWidgetVisible(last)
                last.click()
                self.assertEqual(opened.at(opened.count()-1)[0], "https://example.org/17")
                cards["bookmarks"].findChild(QPushButton, "HomeDetailsToggle").click()
                self.assertEqual(original, {key: card.geometry() for key, card in cards.items()})
                self.assertIs(cards["weather"], weather)
        self.assertEqual(changes.count(), 0)

    def test_home_date_selection_reuses_day_buttons_and_updates_expanded_schedule(self) -> None:
        selected = date(2026, 3, 17)
        tomorrow = selected + timedelta(days=1)
        entries = [{"id": str(i), "kind": "task", "date": selected.isoformat(), "title": str(i)}
                   for i in range(9)]
        entries.append({"id": "tomorrow", "kind": "task", "date": tomorrow.isoformat(), "title": "Follow up"})
        widget = HomeDashboardWidget({"selected_date": selected.isoformat(), "reminders": entries})
        widget.resize(1200, 720)
        widget.show()
        self.app.processEvents()
        cards = widget._module_cards_by_id
        stable = {key: card for key, card in cards.items() if key != "schedule"}
        cards["schedule"].findChild(QPushButton, "HomeDetailsToggle").click()
        if selected != date.today():
            self.assertNotIn("今日待办", [label.text() for label in cards["schedule"].findChildren(QLabel)])
        day = cards["calendar"].findChild(QPushButton, f"HomeCalendarDay-{tomorrow}")
        day.click()
        cards["schedule"].findChild(QPushButton, "HomeScheduleTaskDone-tomorrow").click()
        self.assertFalse(day.property("has_reminder"))
        cards["schedule"].findChild(QPushButton, "HomeScheduleUndoButton").click()
        self.assertTrue(day.property("has_reminder"))
        self.assertEqual(widget._expanded_module, "schedule")
        self.assertTrue(all(cards[key] is card for key, card in stable.items()))
        cards["calendar"].findChild(QPushButton, "HomeCalendarNextMonthButton").click()
        self.assertEqual(widget._selected_date(), date(2026, 4, 18))
        self.assertIsNot(cards["calendar"], stable["calendar"])
        self.assertTrue(any("04-18" in label.text() and "没有安排" in label.text()
                            for label in cards["schedule"].findChildren(QLabel)))
        widget._toggle_layout_lock()
        QTest.qWait(150)
        self.assertEqual(widget._expanded_module, "")

    def test_home_one_row_schedule_names_the_selected_empty_day(self) -> None:
        tomorrow = date.today() + timedelta(days=1)
        widget = HomeDashboardWidget({
            "modules": ["schedule"], "selected_date": tomorrow.isoformat(),
            "module_layout": {"schedule": {"x": 0, "y": 0, "w": 4, "h": 1}},
        })
        labels = [label.text() for label in widget.findChildren(QLabel)]
        self.assertIn(f"{tomorrow:%m-%d} 没有安排。", labels)
        self.assertNotIn("今天没有安排。", labels)

    def test_home_bookmarks_update_existing_url_instead_of_duplicating(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._add_bookmark("OpenAI", "openai.com")
        widget._add_bookmark("OpenAI Docs", "https://openai.com")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(
            latest["module_settings"]["bookmarks"]["bookmarks"],
            [{"title": "OpenAI Docs", "url": "https://openai.com"}],
        )

    def test_home_bookmarks_can_be_edited(self) -> None:
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "module_settings": {
                    "bookmarks": {
                        "bookmarks": [
                            {"title": "Docs", "url": "https://docs.test"},
                        ],
                    },
                },
            }
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._update_bookmark(0, "Docs New", "docs-new.test")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [{"title": "Docs New", "url": "https://docs-new.test"}]
        self.assertEqual(latest["module_settings"]["bookmarks"]["bookmarks"], expected)
        self.assertEqual(latest["module_settings"]["bookmarks"]["bookmarks"], expected)

    def test_home_bookmarks_reject_invalid_urls_without_saving(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._add_bookmark("Broken", "not a url")
        type(self).app.processEvents()

        self.assertEqual(settings_spy.count(), 0)
        self.assertIsNone(widget.findChild(QPushButton, "HomeBookmarkOpen-0"))

    def test_home_bookmarks_read_module_settings_before_legacy_root_settings(self) -> None:
        widget = HomeDashboardWidget(
            {
                "bookmarks": [{"title": "Legacy", "url": "https://legacy.test"}],
                "module_settings": {
                    "bookmarks": {
                        "bookmarks": [{"title": "Module", "url": "https://module.test"}]
                    }
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        open_spy = QSignalSpy(widget.url_open_requested)

        button = widget.findChild(QPushButton, "HomeBookmarkOpen-0")
        self.assertIsNotNone(button)
        self.assertEqual(button.text(), "Module")
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        self.assertEqual(open_spy.count(), 1)
        self.assertEqual(open_spy.at(0)[0], "https://module.test")

    def test_home_bookmarks_settings_reader_prefers_module_settings(self) -> None:
        widget = HomeDashboardWidget(
            {
                "bookmarks": [{"title": "Legacy", "url": "https://legacy.test"}],
                "module_settings": {
                    "bookmarks": {
                        "bookmarks": [{"title": "Module", "url": "https://module.test"}]
                    }
                },
                "reduced_motion": True,
            }
        )

        bookmarks = widget._module_list_setting("bookmarks", "bookmarks")
        self.assertEqual(bookmarks[0]["title"], "Module")
        self.assertNotEqual(bookmarks[0]["title"], "Legacy")

    def test_home_bookmarks_write_only_module_settings(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._add_bookmark("Docs", "https://docs.test")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [{"title": "Docs", "url": "https://docs.test"}]
        self.assertNotIn("bookmarks", latest)
        self.assertEqual(latest["module_settings"]["bookmarks"]["bookmarks"], expected)

    def test_home_schedule_renders_timed_events_and_tasks(self) -> None:
        today = date.today().isoformat()
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule"],
                "module_layout": {"schedule": {"x": 0, "y": 0, "w": 2, "h": 2}},
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {
                                "id": "event-1",
                                "kind": "event",
                                "date": today,
                                "title": "Design review",
                                "start_time": "09:00",
                                "end_time": "10:00",
                                "alert_minutes": 10,
                                "color": "blue",
                            },
                            {
                                "id": "task-1",
                                "kind": "task",
                                "date": today,
                                "title": "Write notes",
                                "color": "slate",
                                "done": False,
                            },
                        ]
                    }
                },
                "reduced_motion": True,
            }
        )

        card = widget.findChild(QWidget, "HomeModuleCard-schedule")
        self.assertIsNotNone(card)
        labels = "\n".join(label.text() for label in card.findChildren(QLabel))

        self.assertIn("09:00", labels)
        self.assertIn("10:00", labels)
        self.assertIn("Design review", labels)
        self.assertIn("Write notes", labels)
        self.assertIsNotNone(
            widget.findChild(QPushButton, "HomeScheduleTaskDone-task-1")
        )

    def test_home_schedule_expanded_timeline_shows_all_day_overdue_and_completed(self) -> None:
        selected = date.today() - timedelta(days=1)
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule"],
                "selected_date": selected.isoformat(),
                "module_layout": {"schedule": {"x": 0, "y": 0, "w": 8, "h": 2}},
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {
                                "id": "all-day",
                                "kind": "event",
                                "date": selected.isoformat(),
                                "title": "Conference",
                            },
                            {
                                "id": "overdue",
                                "kind": "task",
                                "date": selected.isoformat(),
                                "title": "Submit notes",
                            },
                            {
                                "id": "completed",
                                "kind": "task",
                                "date": selected.isoformat(),
                                "title": "Prepare slides",
                                "done": True,
                            },
                        ]
                    }
                },
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()

        card = widget.findChild(QWidget, "HomeModuleCard-schedule")
        labels = "\n".join(label.text() for label in card.findChildren(QLabel))
        completed_button = widget.findChild(
            QPushButton,
            "HomeScheduleTaskDone-completed",
        )

        self.assertIn("全天", labels)
        self.assertIn("已逾期", labels)
        self.assertIn("已完成", labels)
        self.assertIsNotNone(completed_button)
        self.assertFalse(completed_button.isEnabled())

    def test_home_schedule_task_completion_can_be_undone(self) -> None:
        today = date.today().isoformat()
        widget = HomeDashboardWidget(
            {
                "modules": ["schedule"],
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {
                                "id": "task-1",
                                "kind": "task",
                                "date": today,
                                "title": "Write notes",
                                "color": "slate",
                                "done": False,
                            }
                        ]
                    }
                },
                "reduced_motion": True,
            }
        )
        widget.resize(900, 600)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)
        done_button = widget.findChild(QPushButton, "HomeScheduleTaskDone-task-1")
        self.assertIsNotNone(done_button)
        QTest.mouseClick(done_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertTrue(latest["module_settings"]["schedule"]["reminders"][0]["done"])
        undo_button = widget.findChild(QPushButton, "HomeScheduleUndoButton")
        self.assertIsNotNone(undo_button)
        QTest.mouseClick(undo_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertFalse(latest["module_settings"]["schedule"]["reminders"][0]["done"])

    def test_home_reminders_write_only_module_settings(self) -> None:
        widget = HomeDashboardWidget(
            {"selected_date": "2026-06-07", "reduced_motion": True}
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._add_reminder("09:00 Standup")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [{"date": "2026-06-07", "text": "09:00 Standup"}]
        self.assertNotIn("reminders", latest)
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)

    def test_home_reminders_can_add_and_delete(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._add_reminder("18:00 复盘")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(
            latest["module_settings"]["schedule"]["reminders"],
            [{"date": date.today().isoformat(), "text": "18:00 复盘"}],
        )

        widget._delete_reminder(0)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], [])

    def test_home_reminders_can_be_marked_done_and_hidden_from_schedule(self) -> None:
        today = date.today().isoformat()
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {
                                "id": "task-1",
                                "kind": "task",
                                "date": today,
                                "title": "standup",
                                "color": "slate",
                                "done": False,
                            },
                        ],
                    },
                },
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        done_button = widget.findChild(QPushButton, "HomeScheduleTaskDone-task-1")
        self.assertIsNotNone(done_button)
        QTest.mouseClick(done_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [
            {
                "id": "task-1",
                "kind": "task",
                "date": today,
                "title": "standup",
                "color": "slate",
                "done": True,
            }
        ]
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)
        schedule_card = widget.findChild(QWidget, "HomeModuleCard-schedule")
        self.assertIsNotNone(schedule_card)
        labels = "\n".join(label.text() for label in schedule_card.findChildren(QLabel))
        self.assertIn("已完成：standup", labels)
        self.assertIsNone(
            widget.findChild(QPushButton, "HomeScheduleTaskDone-task-1")
        )

    def test_home_done_reminders_can_be_restored(self) -> None:
        today = date.today().isoformat()
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {"date": today, "text": "09:00 standup", "done": True},
                        ],
                    },
                },
            }
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._restore_reminder(0)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [{"date": today, "text": "09:00 standup"}]
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)

    def test_home_reminders_can_be_edited(self) -> None:
        today = date.today().isoformat()
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "module_settings": {
                    "schedule": {
                        "reminders": [
                            {"date": today, "text": "09:00 standup", "done": True},
                        ],
                    },
                },
            }
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._update_reminder(0, "10:30 review")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = [{"date": today, "text": "10:30 review", "done": True}]
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)
        self.assertEqual(latest["module_settings"]["schedule"]["reminders"], expected)

    def test_home_reminders_sort_timed_items_before_untimed_items(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        for reminder in ["20:30 review", "untimed note", "08:00 standup"]:
            widget._add_reminder(reminder)
            type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(
            latest["module_settings"]["schedule"]["reminders"],
            [
                {"date": date.today().isoformat(), "text": "08:00 standup"},
                {"date": date.today().isoformat(), "text": "20:30 review"},
                {"date": date.today().isoformat(), "text": "untimed note"},
            ],
        )

    def test_home_calendar_selection_filters_and_adds_dated_reminders(self) -> None:
        today = date.today()
        target_date = (
            today.replace(day=today.day + 1)
            if today.day < 28
            else today.replace(day=today.day - 1)
        )
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "reminders": [
                    {"date": today.isoformat(), "text": "08:00 today"},
                    {"date": target_date.isoformat(), "text": "09:00 tomorrow"},
                ],
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        target_button = widget.findChild(QPushButton, f"HomeCalendarDay-{target_date.isoformat()}")
        self.assertIsNotNone(target_button)
        QTest.mouseClick(target_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        labels = "\n".join(
            label.text() for label in widget.findChildren(QLabel) if label.isVisible()
        )
        self.assertIn("09:00", labels)
        self.assertIn("tomorrow", labels)
        self.assertNotIn("08:00 today", labels)

        widget._add_reminder("10:00 call")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["calendar"]["selected_date"], target_date.isoformat())
        self.assertIn(
            {"date": target_date.isoformat(), "text": "10:00 call"},
            latest["module_settings"]["schedule"]["reminders"],
        )

    def test_home_calendar_selected_date_uses_module_settings_only(self) -> None:
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "selected_date": "2026-01-01",
                "module_settings": {
                    "calendar": {"selected_date": "2026-06-07"},
                },
            }
        )
        settings_spy = QSignalSpy(widget.settings_changed)

        self.assertEqual(widget._selected_date().isoformat(), "2026-06-07")

        widget._select_calendar_date("2026-06-08")

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertNotIn("selected_date", latest)
        self.assertEqual(
            latest["module_settings"]["calendar"]["selected_date"],
            "2026-06-08",
        )

    def test_home_calendar_month_navigation_clamps_selected_day(self) -> None:
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "selected_date": "2026-03-31",
            }
        )
        widget.resize(820, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        next_button = widget.findChild(QPushButton, "HomeCalendarNextMonthButton")
        self.assertIsNotNone(next_button)
        QTest.mouseClick(next_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["calendar"]["selected_date"], "2026-04-30")
        self.assertIsNotNone(widget.findChild(QPushButton, "HomeCalendarDay-2026-04-30"))

    def test_home_calendar_today_button_returns_to_current_date(self) -> None:
        selected = "2026-03-31"
        if selected == date.today().isoformat():
            selected = "2026-04-30"
        widget = HomeDashboardWidget(
            {
                "reduced_motion": True,
                "selected_date": selected,
            }
        )
        widget.resize(820, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.settings_changed)

        today_button = widget.findChild(QPushButton, "HomeCalendarTodayButton")
        self.assertIsNotNone(today_button)
        QTest.mouseClick(today_button, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["calendar"]["selected_date"], date.today().isoformat())

    def test_home_reminder_inputs_are_not_exposed_on_main_cards(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})

        self.assertIsNone(widget.findChild(QLineEdit, "HomeEditorReminderInput"))

    def test_home_weather_settings_update_summary(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)

        widget._save_weather("London", "多云 18°C")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["weather"]["weather"], {"city": "London", "summary": "多云 18°C"})
        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("London", labels)
        self.assertIn("多云 18°C", labels)

    def test_home_weather_reads_and_writes_module_settings(self) -> None:
        widget = HomeDashboardWidget(
            {
                "weather": {"city": "Legacy", "summary": "Old"},
                "module_settings": {
                    "weather": {"weather": {"city": "Module", "summary": "Sunny"}}
                },
                "reduced_motion": True,
            }
        )
        label_text = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("Module", label_text)
        self.assertIn("Sunny", label_text)
        self.assertNotIn("Legacy", label_text)

        settings_spy = QSignalSpy(widget.settings_changed)

        widget._save_weather("London", "Cloudy")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        expected = {"city": "London", "summary": "Cloudy"}
        self.assertEqual(latest["module_settings"]["weather"]["weather"], expected)
        self.assertEqual(latest["module_settings"]["weather"]["weather"], expected)


    def test_home_weather_error_is_visible_in_weather_module(self) -> None:
        widget = HomeDashboardWidget(
            {
                "weather": {
                    "city": "Paris",
                    "summary": "Sunny · 20°C",
                    "error": "天气刷新失败，请稍后再试",
                },
                "reduced_motion": True,
            }
        )

        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertIn("Paris", labels)
        self.assertIn("Sunny · 20°C", labels)
        self.assertIn("天气刷新失败，请稍后再试", labels)

    def test_home_weather_card_shows_open_meteo_attribution(self) -> None:
        widget = HomeDashboardWidget(
            {
                "weather": {
                    "city": "Bristol",
                    "summary": "Cloudy",
                    "provider": "open-meteo",
                },
                "reduced_motion": True,
            }
        )

        card = widget.findChild(QWidget, "HomeModuleCard-weather")
        self.assertIsNotNone(card)
        labels = "\n".join(label.text() for label in card.findChildren(QLabel))

        self.assertIn("Open-Meteo", labels)

    def test_home_weather_refresh_button_emits_city(self) -> None:
        widget = HomeDashboardWidget({"weather": {"city": "London"}, "reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        refresh_spy = QSignalSpy(widget.weather_refresh_requested)

        refresh_button = widget.findChild(QPushButton, "HomeWeatherRefreshInlineButton")
        self.assertIsNotNone(refresh_button)

        QTest.mouseClick(refresh_button, Qt.MouseButton.LeftButton)

        self.assertEqual(refresh_spy.count(), 1)
        self.assertEqual(refresh_spy.at(0)[0], "London")

    def test_home_weather_save_city_without_summary_requests_refresh(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        settings_spy = QSignalSpy(widget.settings_changed)
        refresh_spy = QSignalSpy(widget.weather_refresh_requested)

        widget._save_weather("London", "")
        type(self).app.processEvents()

        latest = settings_spy.at(settings_spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["weather"]["weather"], {"city": "London", "summary": ""})
        self.assertEqual(refresh_spy.count(), 1)
        self.assertEqual(refresh_spy.at(0)[0], "London")

    def test_home_weather_card_can_refresh_configured_city(self) -> None:
        widget = HomeDashboardWidget(
            {
                "weather": {"city": "London", "summary": "多云 18°C"},
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        refresh_spy = QSignalSpy(widget.weather_refresh_requested)

        refresh_button = widget.findChild(QPushButton, "HomeWeatherRefreshInlineButton")
        self.assertIsNotNone(refresh_button)
        QTest.mouseClick(refresh_button, Qt.MouseButton.LeftButton)

        self.assertEqual(refresh_spy.count(), 1)
        self.assertEqual(refresh_spy.at(0)[0], "London")

    def test_home_weather_empty_card_requests_settings_for_city_setup(self) -> None:
        widget = HomeDashboardWidget({"reduced_motion": True})
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        settings_spy = QSignalSpy(widget.home_settings_requested)

        configure_button = widget.findChild(QPushButton, "HomeWeatherConfigureButton")
        self.assertIsNotNone(configure_button)
        self.assertIsNone(widget.findChild(QWidget, "HomeModuleEditor"))
        QTest.mouseClick(configure_button, Qt.MouseButton.LeftButton)

        self.assertEqual(settings_spy.count(), 1)
        self.assertEqual(settings_spy.at(0)[0], "weather")

    def test_home_recent_empty_state_matches_selected_program_usage_window(self) -> None:
        definitions = {entry.id: entry for entry in default_dashboard_modules()}
        recent = definitions["recent"]

        for days, expected in ((7, "近 7 天"), (30, "近 30 天")):
            with self.subTest(days=days):
                settings = {
                    "modules": ["recent"],
                    "module_layout": {"recent": {"x": 0, "y": 0, "w": 4, "h": 2}},
                    "module_settings": {
                        "recent": {"program_usage_items": [], "program_usage_window_days": days}
                    },
                    "reduced_motion": True,
                }
                widget = recent.create_widget(settings)
                labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
                self.assertIn(expected, labels)
                self.assertNotIn("近 7 天" if days == 30 else "近 30 天", labels)

    def test_new_dashboard_modules_have_complete_layout_definitions(self) -> None:
        definitions = {entry.id: entry for entry in default_dashboard_modules()}
        for module_id in ("world_time", "ai_usage", "schedule"):
            with self.subTest(module_id=module_id):
                entry = definitions[module_id]
                self.assertGreaterEqual(entry.layout_min_w, 1)
                self.assertLessEqual(entry.layout_max_w, 8)
                self.assertGreaterEqual(entry.layout_min_h, 1)
                self.assertLessEqual(entry.layout_max_h, 3)
                self.assertLessEqual(entry.layout_min_w, entry.layout_default_w)
                self.assertLessEqual(entry.layout_default_w, entry.layout_max_w)
                self.assertLessEqual(entry.layout_min_h, entry.layout_default_h)
                self.assertLessEqual(entry.layout_default_h, entry.layout_max_h)
        self.assertEqual(
            (definitions["schedule"].layout_default_w, definitions["schedule"].layout_default_h),
            (4, 3),
        )
        self.assertEqual(definitions["world_time"].priority, 50)
        self.assertEqual(definitions["ai_usage"].priority, 50)


if __name__ == "__main__":
    unittest.main()
