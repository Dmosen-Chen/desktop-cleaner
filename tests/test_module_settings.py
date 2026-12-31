from __future__ import annotations

import unittest

from desktop_tidy.widgets.module_settings import (
    get_module_payload,
    get_module_setting,
    has_module_setting,
    normalize_home_settings,
    set_module_setting,
)


class ModuleSettingsTests(unittest.TestCase):
    def test_get_prefers_module_settings_and_falls_back_to_legacy_top_level(self) -> None:
        legacy = {"reminders": [{"text": "legacy"}], "weather": {"city": "Old"}}
        self.assertEqual(
            get_module_setting(legacy, "schedule", "reminders"),
            [{"text": "legacy"}],
        )
        self.assertEqual(get_module_setting(legacy, "calendar", "reminders"), None)

        nested = {
            "reminders": [{"text": "legacy"}],
            "module_settings": {"schedule": {"reminders": [{"text": "nested"}]}},
        }
        self.assertEqual(
            get_module_setting(nested, "schedule", "reminders"),
            [{"text": "nested"}],
        )
        self.assertEqual(
            get_module_payload(nested, "schedule"),
            {"reminders": [{"text": "nested"}]},
        )

    def test_set_writes_only_module_settings_and_removes_duplicate(self) -> None:
        settings: dict[str, object] = {"reminders": [{"text": "old"}]}
        set_module_setting(settings, "schedule", "reminders", [{"text": "new"}])
        self.assertNotIn("reminders", settings)
        self.assertEqual(
            settings["module_settings"]["schedule"]["reminders"],
            [{"text": "new"}],
        )
        self.assertTrue(has_module_setting(settings, "schedule", "reminders"))
        self.assertFalse(has_module_setting(settings, "calendar", "reminders"))

    def test_normalize_moves_all_legacy_keys_once_and_drops_retired_key(self) -> None:
        settings: dict[str, object] = {
            "reminders": [{"text": "standup"}],
            "bookmarks": [{"title": "Docs"}],
            "selected_date": "2026-06-07",
            "weather": {"city": "London"},
            "program_usage_items": [{"name": "Editor"}],
            "program_usage_window_days": 30,
            "program_usage_status": "active",
            "program_usage_pinned_paths": [r"C:\Editor.exe"],
            "program_usage_excluded_paths": [],
            "recent_items": [{"name": "obsolete"}],
            "layout_locked": True,
        }
        self.assertTrue(normalize_home_settings(settings))
        self.assertFalse(normalize_home_settings(settings))
        for key in (
            "reminders",
            "bookmarks",
            "selected_date",
            "weather",
            "program_usage_items",
            "program_usage_window_days",
            "program_usage_status",
            "program_usage_pinned_paths",
            "program_usage_excluded_paths",
            "recent_items",
        ):
            self.assertNotIn(key, settings)

        modules = settings["module_settings"]
        self.assertEqual(modules["schedule"]["reminders"], [{"text": "standup"}])
        self.assertEqual(modules["bookmarks"]["bookmarks"], [{"title": "Docs"}])
        self.assertEqual(modules["calendar"]["selected_date"], "2026-06-07")
        self.assertEqual(modules["weather"]["weather"], {"city": "London"})
        self.assertEqual(modules["recent"]["program_usage_items"], [{"name": "Editor"}])
        self.assertEqual(modules["recent"]["program_usage_window_days"], 30)
        self.assertEqual(modules["recent"]["program_usage_status"], "active")
        self.assertEqual(modules["recent"]["program_usage_pinned_paths"], [r"C:\Editor.exe"])
        self.assertEqual(modules["recent"]["program_usage_excluded_paths"], [])
        self.assertTrue(settings["layout_locked"])

    def test_normalize_does_not_overwrite_existing_module_value(self) -> None:
        settings: dict[str, object] = {
            "selected_date": "2026-01-01",
            "module_settings": {"calendar": {"selected_date": "2026-06-07"}},
        }
        self.assertTrue(normalize_home_settings(settings))
        self.assertNotIn("selected_date", settings)
        self.assertEqual(settings["module_settings"]["calendar"]["selected_date"], "2026-06-07")


if __name__ == "__main__":
    unittest.main()
