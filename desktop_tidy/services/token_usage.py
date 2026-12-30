"""Local token accounting for OpenAI Codex rollouts and DeepSeek usage exports."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import zipfile
from collections import defaultdict
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path


def database_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "DesktopCleaner" / "token-usage.sqlite3"


def _connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=30)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cursors (
            path TEXT PRIMARY KEY, offset INTEGER, mtime INTEGER, provider TEXT, previous INTEGER, fork INTEGER
        );
        CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, day TEXT, tokens INTEGER);
        CREATE TABLE IF NOT EXISTS imported (
            day TEXT, model TEXT, account TEXT, api_key TEXT, kind TEXT, amount INTEGER,
            PRIMARY KEY(day,model,account,api_key,kind)
        );
        CREATE TABLE IF NOT EXISTS limits (
            timestamp TEXT PRIMARY KEY, plan_type TEXT,
            primary_percent REAL, primary_resets_at INTEGER, primary_window INTEGER,
            secondary_percent REAL, secondary_resets_at INTEGER, secondary_window INTEGER,
            credits TEXT
        );
    """)
    return db


def _number_or_none(value: object) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _limit_snapshot(record: dict) -> tuple | None:
    """Extract the account allowance snapshot that Codex writes into token_count events."""
    limits = (record.get("payload") or {}).get("rate_limits")
    timestamp = record.get("timestamp")
    if not isinstance(limits, dict) or not isinstance(timestamp, str):
        return None
    primary = limits.get("primary") or {}
    secondary = limits.get("secondary") or {}
    credits = limits.get("credits") or {}
    balance = credits.get("balance")
    return (
        timestamp,
        limits.get("plan_type") or "",
        _number_or_none(primary.get("used_percent")),
        _number_or_none(primary.get("resets_at")),
        _number_or_none(primary.get("window_minutes")),
        _number_or_none(secondary.get("used_percent")),
        _number_or_none(secondary.get("resets_at")),
        _number_or_none(secondary.get("window_minutes")),
        "" if balance is None else str(balance),
    )


def _scan_file(db: sqlite3.Connection, path: Path) -> None:
    stat = path.stat()
    name = str(path)
    cursor = db.execute("SELECT offset,mtime,provider,previous,fork FROM cursors WHERE path=?", (name,)).fetchone()
    offset, mtime, provider, previous, fork = cursor or (0, 0, "", 0, False)
    if offset == stat.st_size and mtime == stat.st_mtime_ns:
        return
    if stat.st_size <= offset:
        offset, provider, previous, fork = 0, "", 0, False
    latest_limit: tuple | None = None
    with path.open("rb") as stream:
        stream.seek(offset)
        while raw := stream.readline():
            if not raw.endswith(b"\n"):
                break
            offset = stream.tell()
            # Ordinary tool output and conversation entries do not need decoding.
            if not re.search(rb'"type"\s*:\s*"(session_meta|token_count)"|"rate_limits"', raw[:320]):
                continue
            try:
                record = json.loads(raw)
                payload = record["payload"]
                if record["type"] == "session_meta":
                    provider = payload.get("model_provider") or ""
                    fork = bool(payload.get("forked_from_id"))
                    continue
                if record["type"] == "event_msg" and "rate_limits" in payload:
                    snapshot = _limit_snapshot(record)
                    if snapshot is not None and (latest_limit is None or snapshot[0] >= latest_limit[0]):
                        latest_limit = snapshot
                if provider != "openai" or record["type"] != "event_msg" or payload.get("type") != "token_count":
                    continue
                info = payload.get("info") or {}
                total = info["total_token_usage"]["total_tokens"]
                if type(total) is not int or total < 0:
                    continue
                timestamp = record["timestamp"]
                instant = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
                if instant.tzinfo is None:
                    continue
                day = instant.astimezone(timezone.utc).date().isoformat()
                delta = total - previous
                if delta < 0 or (fork and not previous):
                    delta = (info.get("last_token_usage") or {}).get("total_tokens", 0)
                previous = total
                if type(delta) is int and 0 < delta <= total:
                    # Archived or forked files can replay an identical usage event.
                    event_id = f"{instant.isoformat()}|{total}|{info['total_token_usage'].get('input_tokens')}"
                    db.execute("INSERT OR IGNORE INTO events VALUES(?,?,?)", (event_id, day, delta))
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
    if latest_limit is not None:
        db.execute("INSERT OR REPLACE INTO limits VALUES(?,?,?,?,?,?,?,?,?)", latest_limit)
    db.execute("INSERT OR REPLACE INTO cursors VALUES(?,?,?,?,?,?)",
               (name, offset, stat.st_mtime_ns, provider, previous, fork))


