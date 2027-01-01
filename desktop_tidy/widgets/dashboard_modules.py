"""Definitions and fallback widgets for modules shown inside the Home dashboard."""

from __future__ import annotations

import calendar
from datetime import date
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from desktop_tidy.services.program_usage import normalize_program_usage_window
from desktop_tidy.widgets.module_settings import get_module_setting
from desktop_tidy.widgets.widget_spec import (
    DashboardModuleEmptyPolicy,
    DashboardModuleFactory,
    DashboardModuleRenderMode,
    DashboardModuleSize,
    SETTING_EDITOR_RUNTIME,
    SettingField,
    WidgetSpec,
)

# Compatibility alias: specs replaced the old definition dataclass one-for-one.
DashboardModuleDefinition = WidgetSpec


def default_dashboard_modules() -> tuple[WidgetSpec, ...]:
    return (
        WidgetSpec(
            id="recent",
            display_name="常用程序",
            size="wide",
            empty_state="应用运行后会按近 7 天启动次数显示排名。",
            category="productivity",
            priority=100,
            preferred_span=2,
            render_mode="wide",
            empty_policy="normal",
            layout_default_w=4,
            layout_default_h=2,
            layout_max_w=8,
            layout_max_h=3,
            size_tiers={"S": (2, 1), "M": (4, 2), "L": (8, 2)},
            default_tier="M",
            settings_schema=(
                SettingField(
                    key="program_usage_window_days",
                    label="统计范围",
                    kind="choice",
                    default=7,
                    choices=(("近 7 天", 7), ("近 30 天", 30)),
                    editor="program_usage_window",
                    section="content",
                    group_title="常用程序统计",
                    help_text="按启动次数排列，仅统计有可见窗口的程序。",
                ),
                SettingField(key="program_usage_items", label="常用程序排名", kind="list", default=[], editor=SETTING_EDITOR_RUNTIME),
                SettingField(key="program_usage_status", label="统计状态", kind="text", default="inactive", editor=SETTING_EDITOR_RUNTIME),
                SettingField(key="program_usage_pinned_paths", label="置顶程序", kind="list", default=[], editor=SETTING_EDITOR_RUNTIME),
                SettingField(key="program_usage_excluded_paths", label="排除程序", kind="list", default=[], editor=SETTING_EDITOR_RUNTIME),
            ),
            visual_overrides={"preview_color": "#31506d"},
            factory=_recent_module,
        ),
        WidgetSpec(
            id="schedule",
            display_name="今日日程",
            size="normal",
            empty_state="今天没有提醒。",
            category="productivity",
            priority=80,
            preferred_span=1,
            render_mode="normal",
            empty_policy="compact",
            layout_default_w=4,
            layout_default_h=3,
            layout_max_w=8,
            layout_max_h=3,
            size_tiers={"S": (2, 1), "M": (4, 3), "L": (8, 3)},
            default_tier="M",
            settings_schema=(
                SettingField(
                    key="reminders",
                    label="日程提醒",
                    kind="list",
                    default=[],
                    editor="schedule_editor",
                    section="schedule",
                    group_title="日程提醒",
                    max_items=20,
                ),
            ),
            visual_overrides={"preview_color": "#4c6078"},
            settings_section="schedule",
            factory=_schedule_module,
        ),
        WidgetSpec(
            id="bookmarks",
            display_name="网络收藏",
            size="normal",
            empty_state="还没有收藏网页。",
            category="productivity",
            priority=70,
            preferred_span=1,
            render_mode="normal",
            empty_policy="compact",
            layout_default_w=2,
            layout_default_h=1,
            layout_max_w=4,
            layout_max_h=3,
            size_tiers={"S": (2, 1), "M": (2, 2), "L": (4, 2)},
            default_tier="S",
            settings_schema=(
                SettingField(
                    key="bookmarks",
                    label="网络收藏",
                    kind="list",
                    default=[],
                    editor="bookmarks_editor",
                    section="content",
                    group_title="网络收藏",
                    max_items=50,
                ),
            ),
            visual_overrides={"preview_color": "#3c4b60"},
            settings_section="bookmarks",
            factory=_bookmarks_module,
        ),
        WidgetSpec(
            id="calendar",
            display_name="月历",
            size="normal",
            empty_state="显示当前月份。",
            category="time",
            priority=60,
            preferred_span=1,
            render_mode="normal",
            empty_policy="normal",
            layout_default_w=4,
            layout_default_h=2,
            layout_max_w=4,
            layout_max_h=3,
            size_tiers={"S": (2, 2), "M": (4, 2), "L": (4, 3)},
            default_tier="M",
            settings_schema=(
                SettingField(key="selected_date", label="选中日期", kind="text", default="", editor=SETTING_EDITOR_RUNTIME),
            ),
            visual_overrides={"preview_color": "#42586c"},
            factory=_calendar_module,
        ),
        WidgetSpec(
            id="weather",
            display_name="天气",
            size="normal",
            empty_state="设置城市后显示天气。",
            category="information",
            priority=50,
            preferred_span=1,
            render_mode="normal",
            empty_policy="compact",
            layout_default_w=2,
            layout_default_h=1,
            layout_max_w=4,
            layout_max_h=3,
            size_tiers={"S": (2, 1), "M": (2, 2), "L": (4, 2)},
            default_tier="S",
            settings_schema=(
                SettingField(
                    key="weather",
                    label="天气",
                    kind="dict",
                    default={},
                    editor="weather_form",
                    section="content",
                    group_title="天气",
                ),
            ),
            visual_overrides={"preview_color": "#344a62"},
            settings_section="weather",
            factory=_weather_module,
        ),
        WidgetSpec(
            id="world_time",
            display_name="世界时间",
            size="wide",
            empty_state="对比三个城市的当地时间",
            category="time",
            priority=50,
            preferred_span=2,
            render_mode="wide",
            empty_policy="normal",
            default_visible=True,
            layout_default_w=4,
            layout_default_h=2,
            layout_min_w=3,
            layout_max_w=8,
            layout_min_h=2,
            layout_max_h=3,
            size_tiers={"S": (3, 2), "M": (4, 2), "L": (8, 2)},
            default_tier="M",
            visual_overrides={"preview_color": "#3a5266"},
            standalone_enabled=True,
        ),
        WidgetSpec(
            id="ai_usage",
            display_name="Token 用量",
            size="wide",
            empty_state="本机 Codex 与导入的 DeepSeek 用量",
            category="information",
            priority=50,
            preferred_span=2,
            render_mode="wide",
            empty_policy="normal",
            default_visible=True,
            layout_default_w=4,
            layout_default_h=2,
            layout_min_w=3,
            layout_max_w=8,
            layout_min_h=2,
            layout_max_h=3,
            size_tiers={"S": (3, 2), "M": (4, 2), "L": (8, 2)},
            default_tier="M",
            visual_overrides={"preview_color": "#3d4f66"},
            standalone_enabled=True,
        ),
        WidgetSpec(
            id="module_manager",
            display_name="模块管理",
            size="compact",
            empty_state="管理首页模块显示和顺序。",
            category="system",
            priority=30,
            preferred_span=1,
            render_mode="compact",
            empty_policy="compact",
            default_visible=False,
            layout_default_w=2,
            layout_default_h=1,
            layout_max_w=3,
            layout_max_h=2,
            standalone_enabled=False,
            settings_section="modules",
            visual_overrides={"preview_color": "#3a4555"},
            factory=_module_manager_module,
        ),
    )


