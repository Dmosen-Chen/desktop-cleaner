from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QToolButton, QWidget

from desktop_tidy.widgets.home import HomeDashboardWidget


def _usage_item(name: str, path: str, count: int) -> dict[str, object]:
    return {
        "name": name,
        "path": path,
        "kind": "file",
        "source": "windows-usage",
        "launch_count": count,
        "last_launched_at": "2026-07-17T09:30:00+00:00",
    }


class HomeProgramUsageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_card_is_seven_day_program_ranking_without_manual_refresh(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "program_usage_items": [
                    _usage_item("Editor", r"C:\\Apps\\Editor.exe", 7),
                    _usage_item("Document", r"C:\\Docs\\Report.pdf", 99),
                ],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )
        widget.show()
        type(self).app.processEvents()

        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        buttons = widget.findChildren(QToolButton)

        self.assertIn("常用程序", labels)
        self.assertIn("统计：近 7 天启动次数", labels)
        self.assertIsNone(widget.findChild(QPushButton, "HomeRecentRefreshButton"))
        self.assertEqual(
            [button.objectName() for button in buttons if button.objectName().startswith("HomeProgramUsageOpen-")],
            ["HomeProgramUsageOpen-0"],
        )

    def test_ranked_program_shows_count_and_opens_executable(self) -> None:
        path = r"C:\\Apps\\Editor.exe"
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "program_usage_items": [_usage_item("Editor", path, 5)],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )
        widget.show()
        type(self).app.processEvents()
        button = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        self.assertIsNotNone(button)
        self.assertIn("5 次", button.text())
        self.assertIn("近 7 天启动 5 次", button.toolTip())

        spy = QSignalSpy(widget.item_open_requested)
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)

        self.assertEqual(spy.count(), 1)
        self.assertEqual(spy.at(0)[0], path)

    def test_empty_state_distinguishes_collecting_from_unavailable(self) -> None:
        active = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "program_usage_items": [],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )
        unavailable = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "program_usage_items": [],
                "program_usage_status": "unavailable",
                "reduced_motion": True,
            }
        )

        active_text = "\n".join(label.text() for label in active.findChildren(QLabel))
        unavailable_text = "\n".join(
            label.text() for label in unavailable.findChildren(QLabel)
        )

        self.assertIn("尚未积累启动记录", active_text)
        self.assertIn("暂时无法统计 Windows 程序启动次数", unavailable_text)

    def test_runtime_update_replaces_only_program_usage_card(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent", "schedule"],
                "program_usage_items": [],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )
        widget.resize(1000, 700)
        widget.show()
        type(self).app.processEvents()
        schedule = widget.findChild(QWidget, "HomeModuleCard-schedule")

        widget.update_runtime_settings(
            {
                "program_usage_items": [
                    _usage_item("Editor", r"C:\\Apps\\Editor.exe", 2)
                ],
                "program_usage_status": "active",
            }
        )
        type(self).app.processEvents()

        self.assertIs(widget.findChild(QWidget, "HomeModuleCard-schedule"), schedule)
        self.assertIsNotNone(widget.findChild(QToolButton, "HomeProgramUsageOpen-0"))

    def test_one_unit_card_shows_one_program_and_reports_hidden_count(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {"recent": {"x": 0, "y": 0, "w": 1, "h": 1}},
                "program_usage_items": [
                    _usage_item(f"Program {index}", rf"C:\\Apps\\Program{index}.exe", 9 - index)
                    for index in range(8)
                ],
                "program_usage_status": "active",
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()

        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        buttons = [
            button
            for button in widget.findChildren(QToolButton)
            if button.objectName().startswith("HomeProgramUsageOpen-")
        ]

        self.assertEqual(len(buttons), 1)
        self.assertEqual(grid.property("visible_item_count"), 1)
        self.assertEqual(grid.property("hidden_item_count"), 7)
        more = widget.findChild(QPushButton, "HomeDetailsToggle")
        self.assertIn("另有 7 个", more.accessibleName())
        more.click()
        grid = widget.findChild(QWidget, "HomeProgramUsageIconGrid")
        self.assertEqual(grid.property("visible_item_count"), 8)
        open_spy = QSignalSpy(widget.item_open_requested)
        widget.findChild(QToolButton, "HomeProgramUsageOpen-7").click()
        self.assertEqual(open_spy.count(), 1)

    def test_window_control_updates_home_setting_and_copy(self) -> None:
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "module_layout": {"recent": {"x": 0, "y": 0, "w": 4, "h": 2}},
                "program_usage_items": [_usage_item("Editor", r"C:\\Apps\\Editor.exe", 5)],
                "program_usage_window_days": 7,
                "reduced_motion": True,
            }
        )
        widget.resize(1100, 700)
        widget.show()
        type(self).app.processEvents()
        spy = QSignalSpy(widget.settings_changed)

        thirty_days = widget.findChild(QPushButton, "HomeProgramUsageWindow-30")
        self.assertIsNotNone(thirty_days)
        QTest.mouseClick(thirty_days, Qt.MouseButton.LeftButton)
        type(self).app.processEvents()

        latest = spy.at(spy.count() - 1)[0]
        labels = "\n".join(label.text() for label in widget.findChildren(QLabel))
        self.assertEqual(latest["module_settings"]["recent"]["program_usage_window_days"], 30)
        self.assertIn("统计：近 30 天启动次数", labels)

    def test_program_button_exposes_open_pin_and_exclude_context_actions(self) -> None:
        path = r"C:\\Apps\\Editor.exe"
        widget = HomeDashboardWidget(
            {
                "modules": ["recent"],
                "program_usage_items": [_usage_item("Editor", path, 5)],
                "reduced_motion": True,
            }
        )
        button = widget.findChild(QToolButton, "HomeProgramUsageOpen-0")
        self.assertIsNotNone(button)

        actions = {action.text(): action for action in button.actions()}
        self.assertIn("打开", actions)
        self.assertIn("置顶", actions)
        self.assertIn("从统计中排除", actions)

        spy = QSignalSpy(widget.settings_changed)
        actions["置顶"].trigger()
        latest = spy.at(spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["recent"]["program_usage_pinned_paths"], [path])

        actions["从统计中排除"].trigger()
        latest = spy.at(spy.count() - 1)[0]
        self.assertEqual(latest["module_settings"]["recent"]["program_usage_excluded_paths"], [path])


if __name__ == "__main__":
    unittest.main()
