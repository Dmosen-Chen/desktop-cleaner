"""Pure schedule normalization and presentation helpers for Home."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Iterable

_LEADING_TIME_RE = re.compile(
    r"^\s*(?:(?:\d{4}[-/])?\d{1,2}[-/]\d{1,2}\s+)?"
    r"(?P<hour>[0-2]?\d):(?P<minute>[0-5]\d)\s+(?P<title>.+?)\s*$"
)
_ALERT_MINUTES = {0, 5, 10, 30}
DEFAULT_EVENT_COLOR = "blue"
DEFAULT_TASK_COLOR = "slate"


@dataclass(frozen=True)
class ScheduleAlert:
    key: str
    title: str
    scheduled_at: datetime


def _iso_date(value: object, fallback: date | None = None) -> str:
    fallback = fallback or date.today()
    try:
        return date.fromisoformat(str(value)).isoformat()
    except (TypeError, ValueError):
        return fallback.isoformat()


def _time_value(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = datetime.strptime(raw, "%H:%M")
    except ValueError:
        return ""
    return parsed.strftime("%H:%M")


def _legacy_id(date_value: str, text: str, occurrence: int) -> str:
    digest = hashlib.sha1(
        f"{date_value}|{text}|{occurrence}".encode("utf-8"),
        usedforsecurity=False,
    ).hexdigest()[:16]
    return f"legacy-{digest}"


def normalize_schedule_entries(
    entries: Iterable[Any],
    *,
    fallback_date: date | None = None,
) -> list[dict[str, object]]:
    """Return valid, stable schedule payloads while accepting legacy reminders."""

    normalized: list[dict[str, object]] = []
    occurrences: dict[tuple[str, str], int] = {}
    for raw in entries:
        if isinstance(raw, dict):
            source = dict(raw)
            raw_text = str(source.get("title") or source.get("text") or "").strip()
        else:
            source = {}
            raw_text = str(raw or "").strip()
        if not raw_text:
            continue

        date_value = _iso_date(source.get("date"), fallback_date)
        explicit_kind = str(source.get("kind") or "").strip().casefold()
        start_time = _time_value(source.get("start_time"))
        title = raw_text
        if not explicit_kind:
            match = _LEADING_TIME_RE.match(raw_text)
            if match and int(match.group("hour")) <= 23:
                explicit_kind = "event"
                start_time = f"{int(match.group('hour')):02d}:{match.group('minute')}"
                title = match.group("title").strip()
            else:
                explicit_kind = "task"
        kind = "event" if explicit_kind == "event" else "task"

        key = (date_value, raw_text)
        occurrence = occurrences.get(key, 0)
        occurrences[key] = occurrence + 1
        entry_id = str(source.get("id") or "").strip() or _legacy_id(
            date_value,
            raw_text,
            occurrence,
        )
        payload: dict[str, object] = {
            "id": entry_id,
            "kind": kind,
            "date": date_value,
            "title": title,
            "color": str(source.get("color") or (
                DEFAULT_EVENT_COLOR if kind == "event" else DEFAULT_TASK_COLOR
            )).strip(),
            "done": bool(source.get("done", False)),
        }
        if kind == "event":
            if start_time:
                payload["start_time"] = start_time
            end_time = _time_value(source.get("end_time"))
            if end_time and (not start_time or end_time > start_time):
                payload["end_time"] = end_time
            if "alert_minutes" in source:
                raw_alert = source.get("alert_minutes")
                try:
                    alert = int(raw_alert) if raw_alert is not None else None
                except (TypeError, ValueError):
                    alert = 0
            else:
                alert = 0
            payload["alert_minutes"] = alert if alert in _ALERT_MINUTES else None
        normalized.append(payload)

    return sorted(normalized, key=_schedule_sort_key)


def _schedule_sort_key(item: dict[str, object]) -> tuple[str, int, str, str]:
    kind_rank = 0 if item.get("kind") == "event" else 1
    return (
        str(item.get("date") or ""),
        kind_rank,
        str(item.get("start_time") or "99:99"),
        str(item.get("title") or "").casefold(),
    )


def split_schedule_for_date(
    entries: Iterable[Any],
    iso_date: str,
    *,
    now: datetime | None = None,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    current = now or datetime.now()
    normalized = normalize_schedule_entries(entries, fallback_date=current.date())
    events: list[dict[str, object]] = []
    tasks: list[dict[str, object]] = []
    next_assigned = False
    for entry in normalized:
        if entry["date"] != iso_date:
            continue
        item = dict(entry)
        if item["kind"] == "task":
            if bool(item.get("done")):
                item["status"] = "completed"
            elif str(item.get("date") or "") < current.date().isoformat():
                item["status"] = "overdue"
            else:
                item["status"] = "pending"
            tasks.append(item)
            continue
        if bool(item.get("done")):
            item["status"] = "completed"
            events.append(item)
            continue
        start = _event_datetime(item)
        if start is None:
            item["status"] = "all_day"
            events.append(item)
            continue
        end = _event_end_datetime(item, start)
        if start <= current < end:
            item["status"] = "current"
        elif start > current and not next_assigned:
            item["status"] = "next"
            item["minutes_until"] = max(0, int((start - current).total_seconds() // 60))
            next_assigned = True
        elif start > current:
            item["status"] = "future"
        else:
            item["status"] = "past"
        events.append(item)
    tasks.sort(key=lambda item: (bool(item.get("done")), str(item["title"]).casefold()))
    return events, tasks


def schedule_alert(
    entry: dict[str, object],
    now: datetime,
    *,
    grace_minutes: int = 5,
) -> ScheduleAlert | None:
    if entry.get("kind") != "event" or bool(entry.get("done")):
        return None
    alert_value = entry.get("alert_minutes")
    if alert_value is None:
        return None
    try:
        alert_minutes = int(alert_value)
    except (TypeError, ValueError):
        return None
    if alert_minutes not in _ALERT_MINUTES:
        return None
    start = _event_datetime(entry)
    if start is None:
        return None
    scheduled_at = start - timedelta(minutes=alert_minutes)
    if now < scheduled_at or now > scheduled_at + timedelta(minutes=max(0, grace_minutes)):
        return None
    entry_id = str(entry.get("id") or "").strip()
    title = str(entry.get("title") or "").strip()
    if not entry_id or not title:
        return None
    return ScheduleAlert(
        key=f"{entry_id}|{scheduled_at:%Y-%m-%dT%H:%M}",
        title=title,
        scheduled_at=scheduled_at,
    )


def _event_datetime(entry: dict[str, object]) -> datetime | None:
    date_value = str(entry.get("date") or "")
    start_time = _time_value(entry.get("start_time"))
    if not start_time:
        return None
    try:
        return datetime.strptime(f"{date_value} {start_time}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _event_end_datetime(entry: dict[str, object], start: datetime) -> datetime:
    end_time = _time_value(entry.get("end_time"))
    if not end_time:
        return start + timedelta(hours=1)
    try:
        parsed = datetime.strptime(f"{entry['date']} {end_time}", "%Y-%m-%d %H:%M")
    except (KeyError, ValueError):
        return start + timedelta(hours=1)
    return parsed if parsed > start else start + timedelta(hours=1)