def _module_card(
    definition: DashboardModuleDefinition,
    lines: list[str],
    *,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
    muted: bool = False,
) -> QFrame:
    card = QFrame()
    card.setObjectName(f"HomeModuleCard-{definition.id}")
    card.setProperty("class", "HomeModuleCard")
    card.setProperty("render_mode", render_mode)
    compact_empty = muted and definition.empty_policy == "compact"
    compact_card = compact or render_mode == "compact"
    card.setProperty("empty_state", muted)
    card.setProperty("compact_empty", compact_empty)
    if compact_empty:
        card.setMaximumHeight(124)
    elif compact_card:
        card.setMaximumHeight(150)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 12 if compact_empty else 14, 16, 12 if compact_empty else 14)
    layout.setSpacing(5 if compact_empty or compact_card else 9)

    title = QLabel(definition.display_name, card)
    title.setProperty("class", "HomeModuleTitle")
    layout.addWidget(title)

    max_lines = 2 if compact or definition.empty_policy == "compact" else 6
    for line in lines[:max_lines]:
        label = QLabel(line, card)
        label.setWordWrap(False)
        label.setProperty("class", "HomeMuted" if muted else "HomeModuleItem")
        layout.addWidget(label)
    if not compact_empty and not compact_card:
        layout.addStretch(1)
    return card


def _list_setting(settings: dict[str, object], key: str) -> list[Any]:
    value = settings.get(key)
    return value if isinstance(value, list) else []


def _dict_setting(settings: dict[str, object], key: str) -> dict[str, Any]:
    value = settings.get(key)
    return value if isinstance(value, dict) else {}


def _module_dict(settings: dict[str, object], module_id: str) -> dict[str, Any]:
    modules = _dict_setting(settings, "module_settings")
    value = modules.get(module_id)
    return value if isinstance(value, dict) else {}