def _latest_limits(db: sqlite3.Connection) -> dict | None:
    row = db.execute("""
        SELECT timestamp,plan_type,
               primary_percent,primary_resets_at,primary_window,
               secondary_percent,secondary_resets_at,secondary_window,credits
        FROM limits ORDER BY timestamp DESC LIMIT 1
    """).fetchone()
    if row is None or row[5] is None or row[6] is None:
        return None
    return {
        "timestamp": row[0],
        "plan_type": row[1],
        "five_hour": {
            "used_percent": row[2],
            "resets_at": row[3],
            "window_minutes": row[4],
        },
        "weekly": {
            "used_percent": row[5],
            "resets_at": row[6],
            "window_minutes": row[7],
        },
        "credits": row[8],
    }


def read_usage(path: Path, codex_home: Path) -> dict:
    with closing(_connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for folder in ("sessions", "archived_sessions"):
            for file in (codex_home / folder).rglob("rollout-*.jsonl"):
                try:
                    _scan_file(db, file)
                except FileNotFoundError:  # A session may be archived during refresh.
                    continue
        codex = dict(db.execute("SELECT day,SUM(tokens) FROM events GROUP BY day"))
        # Exports may contain both all-key and per-key totals for the same day.
        deepseek = dict(db.execute("""
            SELECT day,SUM(amount) FROM (
                SELECT day,model,account,kind,
                       COALESCE(MAX(CASE WHEN api_key='' THEN amount END), SUM(amount)) AS amount
                FROM imported GROUP BY day,model,account,kind
            ) GROUP BY day
        """))
        limits = _latest_limits(db)
    return {"codex": codex, "deepseek": deepseek, "limits": limits}


_ALIASES = {"日期": "utc_date", "date": "utc_date", "模型": "model", "类型": "type",
            "指标": "type", "数量": "amount", "用量": "amount", "key_name": "api_key_name"}
_KINDS = {"input_cache_hit_tokens", "input_cache_miss_tokens", "output_tokens"}
_LIMIT = 32 * 1024 * 1024


def _number(text: str) -> int:
    value = text.strip().replace(",", "")
    if not re.fullmatch(r"\d{1,15}(?:\.0+)?", value):
        raise ValueError("Token 数量须为非负整数")
    return int(value.split(".")[0])


def _private_id(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest() if value else ""


def _parse_export(data: bytes) -> dict[tuple[str, ...], int]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("gb18030")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    headers = [re.sub(r"[\s-]+", "_", h.strip().lower()) for h in (reader.fieldnames or [])]
    reader.fieldnames = [_ALIASES.get(h, h) for h in headers]
    if not {"utc_date", "model", "type", "amount"}.issubset(reader.fieldnames):
        return {}
    rows: dict[tuple[str, ...], int] = defaultdict(int)
    for row in reader:
        kind = (row.get("type") or "").strip().lower()
        if kind not in _KINDS:
            continue
        try:
            day = date.fromisoformat(row["utc_date"].strip()[:10]).isoformat()
            amount = _number(row["amount"])
            model = row["model"].strip()
            if not model:
                raise ValueError("缺少模型")
        except (ValueError, AttributeError) as exc:
            raise ValueError(f"用量明细第 {reader.line_num} 行格式有误") from exc
        account = _private_id((row.get("user_id") or "").strip())
        key = _private_id((row.get("api_key") or row.get("api_key_name") or "").strip())
        rows[day, model, account, key, kind] += amount
    return rows


def import_deepseek(file: Path, path: Path) -> int:
    rows: dict[tuple[str, ...], int] = {}
    if file.suffix.lower() == ".zip":
        with zipfile.ZipFile(file) as archive:
            entries = [e for e in archive.infolist() if e.filename.lower().endswith(".csv")
                       and not e.filename.startswith("__MACOSX/")]
            if sum(e.file_size for e in entries) > _LIMIT:
                raise ValueError("请分批导入，每批 CSV 最多 32 MB")
            for entry in entries:
                rows.update(_parse_export(archive.read(entry)))
    else:
        if file.stat().st_size > _LIMIT:
            raise ValueError("请分批导入，每批 CSV 最多 32 MB")
        rows = _parse_export(file.read_bytes())
    if not rows:
        raise ValueError("未找到 Token 明细。请选择含 utc_date、model、type、amount 的用量 CSV 或原始 ZIP。")
    with closing(_connect(path)) as db, db:
        db.executemany("INSERT OR REPLACE INTO imported VALUES(?,?,?,?,?,?)",
                       [(*key, count) for key, count in rows.items()])
    return len(rows)
