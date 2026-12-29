"""Presentation labels for normalized Home schedule entries."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScheduleEntryPresentation:
    primary_time: str
    secondary_time: str
    status_text: str


def present_schedule_entry(entry: dict[str, object]) -> ScheduleEntryPresentation:
    status = str(entry.get("status") or "")
    start = str(entry.get("start_time") or "").strip()
    end = str(entry.get("end_time") or "").strip()
    if entry.get("kind") == "event":
        primary_time = start or "全天"
        secondary_time = end if start else ""
    else:
        primary_time = ""
        secondary_time = ""

    if status == "next":
        minutes = entry.get("minutes_until")
        status_text = (
            f"{minutes} 分钟后"
            if isinstance(minutes, int)
            else "接下来"
        )
    else:
        status_text = {
            "all_day": "全天",
            "current": "进行中",
            "future": "稍后",
            "past": "已结束",
            "completed": "已完成",
            "overdue": "已逾期",
            "pending": "",
        }.get(status, "")
    return ScheduleEntryPresentation(
        primary_time=primary_time,
        secondary_time=secondary_time,
        status_text=status_text,
    )
