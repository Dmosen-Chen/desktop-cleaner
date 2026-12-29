"""Local program-launch aggregation and Windows usage monitoring."""

from __future__ import annotations

import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from desktop_tidy.services.program_usage_monitor import (
    ProcessStartEvent,
    ProgramLaunch,
    ProgramLaunchPolicy,
    ProgramWindowInfo,
    WindowsProgramUsageMonitor,
    is_program_usage_noise,
)
from desktop_tidy.services.logging_setup import get_logger, log_event

PROGRAM_USAGE_VERSION = 1
PROGRAM_USAGE_WINDOWS = (7, 30)


def normalize_program_usage_window(value: object) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        return 7
    return days if days in PROGRAM_USAGE_WINDOWS else 7


def program_usage_identity(name: str, path: Path) -> str:
    value = Path(name).stem if Path(name).suffix.casefold() == ".exe" else name
    normalized = re.sub(r"[^\w]+", " ", value.casefold()).strip()
    aliases = {
        "code": "visual studio code",
        "msedge": "microsoft edge",
        "wechat": "weixin",
        "wt": "windows terminal",
    }
    return aliases.get(normalized, normalized or path.stem.casefold())


class ProgramUsageStore:
    """Persist daily executable launch counts and expose ranked snapshots."""

    def __init__(self, path: Path, *, retention_days: int = 30) -> None:
        self.path = Path(path)
        self.retention_days = max(7, int(retention_days))

    def record_launch(
        self,
        executable: Path,
        display_name: str = "",
        launched_at: datetime | None = None,
    ) -> bool:
        resolved = Path(executable).resolve()
        if resolved.suffix.casefold() != ".exe":
            return False
        occurred_at = self._aware_datetime(launched_at)
        local_day = occurred_at.astimezone().date()
        programs = self._load_programs()
        retention_reference = local_day
        for stored in programs.values():
            raw_counts = stored.get("daily_counts")
            if not isinstance(raw_counts, dict):
                continue
            for raw_day in raw_counts:
                stored_day = self._parse_day(str(raw_day))
                if stored_day != date.min:
                    retention_reference = max(retention_reference, stored_day)
        for stored in programs.values():
            stored["daily_counts"] = self._clean_daily_counts(
                stored.get("daily_counts"),
                reference=retention_reference,
            )
        key = self._canonical_path(resolved)
        record = programs.get(
            key,
            {
                "name": display_name.strip() or resolved.stem,
                "path": str(resolved),
                "daily_counts": {},
                "last_launched_at": occurred_at.isoformat(),
            },
        )
        record["name"] = display_name.strip() or str(record.get("name") or resolved.stem)
        record["path"] = str(resolved)
        counts = self._clean_daily_counts(
            record.get("daily_counts"),
            reference=retention_reference,
        )
        first_retained_day = retention_reference - timedelta(
            days=self.retention_days - 1
        )
        if local_day >= first_retained_day:
            day_key = local_day.isoformat()
            counts[day_key] = counts.get(day_key, 0) + 1
        record["daily_counts"] = counts
        existing_last_launch = str(record.get("last_launched_at") or "")
        if (
            not existing_last_launch
            or self._timestamp(existing_last_launch) <= occurred_at.timestamp()
        ):
            record["last_launched_at"] = occurred_at.isoformat()
        programs[key] = record
        self._save_programs(programs)
        log_event("program usage recorded: programs=%s", len(programs))
        return True

    def ranked_snapshot(
        self,
        *,
        days: int = 7,
        limit: int = 8,
        now: datetime | None = None,
        pinned_paths: list[str] | tuple[str, ...] = (),
        excluded_paths: list[str] | tuple[str, ...] = (),
    ) -> list[dict[str, object]]:
        window_days = normalize_program_usage_window(days)
        count = max(0, int(limit))
        if count <= 0:
            return []
        current_day = self._aware_datetime(now).astimezone().date()
        first_day = current_day - timedelta(days=window_days - 1)
        pinned = {self._canonical_path(Path(path)) for path in pinned_paths if str(path).strip()}
        excluded = {
            self._canonical_path(Path(path)) for path in excluded_paths if str(path).strip()
        }
        aggregated: dict[str, dict[str, object]] = {}
        for record in self._load_programs().values():
            path = Path(str(record.get("path") or ""))
            if path.suffix.casefold() != ".exe" or not path.is_file():
                continue
            canonical_path = self._canonical_path(path)
            name = str(record.get("name") or path.stem).strip() or path.stem
            if canonical_path in excluded or is_program_usage_noise(path.name, name):
                continue
            counts = self._clean_daily_counts(record.get("daily_counts"), reference=current_day)
            launches = sum(
                value
                for day_key, value in counts.items()
                if first_day <= self._parse_day(day_key) <= current_day
            )
            if launches <= 0:
                continue
            last_launched_at = str(record.get("last_launched_at") or "")
            identity = program_usage_identity(name, path)
            existing = aggregated.get(identity)
            timestamp = self._timestamp(last_launched_at)
            if existing is None:
                aggregated[identity] = {
                    "name": name,
                    "path": str(path.resolve()),
                    "launch_count": launches,
                    "last_launched_at": last_launched_at,
                    "last_timestamp": timestamp,
                    "paths": {canonical_path},
                    "pinned": canonical_path in pinned,
                }
                continue
            existing["launch_count"] = int(existing["launch_count"]) + launches
            cast_paths = existing["paths"]
            if isinstance(cast_paths, set):
                cast_paths.add(canonical_path)
            existing["pinned"] = bool(existing["pinned"]) or canonical_path in pinned
            if timestamp > float(existing["last_timestamp"]):
                existing["name"] = name
                existing["path"] = str(path.resolve())
                existing["last_launched_at"] = last_launched_at
                existing["last_timestamp"] = timestamp

        ranked: list[tuple[bool, int, float, str, dict[str, object]]] = []
        for identity, record in aggregated.items():
            snapshot: dict[str, object] = {
                "name": str(record["name"]),
                "path": str(record["path"]),
                "kind": "file",
                "source": "windows-usage",
                "launch_count": int(record["launch_count"]),
                "last_launched_at": str(record["last_launched_at"]),
            }
            paths = record.get("paths")
            if isinstance(paths, set) and len(paths) > 1:
                snapshot["merged_executables"] = len(paths)
            is_pinned = bool(record.get("pinned"))
            if is_pinned:
                snapshot["pinned"] = True
            ranked.append(
                (
                    is_pinned,
                    int(record["launch_count"]),
                    float(record["last_timestamp"]),
                    identity,
                    snapshot,
                )
            )
        ranked.sort(key=lambda item: (-int(item[0]), -item[1], -item[2], item[3]))
        snapshot = [item[4] for item in ranked[:count]]
        log_event("program usage ranked: days=%s candidates=%s final=%s", window_days, len(ranked), len(snapshot))
        return snapshot

    def clear(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            return

    def _load_programs(self) -> dict[str, dict[str, object]]:
        if not self.path.is_file():
            return {}
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            get_logger().warning("program usage store is unreadable; starting empty")
            return {}
        if not isinstance(payload, dict) or payload.get("version") != PROGRAM_USAGE_VERSION:
            get_logger().warning("program usage store has an unsupported format; starting empty")
            return {}
        raw_programs = payload.get("programs")
        if not isinstance(raw_programs, list):
            return {}
        programs: dict[str, dict[str, object]] = {}
        for raw in raw_programs:
            if not isinstance(raw, dict):
                continue
            path = str(raw.get("path") or "").strip()
            if not path or Path(path).suffix.casefold() != ".exe":
                continue
            key = self._canonical_path(Path(path))
            programs[key] = {
                "name": str(raw.get("name") or Path(path).stem),
                "path": str(Path(path).resolve()),
                "daily_counts": self._clean_daily_counts(raw.get("daily_counts")),
                "last_launched_at": str(raw.get("last_launched_at") or ""),
            }
        return programs

    def _save_programs(self, programs: dict[str, dict[str, object]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(
                {
                    "version": PROGRAM_USAGE_VERSION,
                    "programs": [programs[key] for key in sorted(programs)],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, self.path)

    def _clean_daily_counts(
        self,
        payload: object,
        *,
        reference: date | None = None,
    ) -> dict[str, int]:
        if not isinstance(payload, dict):
            return {}
        first_day = (
            reference - timedelta(days=self.retention_days - 1)
            if reference is not None
            else None
        )
        counts: dict[str, int] = {}
        for raw_day, raw_count in payload.items():
            day_value = self._parse_day(str(raw_day))
            if day_value == date.min:
                continue
            if (
                reference is not None
                and first_day is not None
                and (day_value < first_day or day_value > reference)
            ):
                continue
            try:
                count = int(raw_count)
            except (TypeError, ValueError):
                continue
            if count > 0:
                counts[day_value.isoformat()] = count
        return counts

    @staticmethod
    def _canonical_path(path: Path) -> str:
        return os.path.normcase(os.path.normpath(str(path.resolve()))).casefold()

    @staticmethod
    def _aware_datetime(value: datetime | None) -> datetime:
        if value is None:
            return datetime.now(timezone.utc)
        if value.tzinfo is None:
            return value.astimezone()
        return value

    @staticmethod
    def _parse_day(value: str) -> date:
        try:
            return date.fromisoformat(value)
        except ValueError:
            return date.min

    @staticmethod
    def _timestamp(value: str) -> float:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except (ValueError, OverflowError):
            return 0.0
