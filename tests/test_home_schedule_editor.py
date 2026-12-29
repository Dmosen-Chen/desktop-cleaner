from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDate, QTime
from PySide6.QtWidgets import QApplication

from desktop_tidy.ui.home_schedule_editor import HomeScheduleEditor


@pytest.fixture(scope="module")
def app() -> QApplication:
    return QApplication.instance() or QApplication([])


def test_editor_migrates_legacy_reminders_to_stable_rows(app: QApplication) -> None:
    editor = HomeScheduleEditor()
    editor.set_entries(
        [
            {"date": "2026-07-12", "text": "09:00 Standup"},
            {"date": "2026-07-12", "text": "Buy milk"},
        ]
    )

    entries = editor.entries()

    assert [entry["kind"] for entry in entries] == ["event", "task"]
    assert entries[0]["title"] == "Standup"
    assert str(entries[0]["id"]).startswith("legacy-")


def test_editor_preserves_id_and_validates_event_range(app: QApplication) -> None:
    editor = HomeScheduleEditor()
    editor.set_entries(
        [
            {
                "id": "event-1",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Review",
                "start_time": "10:00",
                "end_time": "11:00",
                "alert_minutes": 10,
                "color": "blue",
            }
        ]
    )
    row = editor.rows()[0]
    assert editor.entries()[0]["id"] == "event-1"

    row.start_edit.setTime(QTime(11, 0))
    row.end_edit.setTime(QTime(10, 0))

    with pytest.raises(ValueError, match="结束时间"):
        editor.entries()


def test_editor_creates_task_without_event_only_fields(app: QApplication) -> None:
    editor = HomeScheduleEditor()
    row = editor.add_entry(kind="task")
    assert row is not None
    row.date_edit.setDate(QDate(2026, 7, 13))
    row.title_edit.setText("Prepare notes")

    entry = editor.entries()[0]

    assert entry == {
        "id": row.entry_id,
        "kind": "task",
        "date": "2026-07-13",
        "title": "Prepare notes",
        "color": "slate",
        "done": False,
    }
