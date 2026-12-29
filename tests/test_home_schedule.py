from __future__ import annotations

from datetime import datetime

from desktop_tidy.widgets.home_schedule import (
    normalize_schedule_entries,
    schedule_alert,
    split_schedule_for_date,
)
from desktop_tidy.widgets.schedule_presenter import present_schedule_entry


def test_legacy_timed_text_migrates_to_event_with_stable_id() -> None:
    raw = {"date": "2026-07-12", "text": "09:30 Project meeting"}

    first = normalize_schedule_entries([raw])[0]
    second = normalize_schedule_entries([raw])[0]

    assert first == second
    assert first["kind"] == "event"
    assert first["start_time"] == "09:30"
    assert first["title"] == "Project meeting"
    assert first["alert_minutes"] == 0


def test_legacy_untimed_text_migrates_to_task() -> None:
    entry = normalize_schedule_entries(
        [{"date": "2026-07-12", "text": "Reply to email", "done": True}]
    )[0]

    assert entry["kind"] == "task"
    assert entry["title"] == "Reply to email"
    assert entry["done"] is True
    assert "start_time" not in entry


def test_schedule_split_sorts_events_and_tasks_and_marks_state() -> None:
    entries = normalize_schedule_entries(
        [
            {
                "id": "later",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Later",
                "start_time": "14:00",
                "end_time": "15:00",
            },
            {
                "id": "current",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Current",
                "start_time": "10:00",
                "end_time": "11:00",
            },
            {
                "id": "task",
                "kind": "task",
                "date": "2026-07-12",
                "title": "Task",
            },
        ]
    )

    events, tasks = split_schedule_for_date(
        entries,
        "2026-07-12",
        now=datetime(2026, 7, 12, 10, 30),
    )

    assert [item["id"] for item in events] == ["current", "later"]
    assert events[0]["status"] == "current"
    assert events[1]["status"] == "next"
    assert events[1]["minutes_until"] == 210
    assert [item["id"] for item in tasks] == ["task"]


def test_schedule_split_marks_all_day_completed_and_overdue_states() -> None:
    entries = normalize_schedule_entries(
        [
            {
                "id": "all-day",
                "kind": "event",
                "date": "2026-07-11",
                "title": "Conference",
            },
            {
                "id": "completed-event",
                "kind": "event",
                "date": "2026-07-11",
                "title": "Review",
                "start_time": "09:00",
                "done": True,
            },
            {
                "id": "overdue-task",
                "kind": "task",
                "date": "2026-07-11",
                "title": "Submit notes",
            },
            {
                "id": "completed-task",
                "kind": "task",
                "date": "2026-07-11",
                "title": "Prepare slides",
                "done": True,
            },
        ]
    )

    events, tasks = split_schedule_for_date(
        entries,
        "2026-07-11",
        now=datetime(2026, 7, 12, 10, 30),
    )

    assert {entry["id"]: entry["status"] for entry in events} == {
        "all-day": "all_day",
        "completed-event": "completed",
    }
    assert {entry["id"]: entry["status"] for entry in tasks} == {
        "overdue-task": "overdue",
        "completed-task": "completed",
    }


def test_schedule_presenter_produces_compact_timeline_labels() -> None:
    all_day = present_schedule_entry(
        {"id": "all-day", "kind": "event", "title": "Conference", "status": "all_day"}
    )
    upcoming = present_schedule_entry(
        {
            "id": "next",
            "kind": "event",
            "title": "Review",
            "start_time": "09:00",
            "end_time": "10:00",
            "status": "next",
            "minutes_until": 30,
        }
    )
    overdue = present_schedule_entry(
        {"id": "task", "kind": "task", "title": "Submit", "status": "overdue"}
    )
    completed = present_schedule_entry(
        {"id": "done", "kind": "task", "title": "Prepare", "status": "completed"}
    )

    assert (all_day.primary_time, all_day.status_text) == ("全天", "全天")
    assert (upcoming.primary_time, upcoming.secondary_time) == ("09:00", "10:00")
    assert upcoming.status_text == "30 分钟后"
    assert overdue.status_text == "已逾期"
    assert completed.status_text == "已完成"


def test_schedule_alert_respects_advance_and_grace_window() -> None:
    entry = normalize_schedule_entries(
        [
            {
                "id": "meeting",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Meeting",
                "start_time": "10:00",
                "alert_minutes": 10,
            }
        ]
    )[0]

    due = schedule_alert(entry, datetime(2026, 7, 12, 9, 52), grace_minutes=5)
    expired = schedule_alert(entry, datetime(2026, 7, 12, 9, 56), grace_minutes=5)

    assert due is not None
    assert due.key == "meeting|2026-07-12T09:50"
    assert due.title == "Meeting"
    assert expired is None


def test_schedule_alert_ignores_tasks_done_events_and_disabled_alerts() -> None:
    entries = normalize_schedule_entries(
        [
            {"id": "task", "kind": "task", "date": "2026-07-12", "title": "Task"},
            {
                "id": "done",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Done",
                "start_time": "10:00",
                "done": True,
            },
            {
                "id": "off",
                "kind": "event",
                "date": "2026-07-12",
                "title": "Off",
                "start_time": "10:00",
                "alert_minutes": None,
            },
        ]
    )

    assert all(
        schedule_alert(item, datetime(2026, 7, 12, 10, 0)) is None
        for item in entries
    )
