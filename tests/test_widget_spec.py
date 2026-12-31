from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QLineEdit, QSpinBox

from desktop_tidy.domain.defaults import build_default_configuration
from desktop_tidy.domain.workspace import WorkspaceModel
from desktop_tidy.ui.settings_window import SettingsWindow
from desktop_tidy.widgets.dashboard_modules import default_dashboard_modules
from desktop_tidy.widgets.home_layout import layout_specs_from_widgets
from desktop_tidy.widgets.widget_spec import (
    SETTING_EDITOR_RUNTIME,
    SettingField,
    WidgetSpec,
    spec_schema_fields,
)


class WidgetSpecTests(unittest.TestCase):
    def test_default_modules_are_widget_specs_with_unique_ids(self) -> None:
        specs = default_dashboard_modules()

        self.assertTrue(all(isinstance(entry, WidgetSpec) for entry in specs))
        ids = [entry.id for entry in specs]
        self.assertEqual(len(ids), len(set(ids)))
        for entry in specs:
            with self.subTest(module=entry.id):
                self.assertGreaterEqual(entry.version, 1)
                self.assertTrue(entry.category)
                self.assertLessEqual(entry.layout_min_w, entry.layout_default_w)
                self.assertLessEqual(entry.layout_default_w, entry.layout_max_w)
                self.assertLessEqual(entry.layout_min_h, entry.layout_default_h)
                self.assertLessEqual(entry.layout_default_h, entry.layout_max_h)

    def test_layout_specs_are_derived_from_widget_specs(self) -> None:
        specs = default_dashboard_modules()
        layout_specs = layout_specs_from_widgets(specs)

        self.assertEqual(set(layout_specs), {entry.id for entry in specs})
        for entry in specs:
            derived = layout_specs[entry.id]
            self.assertEqual(
                (derived.default_w, derived.default_h, derived.min_w, derived.max_w, derived.min_h, derived.max_h),
                (
                    entry.layout_default_w,
                    entry.layout_default_h,
                    entry.layout_min_w,
                    entry.layout_max_w,
                    entry.layout_min_h,
                    entry.layout_max_h,
                ),
            )

    def test_schema_fields_declare_known_editors_and_sections(self) -> None:
        specs = default_dashboard_modules()
        known_editors = {
            "",
            SETTING_EDITOR_RUNTIME,
            "program_usage_window",
            "schedule_editor",
            "bookmarks_editor",
            "weather_form",
        }
        known_sections = {"schedule", "content"}

        for entry in specs:
            for field in entry.settings_schema:
                with self.subTest(module=entry.id, field=field.key):
                    self.assertIn(field.editor, known_editors)
                    self.assertIn(field.section, known_sections)

        schedule = {module_id for module_id, field in spec_schema_fields(specs, section="schedule")}
        self.assertEqual(schedule, {"schedule"})
        content = {module_id for module_id, field in spec_schema_fields(specs, section="content")}
        self.assertIn("recent", content)
        self.assertIn("bookmarks", content)
        self.assertIn("weather", content)

    def test_setting_field_coerce_normalizes_each_kind(self) -> None:
        self.assertIs(SettingField("a", "A", kind="bool", default=False).coerce(1), True)
        self.assertEqual(SettingField("a", "A", kind="int", default=2, minimum=1, maximum=5).coerce("9"), 5)
        self.assertEqual(SettingField("a", "A", kind="int", default=2, minimum=1, maximum=5).coerce("x"), 2)
        choice = SettingField("a", "A", kind="choice", default="x", choices=(("X", "x"), ("Y", "y")))
        self.assertEqual(choice.coerce("y"), "y")
        self.assertEqual(choice.coerce("z"), "x")
        self.assertEqual(SettingField("a", "A", kind="text", default="").coerce(None), "")
        limited = SettingField("a", "A", kind="list", default=[], max_items=2)
        self.assertEqual(limited.coerce([1, 2, 3]), [1, 2])
        self.assertEqual(SettingField("a", "A", kind="dict", default={}).coerce("bad"), {})

    def test_default_module_settings_skip_runtime_fields(self) -> None:
        recent = next(entry for entry in default_dashboard_modules() if entry.id == "recent")
        defaults = recent.default_module_settings()

        self.assertEqual(defaults["program_usage_window_days"], 7)
        self.assertNotIn("program_usage_items", defaults)
        self.assertEqual(recent.setting("program_usage_items").editor, SETTING_EDITOR_RUNTIME)


class SchemaDrivenSettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget, SettingsWindow):
                widget.hide()
                widget.deleteLater()
        type(self).app.processEvents()

    def _custom_spec(self) -> WidgetSpec:
        return WidgetSpec(
            id="custom",
            display_name="自定义模块",
            size="normal",
            empty_state="没有内容",
            layout_default_w=4,
            layout_default_h=2,
            layout_min_w=2,
            layout_max_w=4,
            layout_max_h=3,
            default_visible=False,
            settings_schema=(
                SettingField(key="note", label="备注", kind="text", default="", group_title="自定义"),
                SettingField(key="limit", label="上限", kind="int", default=3, minimum=1, maximum=9),
                SettingField(key="enabled", label="启用", kind="bool", default=False),
                SettingField(
                    key="mode",
                    label="模式",
                    kind="choice",
                    default="a",
                    choices=(("甲", "a"), ("乙", "b")),
                ),
            ),
        )

    def test_new_spec_gets_auto_generated_form_and_persists(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        specs = default_dashboard_modules() + (self._custom_spec(),)
        with patch("desktop_tidy.widgets.home.default_dashboard_modules", return_value=specs):
            window = SettingsWindow(config)
            window.show()
            type(self).app.processEvents()

            note = window.findChild(QLineEdit, "HomeSchemaField-custom-note")
            limit = window.findChild(QSpinBox, "HomeSchemaField-custom-limit")
            enabled = window.findChild(QCheckBox, "HomeSchemaField-custom-enabled")
            mode = window.findChild(QComboBox, "HomeSchemaField-custom-mode")
            self.assertIsNotNone(note)
            self.assertIsNotNone(limit)
            self.assertIsNotNone(enabled)
            self.assertIsNotNone(mode)
            self.assertEqual(limit.value(), 3)
            self.assertFalse(enabled.isChecked())
            self.assertEqual(mode.currentData(), "a")
            self.assertIsNotNone(window.findChild(QCheckBox, "HomeSettingsModuleToggle-custom"))

            note.setText("hello")
            limit.setValue(7)
            enabled.setChecked(True)
            mode.setCurrentIndex(mode.findData("b"))
            type(self).app.processEvents()
            self.assertTrue(window._save())

        saved = home_tab.widget_settings["module_settings"]["custom"]
        self.assertEqual(saved, {"note": "hello", "limit": 7, "enabled": True, "mode": "b"})

    def test_schema_fields_reload_from_saved_settings(self) -> None:
        config = build_default_configuration(r"D:\Preview\Desktop")
        home_tab = WorkspaceModel(config).ensure_home_tab()
        settings = dict(home_tab.widget_settings)
        settings["module_settings"] = {
            **dict(settings.get("module_settings") or {}),
            "custom": {"note": "restored", "limit": 5, "enabled": True, "mode": "b"},
        }
        home_tab.widget_settings = settings
        specs = default_dashboard_modules() + (self._custom_spec(),)
        with patch("desktop_tidy.widgets.home.default_dashboard_modules", return_value=specs):
            window = SettingsWindow(config)
            type(self).app.processEvents()
            self.assertEqual(window.findChild(QLineEdit, "HomeSchemaField-custom-note").text(), "restored")
            self.assertEqual(window.findChild(QSpinBox, "HomeSchemaField-custom-limit").value(), 5)
            self.assertTrue(window.findChild(QCheckBox, "HomeSchemaField-custom-enabled").isChecked())
            self.assertEqual(window.findChild(QComboBox, "HomeSchemaField-custom-mode").currentData(), "b")

    def test_preview_colors_come_from_spec_visual_overrides(self) -> None:
        window = SettingsWindow(build_default_configuration(r"D:\Preview\Desktop"))
        colors = window._home_preview_colors()
        specs = {entry.id: entry for entry in default_dashboard_modules()}

        self.assertEqual(colors["recent"], specs["recent"].visual_overrides["preview_color"])
        self.assertIn("world_time", colors)
        self.assertIn("ai_usage", colors)


if __name__ == "__main__":
    unittest.main()