def _module_list_setting(
    settings: dict[str, object],
    module_id: str,
    key: str,
) -> list[Any]:
    value = _module_dict(settings, module_id).get(key)
    if isinstance(value, list):
        return value
    return _list_setting(settings, key)


def _module_dict_setting(
    settings: dict[str, object],
    module_id: str,
    key: str,
) -> dict[str, Any]:
    value = _module_dict(settings, module_id).get(key)
    if isinstance(value, dict):
        return value
    return _dict_setting(settings, key)


def _parse_iso_date(value: object) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _recent_module(
    settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    lines: list[str] = []
    for item in _module_list_setting(settings, "recent", "program_usage_items"):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or item.get("path") or "").strip()
        path = str(item.get("path") or "").strip()
        try:
            launch_count = int(item.get("launch_count") or 0)
        except (TypeError, ValueError):
            continue
        if name and path.casefold().endswith(".exe") and launch_count > 0:
            lines.append(f"{name} · {launch_count} 次")
    if lines:
        empty_state = definition.empty_state
    else:
        window_days = normalize_program_usage_window(
            get_module_setting(settings, "recent", "program_usage_window_days", default=7)
        )
        empty_state = f"应用运行后会按近 {window_days} 天启动次数显示排名。"
    return _module_card(
        definition,
        lines or [empty_state],
        compact=compact,
        render_mode=render_mode,
        muted=not lines,
    )


def _schedule_module(
    settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    today = date.today()
    reminders: list[str] = []
    for item in _module_list_setting(settings, "schedule", "reminders"):
        if isinstance(item, dict):
            reminder_date = _parse_iso_date(item.get("date")) or today
            if reminder_date != today:
                continue
            text = str(item.get("text") or item.get("title") or "").strip()
        else:
            text = str(item).strip()
        if text:
            reminders.append(text)
    return _module_card(
        definition,
        reminders or [definition.empty_state],
        compact=compact,
        render_mode=render_mode,
        muted=not reminders,
    )


def _bookmarks_module(
    settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    bookmarks = _module_list_setting(settings, "bookmarks", "bookmarks")
    lines: list[str] = []
    for bookmark in bookmarks:
        if isinstance(bookmark, dict):
            label = str(bookmark.get("title") or bookmark.get("url") or "").strip()
        else:
            label = str(bookmark).strip()
        if label:
            lines.append(label)
    return _module_card(
        definition,
        lines or [definition.empty_state],
        compact=compact,
        render_mode=render_mode,
        muted=not lines,
    )


def _calendar_module(
    _settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    today = date.today()
    if compact:
        return _module_card(
            definition,
            [f"今天 {today.month:02d}-{today.day:02d}"],
            compact=compact,
            render_mode=render_mode,
        )

    card = QFrame()
    card.setObjectName(f"HomeModuleCard-{definition.id}")
    card.setProperty("class", "HomeModuleCard")
    card.setProperty("render_mode", render_mode)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(8)

    title = QLabel(definition.display_name, card)
    title.setProperty("class", "HomeModuleTitle")
    layout.addWidget(title)

    header = QLabel(f"{today.year} 年 {today.month} 月", card)
    header.setProperty("class", "HomeModuleItem")
    layout.addWidget(header)

    calendar_grid = QGridLayout()
    calendar_grid.setHorizontalSpacing(7)
    calendar_grid.setVerticalSpacing(5)
    for column, name in enumerate(("一", "二", "三", "四", "五", "六", "日")):
        label = QLabel(name, card)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setProperty("class", "HomeMuted")
        calendar_grid.addWidget(label, 0, column)
    for row, week in enumerate(calendar.monthcalendar(today.year, today.month), start=1):
        for column, day in enumerate(week):
            label = QLabel("" if day == 0 else f"{day:02d}", card)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setProperty(
                "class",
                "HomeModuleItem" if day == today.day else "HomeModuleBody",
            )
            calendar_grid.addWidget(label, row, column)
    layout.addLayout(calendar_grid)
    layout.addStretch(1)
    return card


def _weather_module(
    settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    weather = _module_dict_setting(settings, "weather", "weather")
    city = str(weather.get("city") or "").strip()
    if not city:
        return _module_card(
            definition,
            [definition.empty_state],
            compact=compact,
            render_mode=render_mode,
            muted=True,
        )
    summary = str(weather.get("summary") or "等待天气数据").strip()
    return _module_card(definition, [city, summary], compact=compact, render_mode=render_mode)


def _module_manager_module(
    _settings: dict[str, object],
    definition: DashboardModuleDefinition,
    compact: bool,
    render_mode: DashboardModuleRenderMode,
) -> QWidget:
    return _module_card(
        definition,
        ["在设置中管理首页模块、顺序和尺寸。"],
        compact=compact,
        render_mode=render_mode,
    )
