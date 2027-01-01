"""Home dashboard widget for the global main tab."""

from __future__ import annotations

import calendar
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from PySide6.QtCore import QDateTime, QEasingCurve, QEvent, QPoint, QPropertyAnimation, QRect, QSize, QTimer, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter
from PySide6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLayout,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from desktop_tidy.services.item_visuals import ItemVisualProvider
from desktop_tidy.services.lock_icons import lock_icon
from desktop_tidy.widgets.ai_usage import AiUsageWidget
from desktop_tidy.widgets.world_time import WorldTimeWidget
from desktop_tidy.services.program_usage import normalize_program_usage_window
from desktop_tidy.widgets.dashboard_modules import (
    DashboardModuleDefinition,
    DashboardModuleRenderMode,
    default_dashboard_modules,
)
from desktop_tidy.widgets.home_schedule import normalize_schedule_entries, split_schedule_for_date
from desktop_tidy.widgets.module_settings import (
    LEGACY_TOPLEVEL_MODULE_KEYS,
    get_module_payload,
    get_module_setting,
    has_module_setting,
    normalize_home_settings,
    set_module_setting,
)
from desktop_tidy.widgets.module_appearance import (
    ACCENT_PRESETS,
    DENSITY_LABELS,
    MODULE_APPEARANCE_KEY,
    OPACITY_PRESETS,
    RADIUS_PRESETS,
    appearance_stylesheet,
    card_property_values,
    get_module_appearance,
    normalize_module_appearance,
    set_module_appearance as set_module_appearance_setting,
)
from desktop_tidy.widgets.home_layout import (
    HomeLayoutSpec,
    HomeModuleLayout,
    apply_module_size,
    layout_specs_from_widgets,
    build_recommended_home_layout,
    HOME_LAYOUT_PRESET_VERSION,
    migrate_home_layout_preset,
    normalize_home_module_layout,
    project_home_module_layout,
    resize_module as resize_home_module,
    set_module_position as set_home_module_position,
)
from desktop_tidy.widgets.home_capacity import (
    program_usage_capacity,
    schedule_entry_capacity,
)
from desktop_tidy.widgets.home_cards import (
    HOME_CARD_TITLE_FONT_SIZE,
    HOME_INLINE_BUTTON_HEIGHT,
    HOME_MUTED_FONT_SIZE,
    create_home_module_card,
)
from desktop_tidy.widgets.schedule_presenter import present_schedule_entry
from desktop_tidy.widgets.home_presentation import (
    HomePresentationMode,
    home_module_presentation,
)
from desktop_tidy.widgets.models import WidgetDefinition, WidgetVisualPreset

HOME_GRID_UNITS = 8
HOME_UNIT_WIDTH = 144
HOME_GRID_GAP = 12
HOME_ROOT_HORIZONTAL_MARGIN = 24
HOME_CONTENT_RECOMMENDED_WIDTH = HOME_GRID_UNITS * HOME_UNIT_WIDTH + (
    HOME_GRID_UNITS - 1
) * HOME_GRID_GAP
HOME_WIDGET_RECOMMENDED_WIDTH = (
    HOME_CONTENT_RECOMMENDED_WIDTH + HOME_ROOT_HORIZONTAL_MARGIN * 2
)
HOME_WIDGET_MAX_WIDTH = HOME_WIDGET_RECOMMENDED_WIDTH
HOME_MODULE_RESIZE_MARGIN = 12
HOME_MODULE_HEIGHT_UNIT = 96
HOME_MODULE_MIN_HEIGHT = 132
HOME_HERO_HEIGHT = 60
HOME_GRID_MAX_ROWS = 6

HOME_VISUAL = WidgetVisualPreset(
    preset_id="home-dashboard",
    accent_color="#2aa8ff",
    background="#0b1722",
    foreground="#f8fafc",
    secondary_foreground="rgba(248,250,252, 184)",
    card_background="rgba(31,35,45, 235)",
    recommended_width=HOME_WIDGET_RECOMMENDED_WIDTH,
    recommended_height=560,
    min_width=640,
    min_height=420,
    max_width=HOME_WIDGET_MAX_WIDTH,
    max_height=1000,
)

_REMINDER_TIME_RE = re.compile(
    r"^\s*(?:(?:\d{4}[-/])?\d{1,2}[-/]\d{1,2}\s+)?"
    r"(?P<hour>[0-2]?\d):(?P<minute>[0-5]\d)\b"
)


def _parse_iso_date(value: object, fallback: date | None = None) -> date:
    if fallback is None:
        fallback = date.today()
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return fallback


def _normalize_bookmark_url(value: object) -> str | None:
    url = str(value).strip()
    if not url:
        return None
    if re.search(r"\s", url):
        return None
    if "://" not in url:
        url = f"https://{url}"
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return url


def _shift_month(value: date, delta: int) -> date:
    month_index = value.year * 12 + value.month - 1 + delta
    year = month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


class _CalendarDayButton(QPushButton):
    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.property("has_reminder"):
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#1c4c70" if self.property("selected") else "#9dd2ff"))
            painter.drawEllipse(QPoint(self.width() // 2, self.height() - 4), 2, 2)


class _HomeProgramUsageIconGrid(QWidget):
    """Relayout fixed-size recent items and report their exact content height."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HomeProgramUsageIconGrid")
        self.setProperty("column_count", 2)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self._buttons: list[QToolButton] = []
        self._columns = 0
        self._preferred_columns = 2
        self._row_height = 82
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(4)
        self._grid.setVerticalSpacing(4)

    def set_buttons(
        self,
        buttons: list[QToolButton],
        *,
        total_count: int | None = None,
    ) -> None:
        self._buttons = list(buttons)
        total = max(len(self._buttons), int(total_count or 0))
        self.setProperty("visible_item_count", len(self._buttons))
        self.setProperty("hidden_item_count", total - len(self._buttons))
        self._relayout(force=True)

    def set_layout_metrics(self, *, columns: int, row_height: int) -> None:
        self._preferred_columns = max(1, min(4, int(columns)))
        self._row_height = max(48, int(row_height))
        self._relayout(force=True)

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self._relayout()

    def _column_count(self) -> int:
        return self._preferred_columns

    def _relayout(self, *, force: bool = False) -> None:
        columns = self._column_count()
        if not force and columns == self._columns:
            return
        self._columns = columns
        self.setProperty("column_count", columns)
        while self._grid.count():
            self._grid.takeAt(0)
        for index, button in enumerate(self._buttons):
            self._grid.addWidget(button, index // columns, index % columns)
        rows = max(1, (len(self._buttons) + columns - 1) // columns)
        content_height = rows * self._row_height + max(0, rows - 1) * 4
        self.setProperty("content_height", content_height)
        self.setMinimumHeight(content_height)
        self.setMaximumHeight(content_height)
        self.updateGeometry()


class _HomeModuleGridItem:
    def __init__(self, widget: QWidget) -> None:
        self._widget = widget

    def widget(self) -> QWidget:
        return self._widget


class _HomeModuleGridSnapshot:
    def __init__(self, owner: "HomeDashboardWidget") -> None:
        self._owner = owner

    def count(self) -> int:
        return len(self._owner._module_widgets)

    def itemAt(self, index: int) -> _HomeModuleGridItem:
        return _HomeModuleGridItem(self._owner._module_widgets[index])

    def getItemPosition(self, index: int) -> tuple[int, int, int, int]:
        widget = self._owner._module_widgets[index]
        module_id = str(widget.property("module_id") or "")
        return self._owner._module_grid_position_tuple(module_id)


class HomeDashboardWidget(QWidget):
    """The single Home tab, composed from local dashboard modules."""

    _SCROLLBAR_STYLE = (
        "QScrollBar:vertical { background: transparent; width: 8px; margin: 2px 0; }"
        "QScrollBar::handle:vertical { background: rgba(255, 255, 255, 46);"
        " border-radius: 3px; min-height: 36px; }"
        "QScrollBar::handle:vertical:hover { background: rgba(255, 255, 255, 84); }"
        "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
        "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }"
    )

    settings_changed = Signal(dict)
    item_open_requested = Signal(str)
    url_open_requested = Signal(str)
    weather_refresh_requested = Signal(str)
    home_settings_requested = Signal(str)

    def __init__(
        self,
        settings: dict[str, object],
        parent: QWidget | None = None,
        *,
        module_definitions: tuple[DashboardModuleDefinition, ...] | None = None,
        standalone: bool = False,
        item_visual_provider: ItemVisualProvider | None = None,
        persist_layout_migration: bool = False,
    ) -> None:
        super().__init__(parent)
        self._settings = dict(settings)
        normalize_home_settings(self._settings)
        normalize_module_appearance(self._settings)
        self._standalone = bool(standalone)
        self._item_visual_provider = item_visual_provider or ItemVisualProvider()
        if module_definitions is None:
            module_definitions = default_dashboard_modules()
        self._definitions = {entry.id: entry for entry in module_definitions}
        self._definition_order = [entry.id for entry in module_definitions]
        self._animations: list[QPropertyAnimation] = []
        self._module_widgets: list[QWidget] = []
        self._expanded_module = ""
        self._module_cards_by_id: dict[str, QWidget] = {}
        self._module_drag_handles: dict[str, QPushButton] = {}
        self._module_render_modes: dict[str, DashboardModuleRenderMode] = {}
        self._module_presentations: dict[str, HomePresentationMode] = {}
        self._module_drag_source_id = ""
        self._module_drag_started = False
        self._module_drag_start_global = QPoint()
        self._module_drag_start_column = 0
        self._module_drag_start_row = 0
        self._last_drag_target: tuple[int, int] | None = None
        self._module_drag_original_positions: dict[str, dict[str, int]] = {}
        self._module_drop_target_id = ""
        self._module_resize_source_id = ""
        self._module_resize_started = False
        self._module_resize_start_global = QPoint()
        self._module_resize_start_width = 1
        self._module_resize_start_height = 1
        self._module_resize_preview_width = 1
        self._module_resize_preview_height = 1
        self._module_resize_axis = ""
        self._module_resize_original_spans: dict[str, dict[str, int]] = {}
        self._layout_columns = 0
        self._layout_units = 0
        self._compact_modules = False
        self._dashboard_mode = ""
        self._reduced_motion = bool(self._settings.get("reduced_motion", False))
        self._layout_locked = (
            True if self._standalone else bool(self._settings.get("layout_locked", True))
        )
        self._visible_modules = self._read_visible_modules()
        self._layout_specs = self._home_layout_specs()
        self._module_layout, self._layout_preset_migrated = migrate_home_layout_preset(
            self._visible_modules,
            self._layout_specs,
            self._settings,
        )
        self._settings["layout_preset_version"] = HOME_LAYOUT_PRESET_VERSION
        self._persist_layout_migration = bool(persist_layout_migration)
        self._projected_module_layout: HomeModuleLayout = {}
        self._module_spans = self._read_module_spans()
        self._module_positions = self._read_module_positions()
        self._schedule_undo_entry: dict[str, object] | None = None
        self._schedule_undo_timer = QTimer(self)
        self._schedule_undo_timer.setSingleShot(True)
        self._schedule_undo_timer.setInterval(4_000)
        self._schedule_undo_timer.timeout.connect(self._expire_schedule_undo)

        self.setObjectName("HomeDashboardWidgetRoot")
        self.setProperty("reduced_motion", self._reduced_motion)
        self.setProperty("layout_columns", 0)
        self.setProperty("layout_units", 0)
        self.setProperty("dashboard_mode", "")
        self.setProperty("compact_modules", False)
        self.setProperty("layout_locked", self._layout_locked)
        if self._standalone:
            self.setMinimumSize(240, 140)
            self.setMaximumSize(420, 320)
        else:
            self.setMinimumSize(HOME_VISUAL.min_width, HOME_VISUAL.min_height)
            self.setMaximumSize(HOME_VISUAL.max_width, HOME_VISUAL.max_height)
        self.setStyleSheet(self._style_sheet())

        self._root_layout = QVBoxLayout(self)
        if self._standalone:
            self._root_layout.setContentsMargins(0, 0, 0, 0)
        else:
            self._root_layout.setContentsMargins(
                HOME_ROOT_HORIZONTAL_MARGIN, 20, HOME_ROOT_HORIZONTAL_MARGIN, 22
            )
        self._root_layout.setSpacing(14)
        self._root_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)

        self._dashboard_shell = QWidget(self)
        self._dashboard_shell.setObjectName("HomeDashboardShell")
        # QScrollArea reparents its content below the viewport's style boundary.
        self._dashboard_shell.setStyleSheet(self._style_sheet())
        self._dashboard_shell.setMaximumWidth(HOME_CONTENT_RECOMMENDED_WIDTH)
        self._dashboard_shell.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Minimum,
        )
        self._dashboard_layout = QVBoxLayout(self._dashboard_shell)
        self._dashboard_layout.setContentsMargins(0, 0, 0, 0)
        self._dashboard_layout.setSpacing(10)

        self._hero_time = QLabel(self)
        self._hero_time.setObjectName("HomeHeroTime")
        self._hero_date = QLabel(self)
        self._hero_date.setObjectName("HomeHeroDate")
        self._weather_status = QFrame(self)
        self._weather_status.setObjectName("HomeHeroWeatherStatus")
        self._weather_status.setMinimumWidth(160)
        self._weather_status.setMaximumWidth(280)
        self._weather_status.setFixedHeight(34)
        self._weather_status.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Fixed,
        )
        weather_status_layout = QHBoxLayout(self._weather_status)
        weather_status_layout.setContentsMargins(10, 4, 10, 4)
        weather_status_layout.setSpacing(7)
        self._weather_city_label = QLabel(self._weather_status)
        self._weather_city_label.setObjectName("HomeHeroWeatherCity")
        self._weather_city_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._weather_summary_label = QLabel(self._weather_status)
        self._weather_summary_label.setObjectName("HomeHeroWeatherSummary")
        self._weather_summary_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._weather_summary_label.setWordWrap(False)
        self._weather_summary_label.setMaximumWidth(180)
        weather_status_layout.addWidget(self._weather_city_label)
        weather_status_layout.addWidget(self._weather_summary_label)
        self._edit_button = QPushButton("", self)
        self._edit_button.setFixedSize(36, 36)
        self._edit_button.setIconSize(QSize(18, 18))
        self._edit_button.setObjectName("HomeLayoutLockButton")
        self._edit_button.clicked.connect(self._toggle_layout_lock)
        self._lock_button = self._edit_button
        self._sync_lock_button()

        if not self._standalone:
            self._hero_panel = self._build_hero_panel()
            self._dashboard_layout.addWidget(self._hero_panel)

        self._content_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._content_layout.setContentsMargins(0, 0, 0, 0)
        self._content_layout.setSpacing(HOME_GRID_GAP)
        self._content_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._module_area = QWidget(self)
        self._module_area.setObjectName("HomeModuleArea")
        self._module_area.setMaximumWidth(HOME_CONTENT_RECOMMENDED_WIDTH)
        self._drag_outline = QFrame(self._module_area)
        self._drag_outline.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._drag_outline.setStyleSheet("background: transparent; border: 2px dashed #9dd2ff; border-radius: 10px;")
        self._drag_outline.hide()
        self._module_area.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self._module_grid = _HomeModuleGridSnapshot(self)
        self._content_layout.addWidget(self._module_area, 1)

        self._dashboard_layout.addLayout(self._content_layout, 1)
        self._dashboard_scroll = QScrollArea(self)
        self._dashboard_scroll.setObjectName("HomeDashboardScroll")
        self._dashboard_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._dashboard_scroll.setWidgetResizable(True)
        self._dashboard_scroll.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        )
        self._dashboard_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._dashboard_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._dashboard_scroll.viewport().setStyleSheet("background: transparent;")
        self._dashboard_scroll.verticalScrollBar().setStyleSheet(self._SCROLLBAR_STYLE)
        self._dashboard_scroll.setWidget(self._dashboard_shell)
        self._root_layout.addWidget(self._dashboard_scroll, 1)

        self._clock_timer = QTimer(self)
        self._clock_timer.setInterval(60_000)
        self._clock_timer.timeout.connect(self._update_clock)
        self._clock_timer.start()
        self._update_clock()
        self._apply_responsive_layout(force=True)
        self._animate_entry()
        if self._persist_layout_migration and self._layout_preset_migrated:
            QTimer.singleShot(0, self._emit_settings_changed)

    def _style_sheet(self) -> str:
        return """
            QWidget#HomeDashboardWidgetRoot {
                background: transparent;
                color: #f8fafc;
                font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
            }
            QFrame#HomeHeroPanel {
                background: rgba(18, 23, 34, 242);
                border: 1px solid rgba(255, 255, 255, 26);
                border-radius: 16px;
            }
            QFrame.HomeModuleCard {
                background: rgba(21, 27, 38, 226);
                border: 1px solid rgba(255, 255, 255, 24);
                border-top-color: rgba(255, 255, 255, 40);
                border-radius: 16px;
            }
            QFrame.HomeModuleCard[visual_priority="primary"] {
                background: rgba(24, 31, 44, 246);
                border: 1px solid rgba(42, 168, 255, 46);
                border-top-color: rgba(42, 168, 255, 96);
            }
            QFrame.HomeModuleCard[visual_priority="secondary"] {
                background: rgba(21, 27, 38, 226);
                border: 1px solid rgba(255, 255, 255, 24);
                border-top-color: rgba(255, 255, 255, 40);
            }
            QFrame.HomeModuleCard:hover {
                border: 1px solid rgba(42, 168, 255, 96);
                border-top-color: rgba(157, 210, 255, 130);
            }
            QFrame.HomeModuleCard[dragging="true"] {
                background: rgba(34, 38, 48, 245);
                border: 1px solid rgba(42, 168, 255, 184);
            }
            QFrame.HomeModuleCard[drop_target="true"] {
                border: 1px solid rgba(42, 168, 255, 224);
            }
            QFrame.HomeModuleCard[resizing="true"] {
                border: 1px solid rgba(42, 168, 255, 224);
                background: rgba(34, 38, 48, 245);
            }
            QLabel#HomeHeroTime {
                color: #f8fafc;
                font-size: 26px;
                font-weight: 750;
            }
            QLabel#HomeHeroDate {
                color: rgba(248, 250, 252, 199);
                font-size: 13px;
            }
            QFrame#HomeHeroWeatherStatus {
                background: rgba(255, 255, 255, 14);
                border-radius: 9px;
            }
            QLabel#HomeHeroWeatherCity {
                color: rgba(248, 250, 252, 235);
                font-size: 12px;
                font-weight: 650;
            }
            QLabel#HomeHeroWeatherSummary {
                color: rgba(248, 250, 252, 173);
                font-size: 12px;
            }
            QLabel.HomeModuleTitle {
                color: #f2f6fb;
                font-size: __HOME_CARD_TITLE_SIZE__px;
                font-weight: 700;
            }
            QLabel.HomeModuleBody {
                color: rgba(226, 236, 248, 202);
                font-size: 13px;
            }
            QLabel.HomeModuleItem {
                color: rgba(226, 236, 248, 236);
                font-size: 13px;
                padding: 2px 0;
            }
            QLabel.HomeMuted {
                color: rgba(200, 214, 230, 150);
                font-size: __HOME_MUTED_SIZE__px;
            }
            QPushButton#HomeLayoutLockButton,
            QPushButton.HomeInlineButton,
            QPushButton.HomeTextButton {
                color: #e8f1fb;
                background: rgba(255, 255, 255, 18);
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 9px;
                padding: 4px 12px;
                font-size: 12px;
            }
            QPushButton#HomeLayoutLockButton {
                padding: 0;
            }
            QPushButton#HomeLayoutLockButton:hover,
            QPushButton.HomeInlineButton:hover,
            QPushButton.HomeTextButton:hover {
                background: rgba(42, 168, 255, 46);
                border-color: rgba(42, 168, 255, 132);
            }
            QPushButton.HomeInlineButton:disabled,
            QPushButton.HomeTextButton:disabled {
                color: rgba(200, 214, 230, 90);
                background: rgba(255, 255, 255, 12);
            }
            QPushButton.HomeSegmentButton:checked {
                color: #dff1ff;
                background: rgba(42, 168, 255, 62);
                border-color: rgba(42, 168, 255, 160);
                font-weight: 650;
            }
            QPushButton.HomeModuleDragHandle {
                color: rgba(200, 214, 230, 165);
                background: transparent;
                border: 1px solid transparent;
                border-radius: 7px;
                padding: 0 6px;
                font-size: 12px;
            }
            QPushButton.HomeModuleDragHandle:hover {
                color: #f2f6fb;
                background: rgba(42, 168, 255, 40);
                border-color: rgba(42, 168, 255, 102);
            }
            QPushButton.HomeModuleDragHandle:pressed {
                background: rgba(42, 168, 255, 71);
                border-color: rgba(42, 168, 255, 184);
            }
            QToolButton.HomeProgramUsageIconButton {
                color: rgba(226, 236, 248, 218);
                background: transparent;
                border: 1px solid transparent;
                border-radius: 10px;
                padding: 4px 2px 2px 2px;
                font-size: 11px;
            }
            QToolButton.HomeProgramUsageIconButton::menu-indicator {
                image: none;
                width: 0px;
                height: 0px;
            }
            QToolButton.HomeProgramUsageIconButton:hover {
                background: rgba(255, 255, 255, 16);
                border-color: rgba(42, 168, 255, 72);
            }
            QLabel.HomeScheduleTime {
                color: rgba(248, 250, 252, 173);
                font-size: 11px;
            }
            QLabel#HomeScheduleDateNumber {
                color: #9dd2ff;
                font-size: 28px;
                font-weight: 750;
            }
            QLabel#HomeScheduleDateContext {
                color: rgba(248, 250, 252, 235);
                font-size: 13px;
                font-weight: 650;
            }
            QLabel#HomeScheduleDateRelation {
                color: rgba(248, 250, 252, 153);
                font-size: 11px;
            }
            QFrame.HomeScheduleEventRow {
                background: rgba(255, 255, 255, 10);
                border: 0;
                border-radius: 8px;
            }
            QFrame.HomeScheduleEventRow[schedule_status="current"] {
                background: rgba(42, 168, 255, 31);
            }
            QFrame#HomeScheduleNextFocus {
                background: rgba(42, 168, 255, 24);
                border: 1px solid rgba(42, 168, 255, 61);
                border-radius: 9px;
            }
            QLabel#HomeScheduleFocusEyebrow {
                color: #9dd2ff;
                font-size: 10px;
                font-weight: 700;
            }
            QPushButton#HomeComponentsButton { padding: 3px 18px 3px 10px; }
            QPushButton.HomeInlineButton:focus, QComboBox#UsagePeriod:focus {
                border: 2px solid #9dd2ff;
            }
            QLabel.HomeReading { color: #f8fafc; }
            QLabel#HomeScheduleFocusTitle {
                color: #f8fafc;
                font-size: 14px;
                font-weight: 700;
            }
            QLabel#HomeScheduleFocusTime {
                color: #f8fafc;
                font-size: 18px;
                font-weight: 700;
            }
            QLabel#HomeScheduleFocusMeta {
                color: rgba(248, 250, 252, 158);
                font-size: 10px;
            }
            QFrame#HomeScheduleTimeList {
                background: transparent;
                border: 0;
            }
            QLabel.HomeScheduleStatus {
                color: rgba(157, 210, 255, 224);
                font-size: 10px;
            }
            QFrame#HomeScheduleEmptyState {
                background: rgba(255, 255, 255, 9);
                border: 1px dashed rgba(157, 210, 255, 66);
                border-radius: 12px;
            }
            QLabel#HomeScheduleEmptyTitle {
                color: #e8f2ff;
                font-size: 13px;
                font-weight: 650;
            }
            QLabel#HomeScheduleEmptyHint {
                color: rgba(200, 214, 230, 155);
                font-size: 11px;
            }
            QPushButton.HomeScheduleTaskCheck {
                color: rgba(248, 250, 252, 199);
                background: transparent;
                border: 1px solid rgba(248, 250, 252, 92);
                border-radius: 12px;
                padding: 0;
            }
            QPushButton.HomeScheduleTaskCheck:hover {
                color: #f8fafc;
                border-color: rgba(42, 168, 255, 184);
                background: rgba(42, 168, 255, 31);
            }
            QPushButton.HomeCalendarDay {
                color: rgba(226, 236, 248, 212);
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
                padding: 3px 4px;
                min-width: 28px;
                font-size: 12px;
            }
            QPushButton.HomeCalendarDay:hover {
                background: rgba(255, 255, 255, 22);
                border-color: rgba(42, 168, 255, 86);
            }
            QPushButton.HomeCalendarDay[today="true"] {
                color: #bfe2ff;
                background: rgba(42, 168, 255, 24);
                border-color: rgba(157, 210, 255, 96);
                font-weight: 650;
            }
            QPushButton.HomeCalendarDay[selected="true"] {
                color: #07131e;
                background: #2aa8ff;
                border-color: #9dd2ff;
                font-weight: 700;
            }
            QPushButton.HomeCalendarDay[has_reminder="true"] {
                padding-bottom: 5px;
            }
            QFrame#HomeWorldDivider {
                background: rgba(255, 255, 255, 20);
                border: 0;
                border-radius: 0;
            }
            QLabel.HomeWorldCity {
                color: rgba(200, 214, 230, 175);
                font-size: 12px;
            }
            QLabel.HomeWorldCity[base_city="true"] {
                color: #9dd2ff;
                font-weight: 650;
            }
            QScrollBar:vertical {
                background: transparent;
                width: 8px;
                margin: 2px 0;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 40);
                border-radius: 3px;
                min-height: 36px;
            }
            QScrollBar::handle:vertical:hover {
                background: rgba(255, 255, 255, 78);
            }
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {
                height: 0;
            }
            QScrollBar::add-page:vertical,
            QScrollBar::sub-page:vertical {
                background: transparent;
            }
            __HOME_APPEARANCE_RULES__
        """.replace(
            "__HOME_CARD_TITLE_SIZE__", str(HOME_CARD_TITLE_FONT_SIZE)
        ).replace("__HOME_MUTED_SIZE__", str(HOME_MUTED_FONT_SIZE)).replace(
            "__HOME_APPEARANCE_RULES__",
            appearance_stylesheet(self._module_appearance_map()),
        )

    def _build_hero_panel(self) -> QFrame:
        hero = QFrame(self)
        hero.setObjectName("HomeHeroPanel")
        hero.setFixedHeight(HOME_HERO_HEIGHT)
        layout = QHBoxLayout(hero)
        layout.setContentsMargins(16, 8, 14, 8)
        layout.setSpacing(12)

        layout.addWidget(self._hero_time)
        layout.addWidget(self._hero_date)
        layout.addStretch(1)

        layout.addWidget(
            self._weather_status,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
        )
        components = QPushButton("主页组件", hero)
        components.setObjectName("HomeComponentsButton")
        components.setProperty("class", "HomeInlineButton")
        components.setAccessibleDescription("勾选要显示在主页的组件")
        components.setMinimumHeight(32)
        menu = QMenu(components)
        for definition in self._definitions.values():
            action = menu.addAction(definition.display_name)
            action.setData(definition.id)
            action.setCheckable(True)

        def sync_checks() -> None:
            for action in menu.actions():
                action.setChecked(action.data() in self._visible_modules)

        menu.aboutToShow.connect(sync_checks)
        menu.triggered.connect(lambda action: self._choose_home_component(action.data(), action.isChecked()))
        components.setMenu(menu)
        layout.addWidget(components)
        layout.addWidget(self._edit_button, 0, Qt.AlignmentFlag.AlignVCenter)
        return hero

    def _choose_home_component(self, module_id: str, visible: bool) -> None:
        self.set_module_visible(module_id, visible)
        if visible and module_id in self._module_cards_by_id:
            self._dashboard_scroll.ensureWidgetVisible(self._module_cards_by_id[module_id], 8, 8)

    def _read_visible_modules(self) -> list[str]:
        configured = self._settings.get("modules")
        if isinstance(configured, list):
            return [str(entry) for entry in configured if str(entry) in self._definitions]
        return [
            module_id
            for module_id in self._definition_order
            if self._definitions[module_id].default_visible
        ]

    def _home_layout_specs(self) -> dict[str, HomeLayoutSpec]:
        return layout_specs_from_widgets(self._definitions.values())

    def _read_module_spans(self) -> dict[str, dict[str, int]]:
        return {
            module_id: {"w": layout["w"], "h": layout["h"]}
            for module_id, layout in self._module_layout.items()
        }

    def _read_module_positions(self) -> dict[str, dict[str, int]]:
        return {
            module_id: {"x": layout["x"], "y": layout["y"]}
            for module_id, layout in self._module_layout.items()
        }

    def _sync_legacy_layout_views(self) -> None:
        self._module_spans = self._read_module_spans()
        self._module_positions = self._read_module_positions()
    def _normalize_current_module_layout(self) -> None:
        settings = dict(self._settings)
        settings["module_layout"] = {
            module_id: dict(layout)
            for module_id, layout in self._module_layout.items()
            if module_id in self._definitions
        }
        self._module_layout = normalize_home_module_layout(
            self._visible_modules,
            self._layout_specs,
            settings,
        )
        self._sync_legacy_layout_views()

    def _module_appearance_map(self) -> dict[str, object]:
        appearance = self._settings.get(MODULE_APPEARANCE_KEY)
        return dict(appearance) if isinstance(appearance, dict) else {}

    def _module_appearance_payload(self, module_id: str) -> dict[str, object]:
        return get_module_appearance(self._settings, module_id)

    def _module_density(self, module_id: str) -> str:
        value = self._module_appearance_payload(module_id).get("density")
        return str(value) if isinstance(value, str) and value else "normal"

    def _apply_card_appearance(self, card: QWidget, module_id: str) -> None:
        props = card_property_values(self._module_appearance_payload(module_id))
        for name, value in props.items():
            card.setProperty(name, value)

    def _refresh_appearance_stylesheet(self) -> None:
        sheet = self._style_sheet()
        self.setStyleSheet(sheet)
        self._dashboard_shell.setStyleSheet(sheet)

    def _repolish_card(self, card: QWidget) -> None:
        style = card.style()
        style.unpolish(card)
        style.polish(card)
        card.update()

    def _recreate_module_card(self, module_id: str) -> None:
        widget = self._module_cards_by_id.pop(module_id, None)
        self._module_drag_handles.pop(module_id, None)
        self._module_render_modes.pop(module_id, None)
        self._module_presentations.pop(module_id, None)
        if widget is not None:
            self._stop_widget_animations(widget)
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        self._apply_responsive_layout(force=True)

    def set_module_appearance(self, module_id: str, overrides: object) -> bool:
        """Replace one card's appearance overrides; ``None`` restores defaults."""
        if module_id not in self._definitions:
            return False
        before = self._module_appearance_payload(module_id)
        before_density = self._module_density(module_id)
        set_module_appearance_setting(self._settings, module_id, overrides)
        after = self._module_appearance_payload(module_id)
        if after == before:
            return False
        self._refresh_appearance_stylesheet()
        if self._module_density(module_id) != before_density:
            self._recreate_module_card(module_id)
        else:
            card = self._module_cards_by_id.get(module_id)
            if card is not None:
                self._apply_card_appearance(card, module_id)
                self._repolish_card(card)
        self._emit_settings_changed()
        return True

    def update_module_appearance(self, module_id: str, key: str, value: object) -> bool:
        """Set or clear one appearance key (``None``/``""`` clears it)."""
        overrides = dict(self._module_appearance_payload(module_id))
        if value in (None, ""):
            overrides.pop(key, None)
        else:
            overrides[key] = value
        return self.set_module_appearance(module_id, overrides or None)

    def module_tier(self, module_id: str) -> str:
        definition = self._definitions.get(module_id)
        item = self._module_layout.get(module_id)
        if definition is None or item is None:
            return ""
        return definition.tier_for_size(int(item.get("w", 0)), int(item.get("h", 0)))

    def set_module_tier(self, module_id: str, tier: str) -> bool:
        """Switch a card to a named size tier and let the grid reflow."""
        definition = self._definitions.get(module_id)
        if definition is None or module_id not in self._visible_modules:
            return False
        span = definition.tier_span(tier)
        if span is None:
            return False
        changed, layout = apply_module_size(
            self._module_layout,
            module_id,
            span[0],
            span[1],
            self._visible_modules,
            self._layout_specs,
        )
        if not changed:
            return False
        self._module_layout = layout
        self._sync_legacy_layout_views()
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()
        return True

    def _build_module_context_menu(self, module_id: str) -> QMenu | None:
        definition = self._definitions.get(module_id)
        if definition is None:
            return None
        menu = QMenu(self)
        current_tier = self.module_tier(module_id)
        tiers = definition.tier_choices()
        if tiers:
            tier_menu = menu.addMenu("尺寸档位")
            for label, tier in tiers:
                action = tier_menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(tier == current_tier)
                action.triggered.connect(
                    lambda _checked=False, target=tier: self.set_module_tier(module_id, target)
                )
        overrides = self._module_appearance_payload(module_id)
        appearance_menu = menu.addMenu("单卡外观")

        accent_menu = appearance_menu.addMenu("强调色")
        current_accent = str(overrides.get("accent_color") or "")
        for label, value in ACCENT_PRESETS:
            action = accent_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == current_accent)
            action.triggered.connect(
                lambda _checked=False, accent=value: self.update_module_appearance(
                    module_id, "accent_color", accent or None
                )
            )

        opacity_menu = appearance_menu.addMenu("不透明度")
        current_opacity = overrides.get("opacity")
        current_opacity_value = (
            f"{float(current_opacity):.2f}" if current_opacity is not None else ""
        )
        for label, value in OPACITY_PRESETS:
            data = "" if value == "" else f"{float(value):.2f}"
            caption = "继承全局" if value == "" else label
            action = opacity_menu.addAction(caption)
            action.setCheckable(True)
            action.setChecked(data == current_opacity_value)
            action.triggered.connect(
                lambda _checked=False, opacity=value: self.update_module_appearance(
                    module_id, "opacity", None if opacity == "" else opacity
                )
            )

        radius_menu = appearance_menu.addMenu("圆角")
        current_radius = overrides.get("radius")
        current_radius_value = (
            str(int(current_radius)) if current_radius is not None else ""
        )
        for label, value in RADIUS_PRESETS:
            data = "" if value == "" else str(int(value))
            caption = "继承全局" if value == "" else label
            action = radius_menu.addAction(caption)
            action.setCheckable(True)
            action.setChecked(data == current_radius_value)
            action.triggered.connect(
                lambda _checked=False, radius=value: self.update_module_appearance(
                    module_id, "radius", None if radius == "" else radius
                )
            )

        density_menu = appearance_menu.addMenu("密度")
        current_density = str(overrides.get("density") or "")
        inherit_action = density_menu.addAction("继承全局")
        inherit_action.setCheckable(True)
        inherit_action.setChecked(not current_density)
        inherit_action.triggered.connect(
            lambda _checked=False: self.update_module_appearance(module_id, "density", None)
        )
        for label, value in DENSITY_LABELS:
            action = density_menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(value == current_density)
            action.triggered.connect(
                lambda _checked=False, density=value: self.update_module_appearance(
                    module_id, "density", density
                )
            )

        appearance_menu.addSeparator()
        reset_appearance = appearance_menu.addAction("恢复默认外观")
        reset_appearance.setEnabled(bool(overrides))
        reset_appearance.triggered.connect(
            lambda _checked=False: self.set_module_appearance(module_id, None)
        )
        return menu

    def _show_module_context_menu(self, module_id: str, global_pos: QPoint) -> None:
        menu = self._build_module_context_menu(module_id)
        if menu is not None:
            menu.exec(global_pos)

    def set_module_visible(self, module_id: str, visible: bool) -> None:
        if module_id not in self._definitions:
            return
        currently_visible = module_id in self._visible_modules
        if visible == currently_visible:
            return
        if visible:
            self._visible_modules.append(module_id)
        else:
            if module_id == self._expanded_module:
                self._expanded_module = ""
            self._visible_modules = [
                current for current in self._visible_modules if current != module_id
            ]
        self._normalize_current_module_layout()
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()

    def move_module(self, module_id: str, delta: int) -> None:
        if module_id not in self._visible_modules:
            return
        index = self._visible_modules.index(module_id)
        target = max(0, min(len(self._visible_modules) - 1, index + delta))
        if index == target:
            return
        self._visible_modules.pop(index)
        self._visible_modules.insert(target, module_id)
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()

    def _toggle_layout_lock(self) -> None:
        self._set_layout_locked(not self._layout_locked, emit=True)

    def _toggle_editor(self) -> None:
        self._toggle_layout_lock()

    def _show_editor(self) -> None:
        self.home_settings_requested.emit("modules")

    def _hide_editor(self) -> None:
        self._set_layout_locked(True, emit=True)

    def _set_layout_locked(self, locked: bool, *, emit: bool = False) -> None:
        locked = bool(locked)
        if self._layout_locked == locked:
            self._sync_lock_button()
            return
        self._layout_locked = locked
        if not locked and self._expanded_module:
            self._set_expanded_module("")
        self.setProperty("layout_locked", self._layout_locked)
        if locked:
            self._finish_module_drag(commit=False)
            self._finish_module_resize(commit=False)
        self._sync_lock_button()
        self._set_module_drag_handles_visible(not locked)
        self._animate_lock_button_feedback()
        if emit:
            self._emit_settings_changed()

    def _sync_lock_button(self) -> None:
        if not hasattr(self, "_lock_button"):
            return
        self._lock_button.setText("")
        self._lock_button.setIcon(lock_icon(locked=self._layout_locked, size=18))
        tooltip = "解锁首页布局" if self._layout_locked else "锁定首页布局"
        self._lock_button.setProperty("layout_locked", self._layout_locked)
        self._lock_button.setToolTip(tooltip)
        self._lock_button.setAccessibleName(tooltip)
        style = self._lock_button.style()
        style.unpolish(self._lock_button)
        style.polish(self._lock_button)

    def keyPressEvent(self, event) -> None:
        if event.key() != Qt.Key.Key_Escape:
            super().keyPressEvent(event)
            return
        if self._module_drag_source_id:
            self._finish_module_drag(commit=False)
        elif self._module_resize_source_id:
            self._finish_module_resize(commit=False)
        elif self._expanded_module:
            self._set_expanded_module("")
        else:
            super().keyPressEvent(event)
            return
        event.accept()

    def _position_editor_panel(self) -> None:
        self._sync_content_layout()

    def _content_width(self) -> int:
        margins = self._root_layout.contentsMargins()
        width = self.width() or HOME_VISUAL.recommended_width
        return max(0, width - margins.left() - margins.right())

    def _sync_content_layout(self) -> None:
        if not hasattr(self, "_content_layout"):
            return
        if self._content_layout.direction() != QBoxLayout.Direction.LeftToRight:
            self._content_layout.setDirection(QBoxLayout.Direction.LeftToRight)
        available_width = self._content_width()
        if hasattr(self, "_dashboard_scroll"):
            available_width -= self._dashboard_scroll.verticalScrollBar().sizeHint().width()
        target_width = max(1, min(available_width, HOME_CONTENT_RECOMMENDED_WIDTH))
        self._dashboard_shell.setFixedWidth(target_width)
        self._module_area.setFixedWidth(target_width)

    def _available_module_width(self) -> int:
        width = self._dashboard_shell.width() if hasattr(self, "_dashboard_shell") else 0
        return max(0, min(width or self._content_width(), HOME_CONTENT_RECOMMENDED_WIDTH))

    def _set_module_drag_handles_visible(self, visible: bool) -> None:
        for handle in self._module_drag_handles.values():
            if self._reduced_motion:
                self._stop_widget_animations(handle)
                handle.setGraphicsEffect(None)
                handle.setVisible(visible)
                continue
            if visible:
                self._animate_control_opacity(
                    handle,
                    start_opacity=0.0,
                    end_opacity=1.0,
                )
            else:
                self._animate_control_opacity(
                    handle,
                    start_opacity=1.0,
                    end_opacity=0.0,
                    hide_when_finished=True,
                )
        cursor = Qt.CursorShape.OpenHandCursor if visible else Qt.CursorShape.ArrowCursor
        for card in self._module_cards_by_id.values():
            card.setCursor(cursor)
            toggle = card.findChild(QPushButton, "HomeDetailsToggle")
            if toggle:
                toggle.setEnabled(not visible)

    def _animate_lock_button_feedback(self) -> None:
        if self._reduced_motion or not hasattr(self, "_lock_button"):
            return
        self._animate_control_opacity(
            self._lock_button,
            start_opacity=0.55,
            end_opacity=1.0,
        )

    def _animate_control_opacity(
        self,
        widget: QWidget,
        *,
        start_opacity: float,
        end_opacity: float,
        hide_when_finished: bool = False,
    ) -> None:
        self._stop_widget_animations(widget)
        widget.setVisible(True)
        effect = QGraphicsOpacityEffect(widget)
        effect.setOpacity(start_opacity)
        widget.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", widget)
        animation.setDuration(120)
        animation.setStartValue(start_opacity)
        animation.setEndValue(end_opacity)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup(
            watched: QWidget = widget,
            active_animation: QPropertyAnimation = animation,
        ) -> None:
            if hide_when_finished and self._layout_locked:
                watched.hide()
            watched.setGraphicsEffect(None)
            self._release_animation(active_animation)

        animation.finished.connect(cleanup)
        self._animations.append(animation)
        animation.start()

    def _is_module_resize_edge(self, widget: object, local_pos: QPoint) -> bool:
        return any(self._module_resize_edges(widget, local_pos))

    def _module_resize_edges(self, widget: object, local_pos: QPoint) -> tuple[bool, bool]:
        if self._layout_locked:
            return (False, False)
        if not bool(getattr(widget, "property", lambda _name: False)("module_drag_surface")):
            return (False, False)
        width = getattr(widget, "width", lambda: 0)()
        height = getattr(widget, "height", lambda: 0)()
        right = self._layout_units > 1 and local_pos.x() >= max(
            0,
            width - HOME_MODULE_RESIZE_MARGIN,
        )
        bottom = local_pos.y() >= max(0, height - HOME_MODULE_RESIZE_MARGIN)
        return (right, bottom)

    def _module_id_from_drag_widget(self, widget: object) -> str:
        module_id = getattr(widget, "property", lambda _name: "")("module_id")
        return str(module_id or "")

    def _set_dynamic_property(self, widget: QWidget | None, name: str, value: object) -> None:
        if widget is None:
            return
        if widget.property(name) == value:
            return
        widget.setProperty(name, value)
        style = widget.style()
        style.unpolish(widget)
        style.polish(widget)
        widget.update()

    def _set_module_dragging(self, module_id: str, dragging: bool) -> None:
        self._set_dynamic_property(self._module_cards_by_id.get(module_id), "dragging", dragging)

    def _set_module_resizing(self, module_id: str, resizing: bool) -> None:
        self._set_dynamic_property(self._module_cards_by_id.get(module_id), "resizing", resizing)

    def _set_module_drop_target(self, module_id: str) -> None:
        if module_id == self._module_drop_target_id:
            return
        if self._module_drop_target_id:
            self._set_dynamic_property(
                self._module_cards_by_id.get(self._module_drop_target_id),
                "drop_target",
                False,
            )
        self._module_drop_target_id = module_id
        if module_id:
            self._set_dynamic_property(
                self._module_cards_by_id.get(module_id),
                "drop_target",
                True,
            )

    def _global_pos_from_mouse_event(self, event: object) -> QPoint:
        global_position = getattr(event, "globalPosition", None)
        if global_position is not None:
            return global_position().toPoint()
        global_pos = getattr(event, "globalPos", None)
        if global_pos is not None:
            return global_pos()
        return QPoint()

    def _drop_index_for_global_pos(self, global_pos: QPoint) -> int | None:
        for index, module_id in enumerate(self._visible_modules):
            card = self._module_cards_by_id.get(module_id)
            if card is None or not card.isVisible():
                continue
            local_pos = card.mapFromGlobal(global_pos)
            if not card.rect().contains(local_pos):
                continue
            if self._layout_columns <= 1:
                after_target = local_pos.y() > card.height() // 2
            else:
                after_target = local_pos.x() > card.width() // 2
            return index + (1 if after_target else 0)
        return None

    def _module_grid_position(self, module_id: str) -> tuple[int, int]:
        item = self._module_layout.get(module_id)
        if item is None:
            return (0, 0)
        return (item["y"], item["x"])

    def _module_grid_position_tuple(self, module_id: str) -> tuple[int, int, int, int]:
        item = self._projected_module_layout.get(module_id) or self._module_layout.get(module_id)
        if item is None:
            return (0, 0, 1, 1)
        return (item["y"], item["x"], item["h"], item["w"])

    def _occupied_cells_from_grid(
        self,
        *,
        exclude_module_id: str = "",
    ) -> set[tuple[int, int]]:
        occupied: set[tuple[int, int]] = set()
        for module_id, item in self._module_layout.items():
            if module_id == exclude_module_id:
                continue
            occupied.update(
                (cell_row, cell_column)
                for cell_row in range(item["y"], item["y"] + item["h"])
                for cell_column in range(item["x"], item["x"] + item["w"])
            )
        return occupied

    def _module_id_for_drop_index(self, drop_index: int | None) -> str:
        if drop_index is None or not self._visible_modules:
            return ""
        clamped = max(0, min(drop_index, len(self._visible_modules) - 1))
        return self._visible_modules[clamped]

    def _move_module_to_index(self, module_id: str, target_index: int) -> bool:
        if module_id not in self._visible_modules:
            return False
        current_index = self._visible_modules.index(module_id)
        insert_index = max(0, min(len(self._visible_modules), int(target_index)))
        if insert_index > current_index:
            insert_index -= 1
        self._visible_modules.pop(current_index)
        insert_index = max(0, min(len(self._visible_modules), insert_index))
        if current_index == insert_index:
            self._visible_modules.insert(current_index, module_id)
            return False
        self._visible_modules.insert(insert_index, module_id)
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()
        return True

    def _set_module_position(self, module_id: str, column: int, row: int) -> bool:
        if module_id not in self._definitions:
            return False
        changed, next_layout = set_home_module_position(
            self._module_layout,
            module_id,
            column,
            row,
            self._visible_modules,
            self._layout_specs,
        )
        if not changed:
            return False
        self._module_layout = next_layout
        self._sync_legacy_layout_views()
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()
        return True

    def _module_unit_step(self) -> float:
        units = max(1, self._layout_units)
        width = max(1, self._module_area.width())
        total_gap = HOME_GRID_GAP * max(0, units - 1)
        unit_width = max(1.0, (width - total_gap) / units)
        return unit_width + HOME_GRID_GAP

    def _module_height_step(self) -> float:
        return float(HOME_MODULE_MIN_HEIGHT + HOME_GRID_GAP)

    def _resize_units_for_global_pos(self, global_pos: QPoint) -> tuple[int, int]:
        delta = global_pos - self._module_resize_start_global
        width_delta = 0
        height_delta = 0
        if self._module_resize_axis in {"w", "both"}:
            width_delta = int(round(delta.x() / self._module_unit_step()))
        if self._module_resize_axis in {"h", "both"}:
            height_delta = int(round(delta.y() / self._module_height_step()))
        max_width = max(1, self._layout_units)
        width = max(
            1,
            min(max_width, self._module_resize_start_width + width_delta),
        )
        height = max(
            1,
            min(3, self._module_resize_start_height + height_delta),
        )
        return (width, height)

    def _copy_module_spans(self) -> dict[str, dict[str, int]]:
        return {
            module_id: dict(layout)
            for module_id, layout in self._module_layout.items()
        }

    def _copy_module_positions(self) -> dict[str, dict[str, int]]:
        return {
            module_id: dict(layout)
            for module_id, layout in self._module_layout.items()
        }

    def _default_module_width(self, module_id: str) -> int:
        definition = self._definitions[module_id]
        return definition.layout_default_w

    def _default_module_height(self, module_id: str) -> int:
        return self._definitions[module_id].layout_default_h

    def _normalized_module_span(
        self,
        module_id: str,
        *,
        width: int | None = None,
        height: int | None = None,
        base: dict[str, int] | None = None,
    ) -> dict[str, int]:
        current = dict(base if base is not None else self._module_layout.get(module_id) or {})
        next_width = int(
            width if width is not None else current.get("w", self._default_module_width(module_id))
        )
        next_height = int(
            height if height is not None else current.get("h", self._default_module_height(module_id))
        )
        spec = self._layout_specs.get(module_id, HomeLayoutSpec(default_w=2))
        return {
            "w": max(spec.min_w, min(spec.max_w, HOME_GRID_UNITS, next_width)),
            "h": max(spec.min_h, min(spec.max_h, 3, next_height)),
        }

    def _layout_row_count(self) -> int:
        return max(
            HOME_GRID_MAX_ROWS,
            max(
                (item["y"] + item["h"] for item in self._module_layout.values()),
                default=0,
            ),
        )

    def _normalized_module_position(
        self,
        module_id: str,
        *,
        column: int | None = None,
        row: int | None = None,
        columns: int | None = None,
        base: dict[str, int] | None = None,
    ) -> dict[str, int]:
        current = dict(
            base if base is not None else self._module_layout.get(module_id) or {}
        )
        layout_columns = max(1, int(columns or self._layout_units or HOME_GRID_UNITS))
        definition = self._definitions[module_id]
        width_units = self._column_span(definition, layout_columns)
        next_column = int(column if column is not None else current.get("x", 0))
        next_row = int(row if row is not None else current.get("y", 0))
        return {
            "x": max(0, min(max(0, layout_columns - width_units), next_column)),
            "y": max(0, min(self._layout_row_count(), next_row)),
        }

    def _occupied_cells_for(
        self,
        module_id: str,
        *,
        column: int,
        row: int,
        columns: int,
    ) -> set[tuple[int, int]]:
        definition = self._definitions[module_id]
        width_units = self._column_span(definition, columns)
        height_units = self._module_height_units(definition)
        return {
            (cell_row, cell_column)
            for cell_row in range(row, row + height_units)
            for cell_column in range(column, column + width_units)
        }

    def _position_is_free(
        self,
        module_id: str,
        *,
        column: int,
        row: int,
        columns: int,
        occupied: set[tuple[int, int]],
    ) -> bool:
        return not (
            self._occupied_cells_for(
                module_id,
                column=column,
                row=row,
                columns=columns,
            )
            & occupied
        )

    def _nearest_free_module_position(
        self,
        module_id: str,
        *,
        target_column: int,
        target_row: int,
        columns: int,
        occupied: set[tuple[int, int]],
    ) -> dict[str, int]:
        normalized = self._normalized_module_position(
            module_id,
            column=target_column,
            row=target_row,
            columns=columns,
        )
        definition = self._definitions[module_id]
        width_units = self._column_span(definition, columns)
        max_column = max(0, columns - width_units)
        max_row = self._layout_row_count()
        best_position = normalized
        best_distance: int | None = None
        for row in range(max_row + 1):
            for column in range(max_column + 1):
                if not self._position_is_free(
                    module_id,
                    column=column,
                    row=row,
                    columns=columns,
                    occupied=occupied,
                ):
                    continue
                distance = abs(column - normalized["x"]) + abs(row - normalized["y"])
                if best_distance is None or distance < best_distance:
                    best_distance = distance
                    best_position = {"x": column, "y": row}
        return best_position

    def _set_module_span(
        self,
        module_id: str,
        *,
        width: int | None = None,
        height: int | None = None,
    ) -> bool:
        if module_id not in self._definitions:
            return False
        current = self._module_layout.get(module_id)
        changed, next_layout = resize_home_module(
            self._module_layout,
            module_id,
            int(width if width is not None else (current or {}).get("w", self._default_module_width(module_id))),
            int(height if height is not None else (current or {}).get("h", self._default_module_height(module_id))),
            self._visible_modules,
            self._layout_specs,
        )
        if not changed:
            return False
        self._module_layout = next_layout
        self._sync_legacy_layout_views()
        self._apply_responsive_layout(force=True, animate=True)
        self._emit_settings_changed()
        return True

    def _apply_module_resize_preview(self, width: int, height: int) -> None:
        source_id = self._module_resize_source_id
        if not source_id or source_id not in self._definitions:
            return
        changed, next_layout = resize_home_module(
            self._module_layout,
            source_id,
            width,
            height,
            self._visible_modules,
            self._layout_specs,
        )
        if not changed:
            return
        self._module_layout = next_layout
        self._sync_legacy_layout_views()
        self._apply_responsive_layout(force=True, animate=True)
        self._set_module_resizing(source_id, True)

    def _finish_module_resize(
        self,
        *,
        commit: bool,
        global_pos: QPoint | None = None,
    ) -> None:
        source_id = self._module_resize_source_id
        if not source_id:
            return
        next_width, next_height = (
            self._resize_units_for_global_pos(global_pos)
            if commit and global_pos is not None
            else (self._module_resize_start_width, self._module_resize_start_height)
        )
        original_spans = {
            module_id: dict(layout)
            for module_id, layout in self._module_resize_original_spans.items()
        }
        preview_changed = self._module_layout != original_spans
        self.releaseMouse()
        self._set_module_resizing(source_id, False)
        self._module_resize_source_id = ""
        self._module_resize_started = False
        self._module_resize_axis = ""
        self._module_resize_original_spans = {}
        if preview_changed:
            self._module_layout = original_spans
            self._sync_legacy_layout_views()
        if source_id and commit:
            changed = self._set_module_span(source_id, width=next_width, height=next_height)
            if not changed and preview_changed:
                self._apply_responsive_layout(force=True, animate=True)
        elif preview_changed:
            self._apply_responsive_layout(force=True, animate=True)

    def _update_module_resize_for_global_pos(self, global_pos: QPoint) -> None:
        if not self._module_resize_source_id or self._layout_locked:
            return
        if (global_pos - self._module_resize_start_global).manhattanLength() >= 6:
            self._module_resize_started = True
        if not self._module_resize_started:
            return
        next_width, next_height = self._resize_units_for_global_pos(global_pos)
        if (
            next_width == self._module_resize_preview_width
            and next_height == self._module_resize_preview_height
        ):
            return
        self._module_resize_preview_width = next_width
        self._module_resize_preview_height = next_height
        self._apply_module_resize_preview(next_width, next_height)

    def _finish_module_drag(self, *, commit: bool, global_pos: QPoint | None = None) -> None:
        source_id = self._module_drag_source_id
        if not source_id:
            return
        next_position = (
            self._drag_position_for_global_pos(global_pos)
            if commit and global_pos is not None
            else {
                "x": self._module_drag_start_column,
                "y": self._module_drag_start_row,
            }
        )
        original_positions = {
            module_id: dict(position)
            for module_id, position in self._module_drag_original_positions.items()
        }
        if source_id and commit:
            self._apply_module_drag_preview(next_position)
        preview_changed = self._module_layout != original_positions
        self._drag_outline.hide()
        self.unsetCursor()
        self.releaseMouse()
        self._set_module_dragging(source_id, False)
        self._set_module_drop_target("")
        self._module_drag_source_id = ""
        self._module_drag_started = False
        self._module_drag_original_positions = {}
        self._last_drag_target = None
        if commit:
            if preview_changed:
                self._sync_legacy_layout_views()
                self._emit_settings_changed()
            return
        if preview_changed:
            self._module_layout = original_positions
            self._sync_legacy_layout_views()
            self._apply_responsive_layout(force=True, animate=True)

    def _drag_position_for_global_pos(self, global_pos: QPoint) -> dict[str, int]:
        source_id = self._module_drag_source_id
        if not source_id:
            return {
                "x": self._module_drag_start_column,
                "y": self._module_drag_start_row,
            }
        delta = global_pos - self._module_drag_start_global
        column_delta = int(round(delta.x() / self._module_unit_step()))
        row_delta = int(round(delta.y() / self._module_height_step()))
        target_column = self._module_drag_start_column + column_delta
        target_row = self._module_drag_start_row + row_delta
        item = self._projected_module_layout[source_id]
        rows = max(cell["y"] + cell["h"] for cell in self._projected_module_layout.values())
        return {
            "x": max(0, min(self._layout_columns - item["w"], target_column)),
            "y": max(0, min(max(self._layout_row_count(), rows), target_row)),
        }

    def _layout_for_drag_target(self, source: str, position: dict[str, int]) -> HomeModuleLayout | None:
        # A move in a projected grid must leave every neighbour in its displayed cell.
        original = self._module_drag_original_positions
        if (position["x"], position["y"]) == (self._module_drag_start_column, self._module_drag_start_row):
            return original
        current = self._projected_module_layout
        expected = {**current, source: {**current[source], **position}}
        width = original[source]["w"]
        preferred = original[source]["x"] + position["x"] - self._module_drag_start_column
        columns = sorted(range(HOME_GRID_UNITS - width + 1), key=lambda col: abs(col - preferred))
        for column in columns:
            if min(column, self._layout_columns - current[source]["w"]) != position["x"]:
                continue
            changed, candidate = set_home_module_position(
                original, source, column, position["y"], self._visible_modules, self._layout_specs,
            )
            if changed and project_home_module_layout(
                candidate, self._visible_modules, self._layout_specs, columns=self._layout_columns,
            ) == expected:
                return candidate
        return None

    def _apply_module_drag_preview(self, position: dict[str, int]) -> None:
        source_id = self._module_drag_source_id
        target = (position["x"], position["y"])
        if not source_id or target == self._last_drag_target:
            return
        self._last_drag_target = target
        next_layout = self._layout_for_drag_target(source_id, position)
        if next_layout is not None and self._module_layout != next_layout:
            self._module_layout = next_layout
            self._sync_legacy_layout_views()
            self._apply_responsive_layout(force=True, animate=True)
        cursor = Qt.CursorShape.ForbiddenCursor if next_layout is None else Qt.CursorShape.ClosedHandCursor
        self.setCursor(cursor)
        if QWidget.mouseGrabber() is self:
            self.grabMouse(cursor)
        row, column, height, width = self._module_grid_position_tuple(source_id)
        self._drag_outline.setGeometry(self._module_rect_for_grid(
            row=row, column=column, row_span=height, column_span=width, columns=self._layout_columns,
        ))
        self._drag_outline.show()
        self._drag_outline.raise_()

    def _update_module_drag_for_global_pos(self, global_pos: QPoint) -> None:
        if not self._module_drag_source_id or self._layout_locked:
            return
        if (global_pos - self._module_drag_start_global).manhattanLength() >= 6:
            self._module_drag_started = True
        if self._module_drag_started:
            self._apply_module_drag_preview(
                self._drag_position_for_global_pos(global_pos)
            )

    def eventFilter(self, watched: object, event: object) -> bool:  # type: ignore[override]
        if not hasattr(self, "_layout_locked"):
            return False
        event_type = event.type()
        is_drag_handle = bool(getattr(watched, "property", lambda _name: False)("module_drag_handle"))
        is_drag_surface = bool(
            getattr(watched, "property", lambda _name: False)("module_drag_surface")
        )
        module_id = self._module_id_from_drag_widget(watched)
        local_pos = (
            event.position().toPoint()
            if hasattr(event, "position")
            else QPoint()
        )
        if (
            event_type == QEvent.Type.ContextMenu
            and is_drag_surface
            and module_id in self._visible_modules
        ):
            global_pos = (
                event.globalPos()
                if hasattr(event, "globalPos")
                else self._global_pos_from_mouse_event(event)
            )
            self._show_module_context_menu(module_id, global_pos)
            event.accept()
            return True
        if (
            event_type == QEvent.Type.MouseMove
            and is_drag_surface
            and not self._module_drag_source_id
            and not self._module_resize_source_id
        ):
            widget = watched if isinstance(watched, QWidget) else None
            if widget is not None:
                right_edge, bottom_edge = self._module_resize_edges(widget, local_pos)
                cursor = (
                    Qt.CursorShape.SizeFDiagCursor
                    if right_edge and bottom_edge
                    else Qt.CursorShape.SizeHorCursor
                    if right_edge
                    else Qt.CursorShape.SizeVerCursor
                    if bottom_edge
                    else (
                        Qt.CursorShape.OpenHandCursor
                        if not self._layout_locked
                        else Qt.CursorShape.ArrowCursor
                    )
                )
                widget.setCursor(cursor)
            return False

        resize_right, resize_bottom = self._module_resize_edges(watched, local_pos)
        if (
            event_type == QEvent.Type.MouseButtonPress
            and is_drag_surface
            and (resize_right or resize_bottom)
            and not self._layout_locked
            and event.button() == Qt.MouseButton.LeftButton
            and module_id in self._visible_modules
        ):
            self._module_resize_source_id = module_id
            self._module_resize_started = False
            self._module_resize_start_global = self._global_pos_from_mouse_event(event)
            self._module_resize_start_width = self._column_span(
                self._definitions[module_id],
                max(1, self._layout_units),
            )
            self._module_resize_start_height = self._module_height_units(
                self._definitions[module_id]
            )
            self._module_resize_preview_width = self._module_resize_start_width
            self._module_resize_preview_height = self._module_resize_start_height
            self._module_resize_axis = (
                "both" if resize_right and resize_bottom else "w" if resize_right else "h"
            )
            self._module_resize_original_spans = self._copy_module_spans()
            self._set_module_resizing(module_id, True)
            self.grabMouse()
            event.accept()
            return True

        if (
            event_type == QEvent.Type.MouseButtonPress
            and (is_drag_handle or is_drag_surface)
            and not self._layout_locked
            and event.button() == Qt.MouseButton.LeftButton
            and module_id in self._visible_modules
        ):
            self._module_drag_source_id = module_id
            self._module_drag_started = False
            self._module_drag_start_global = self._global_pos_from_mouse_event(event)
            start = self._projected_module_layout[module_id]
            self._module_drag_start_row = start["y"]
            self._module_drag_start_column = start["x"]
            self._module_drag_original_positions = self._copy_module_positions()
            self.setFocus()
            self._set_module_dragging(module_id, True)
            self.grabMouse()
            event.accept()
            return True

        if (
            event_type == QEvent.Type.MouseMove
            and self._module_resize_source_id
            and not self._layout_locked
        ):
            global_pos = self._global_pos_from_mouse_event(event)
            self._update_module_resize_for_global_pos(global_pos)
            event.accept()
            return True

        if (
            event_type == QEvent.Type.MouseMove
            and self._module_drag_source_id
            and not self._layout_locked
        ):
            global_pos = self._global_pos_from_mouse_event(event)
            self._update_module_drag_for_global_pos(global_pos)
            event.accept()
            return True

        if (
            event_type == QEvent.Type.MouseButtonRelease
            and self._module_resize_source_id
            and event.button() == Qt.MouseButton.LeftButton
        ):
            global_pos = self._global_pos_from_mouse_event(event)
            self._finish_module_resize(
                commit=self._module_resize_started,
                global_pos=global_pos,
            )
            event.accept()
            return True

        if (
            event_type == QEvent.Type.MouseButtonRelease
            and self._module_drag_source_id
            and event.button() == Qt.MouseButton.LeftButton
        ):
            global_pos = self._global_pos_from_mouse_event(event)
            self._finish_module_drag(commit=self._module_drag_started, global_pos=global_pos)
            event.accept()
            return True

        return super().eventFilter(watched, event)

    def mouseMoveEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if self._module_resize_source_id:
            self._update_module_resize_for_global_pos(self._global_pos_from_mouse_event(event))
            event.accept()
            return
        if self._module_drag_source_id:
            self._update_module_drag_for_global_pos(self._global_pos_from_mouse_event(event))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if (
            self._module_resize_source_id
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._finish_module_resize(
                commit=self._module_resize_started,
                global_pos=self._global_pos_from_mouse_event(event),
            )
            event.accept()
            return
        if (
            self._module_drag_source_id
            and event.button() == Qt.MouseButton.LeftButton
        ):
            self._finish_module_drag(
                commit=self._module_drag_started,
                global_pos=self._global_pos_from_mouse_event(event),
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _emit_settings_changed(self) -> None:
        settings = dict(self._settings)
        settings["modules"] = list(self._visible_modules)
        valid_layout = {
            module_id: dict(layout)
            for module_id, layout in self._module_layout.items()
            if module_id in self._definitions
        }
        if valid_layout:
            settings["module_layout"] = valid_layout
        else:
            settings.pop("module_layout", None)
        settings.pop("module_spans", None)
        settings.pop("module_positions", None)
        settings.setdefault("module_settings", {})
        appearance = self._module_appearance_map()
        if appearance:
            settings[MODULE_APPEARANCE_KEY] = appearance
        else:
            settings.pop(MODULE_APPEARANCE_KEY, None)
        settings["reduced_motion"] = self._reduced_motion
        settings["layout_locked"] = self._layout_locked
        self._settings = settings
        self.settings_changed.emit(dict(settings))

    def _columns_for_width(self, width: int) -> int:
        if width >= 1000:
            return 8
        if width >= 700:
            return 4
        return 1

    def _dashboard_mode_for_columns(self, columns: int) -> str:
        if columns >= 8:
            return "wide"
        if columns >= 4:
            return "medium"
        return "compact"

    def _apply_responsive_layout(
        self,
        *,
        force: bool = False,
        animate: bool = False,
    ) -> None:
        self._sync_content_layout()
        columns = self._columns_for_width(self._available_module_width())
        compact = columns == 1
        mode = self._dashboard_mode_for_columns(columns)
        if (
            not force
            and columns == self._layout_columns
            and columns == self._layout_units
            and compact == self._compact_modules
            and mode == self._dashboard_mode
        ):
            return
        self._layout_columns = columns
        self._layout_units = columns
        self._compact_modules = compact
        self._dashboard_mode = mode
        self.setProperty("layout_columns", columns)
        self.setProperty("layout_units", columns)
        self.setProperty("dashboard_mode", mode)
        self.setProperty("compact_modules", compact)
        should_animate = animate and bool(self._module_widgets)
        self._rebuild_module_grid(columns, compact, animate=should_animate)

    def _module_placements(
        self,
        columns: int,
    ) -> list[tuple[str, DashboardModuleDefinition, int, int, int, int]]:
        placements: list[tuple[str, DashboardModuleDefinition, int, int, int, int]] = []
        self._projected_module_layout = project_home_module_layout(
            self._module_layout,
            self._visible_modules,
            self._layout_specs,
            columns=columns,
        )
        for module_id in self._visible_modules:
            definition = self._definitions.get(module_id)
            if definition is None:
                continue
            item = self._projected_module_layout.get(module_id)
            if item is None:
                continue
            placements.append(
                (
                    module_id,
                    definition,
                    int(item["y"]),
                    int(item["x"]),
                    int(item["h"]),
                    int(item["w"]),
                )
            )
        return placements

    def _rebuild_module_grid(
        self,
        columns: int,
        compact: bool,
        *,
        animate: bool = False,
    ) -> None:
        placements = self._module_placements(columns)
        active_ids = {module_id for module_id, *_rest in placements}
        for module_id, widget in list(self._module_cards_by_id.items()):
            if module_id in active_ids:
                continue
            self._stop_widget_animations(widget)
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
            self._module_cards_by_id.pop(module_id, None)
            self._module_drag_handles.pop(module_id, None)
            self._module_render_modes.pop(module_id, None)
            self._module_presentations.pop(module_id, None)
        self._module_widgets.clear()
        self._module_drop_target_id = ""

        max_row_end = 0
        targets: dict[str, QRect] = {}
        scroll_offsets: dict[str, int] = {}
        extra_height = 0
        expand_bottom = 0
        for module_id, definition, row, column, row_span, span in placements:
            presentation = home_module_presentation(module_id, span, row_span)
            render_mode = self._render_mode_for(definition, presentation)
            widget = self._module_cards_by_id.get(module_id)
            old_offset = 0
            if (
                widget is None
                or self._module_render_modes.get(module_id) != render_mode
                or self._module_presentations.get(module_id) != presentation
                or widget.property("home_width_units") != span
                or widget.property("home_height_units") != row_span
            ):
                old_geometry = widget.geometry() if widget is not None else QRect()
                old_scroll = widget.findChild(QScrollArea, "HomeExpandedScroll") if widget else None
                old_offset = old_scroll.verticalScrollBar().value() if old_scroll else 0
                if widget is not None:
                    self._stop_widget_animations(widget)
                    widget.hide()
                    widget.setParent(None)
                    widget.deleteLater()
                widget = self._create_module_widget(
                    definition,
                    compact=compact,
                    render_mode=render_mode,
                    presentation=presentation,
                )
                widget.setParent(self._module_area)
                if old_geometry.isValid():
                    widget.setMaximumHeight(16777215)
                    widget.setGeometry(old_geometry)
                widget.setProperty("home_width_units", span)
                widget.setProperty("home_height_units", row_span)
                self._module_cards_by_id[module_id] = widget
                self._module_render_modes[module_id] = render_mode
                self._module_presentations[module_id] = presentation
            widget.show()
            target_geometry = self._module_rect_for_grid(
                row=row,
                column=column,
                row_span=row_span,
                column_span=span,
                columns=columns,
            )
            widget.setProperty("height_units", row_span)
            targets[module_id] = target_geometry
            if module_id == self._expanded_module:
                scroll = widget.findChild(QScrollArea, "HomeExpandedScroll")
                base = target_geometry.height()
                frame_height = widget.layout().sizeHint().height() - scroll.sizeHint().height()
                natural = max(base + HOME_INLINE_BUTTON_HEIGHT, scroll.widget().sizeHint().height() + frame_height)
                limit = self._dashboard_scroll.viewport().height() * 2 // 3
                extra_height = max(0, min(natural, limit) - base)
                expand_bottom = target_geometry.y() + base
                if old_offset:
                    scroll_offsets[module_id] = old_offset
            self._module_widgets.append(widget)
            max_row_end = max(max_row_end, row + row_span)
            if module_id == self._module_drag_source_id:
                self._set_module_dragging(module_id, True)
            if module_id == self._module_resize_source_id:
                self._set_module_resizing(module_id, True)
        for module_id, target in targets.items():
            widget = self._module_cards_by_id[module_id]
            toggle = widget.findChild(QPushButton, "HomeDetailsToggle")
            if toggle and toggle.property("detail_count"):
                full_text = toggle.toolTip()
                toggle.setText(f"+{toggle.property('detail_count')}" if target.width() < 200 else full_text)
            if module_id == self._expanded_module:
                target.setHeight(target.height() + extra_height)
            elif extra_height and target.y() >= expand_bottom:
                target.translate(0, extra_height)
            if animate and not self._reduced_motion and widget.height() != target.height():
                widget.setMinimumHeight(min(widget.height(), target.height()))
                widget.setMaximumHeight(max(widget.height(), target.height()))
            else:
                widget.setFixedHeight(target.height())
            self._set_module_geometry(widget, target, animate=animate)
            if module_id in scroll_offsets:
                widget.layout().activate()
                scroll = widget.findChild(QScrollArea, "HomeExpandedScroll")
                scroll.verticalScrollBar().setValue(scroll_offsets[module_id])
        total_height = extra_height + (
            max_row_end * HOME_MODULE_MIN_HEIGHT
            + max(0, max_row_end - 1) * HOME_GRID_GAP
        )
        self._module_area.setFixedHeight(total_height)
        if self._module_area.width() <= 0 or self._module_area.height() <= 0:
            self._module_area.resize(
                self._available_module_width() or HOME_CONTENT_RECOMMENDED_WIDTH,
                total_height,
            )
        self._dashboard_layout.activate()
        self._dashboard_shell.setMinimumHeight(self._dashboard_layout.sizeHint().height())

    def update_runtime_settings(self, settings: dict[str, object]) -> None:
        """Apply data shared with active Home modules without resetting their layout."""
        runtime_keys = (
            "program_usage_items",
            "program_usage_status",
            "program_usage_window_days",
            "program_usage_pinned_paths",
            "program_usage_excluded_paths",
        )
        refresh = set()
        if any(
            get_module_setting(self._settings, "recent", key)
            != get_module_setting(settings, "recent", key)
            for key in runtime_keys
        ):
            refresh.add("recent")
        for key in runtime_keys:
            if has_module_setting(settings, "recent", key):
                set_module_setting(
                    self._settings,
                    "recent",
                    key,
                    get_module_setting(settings, "recent", key),
                )
            else:
                modules = self._settings.get("module_settings")
                if isinstance(modules, dict) and isinstance(modules.get("recent"), dict):
                    payload = dict(modules["recent"])
                    payload.pop(key, None)
                    updated = dict(modules)
                    updated["recent"] = payload
                    self._settings["module_settings"] = updated

        self._reduced_motion = bool(settings.get("reduced_motion", self._reduced_motion))
        self.setProperty("reduced_motion", self._reduced_motion)
        for module_id, key in (("calendar", "selected_date"), ("schedule", "reminders"),
                               ("bookmarks", "bookmarks"), ("weather", "weather")):
            if not has_module_setting(settings, module_id, key):
                continue
            value = get_module_setting(settings, module_id, key)
            if get_module_setting(self._settings, module_id, key) != value:
                self._set_module_setting(module_id, key, value)
                refresh.add(module_id)
        if "weather" in refresh:
            self._update_clock()
        for module_id in refresh - {"calendar", "schedule"}:
            self._module_render_modes.pop(module_id, None)
        if refresh & {"calendar", "schedule"}:
            self._refresh_schedule()
        elif refresh:
            self._apply_responsive_layout(force=True)

    def _refresh_program_usage_card(self) -> None:
        self._refresh_cards("recent")

    def _refresh_cards(self, *module_ids: str, animate: bool = False) -> None:
        for module_id in module_ids:
            self._module_render_modes.pop(module_id, None)
        self._apply_responsive_layout(force=True, animate=animate)

    def _set_expanded_module(self, module_id: str) -> None:
        previous = self._expanded_module
        self._expanded_module = module_id
        self._refresh_cards(previous, module_id, animate=True)
        card = self._module_cards_by_id.get(module_id or previous)
        if card:
            toggle = card.findChild(QPushButton, "HomeDetailsToggle")
            if toggle and not toggle.isHidden():
                toggle.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                card.setFocus(Qt.FocusReason.OtherFocusReason)

    def _module_rect_for_grid(
        self,
        *,
        row: int,
        column: int,
        row_span: int,
        column_span: int,
        columns: int,
    ) -> QRect:
        available_width = max(1, self._module_area.width() or self._available_module_width())
        total_gap = HOME_GRID_GAP * max(0, columns - 1)
        unit_width = max(1, int((available_width - total_gap) / max(1, columns)))
        x = column * (unit_width + HOME_GRID_GAP)
        y = row * (HOME_MODULE_MIN_HEIGHT + HOME_GRID_GAP)
        width = column_span * unit_width + max(0, column_span - 1) * HOME_GRID_GAP
        height = row_span * HOME_MODULE_MIN_HEIGHT + max(0, row_span - 1) * HOME_GRID_GAP
        return QRect(x, y, width, height)

    def _set_module_geometry(
        self,
        widget: QWidget,
        target_geometry: QRect,
        *,
        animate: bool,
    ) -> None:
        if self._reduced_motion or not animate or widget.geometry().isNull():
            self._stop_widget_animations(widget)
            widget.setGeometry(target_geometry)
            return
        if widget.geometry() == target_geometry:
            self._stop_widget_animations(widget)
            return
        self._stop_widget_animations(widget)
        animation = QPropertyAnimation(widget, b"geometry", widget)
        animation.setDuration(120)
        animation.setStartValue(widget.geometry())
        animation.setEndValue(target_geometry)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def cleanup(active_animation: QPropertyAnimation = animation) -> None:
            widget.setFixedHeight(target_geometry.height())
            self._release_animation(active_animation)

        animation.finished.connect(cleanup)
        self._animations.append(animation)
        animation.start()

    def _release_animation(
        self,
        animation: QPropertyAnimation,
        *,
        stop: bool = False,
    ) -> None:
        if animation in self._animations:
            self._animations.remove(animation)
        if stop:
            animation.stop()
        animation.deleteLater()

    def _stop_widget_animations(self, widget: QWidget) -> None:
        for animation in list(self._animations):
            if animation.parent() is widget:
                self._release_animation(animation, stop=True)

    def _column_span(self, definition: DashboardModuleDefinition, columns: int) -> int:
        if columns <= 1:
            return 1
        configured = self._module_layout.get(definition.id) or {}
        preferred_units = int(
            configured.get(
                "w",
                definition.layout_default_w,
            )
        )
        return max(1, min(columns, preferred_units))

    def _module_height_units(self, definition: DashboardModuleDefinition) -> int:
        configured = self._module_layout.get(definition.id) or {}
        default_height = definition.layout_default_h
        return max(1, min(3, int(configured.get("h", default_height))))

    def _render_mode_for(
        self,
        definition: DashboardModuleDefinition,
        presentation: HomePresentationMode,
    ) -> DashboardModuleRenderMode:
        if presentation in {"strip", "compact"}:
            return "compact"
        if presentation == "expanded":
            return "wide"
        return "normal"

    def _create_module_widget(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        if definition.id in {"world_time", "ai_usage"}:
            card, layout = self._new_module_card(definition, render_mode=render_mode, presentation=presentation)
            if definition.id == "world_time":
                body = WorldTimeWidget(self._module_dict("world_time").get("cities"), card)
                body.cities_changed.connect(self._save_world_cities)
            else:
                body = AiUsageWidget(card)
            layout.addWidget(body)
            return card
        if definition.id == "recent":
            return self._build_recent_module(
                definition,
                compact=compact,
                render_mode=render_mode,
                presentation=presentation,
            )
        if definition.id == "schedule":
            return self._build_schedule_module(
                definition,
                compact=compact,
                render_mode=render_mode,
                presentation=presentation,
            )
        if definition.id == "bookmarks":
            return self._build_bookmarks_module(
                definition,
                compact=compact,
                render_mode=render_mode,
                presentation=presentation,
            )
        if definition.id == "calendar":
            return self._build_calendar_module(
                definition,
                compact=compact,
                render_mode=render_mode,
                presentation=presentation,
            )
        if definition.id == "weather":
            return self._build_weather_module(
                definition,
                compact=compact,
                render_mode=render_mode,
                presentation=presentation,
            )
        widget = definition.create_widget(
            self._settings,
            compact=compact,
            render_mode=render_mode,
        )
        widget.setProperty("presentation", presentation)
        widget.setProperty("visual_priority", "secondary")
        return widget

    def _save_world_cities(self, cities: list[str]) -> None:
        self._set_module_setting("world_time", "cities", cities)
        self._emit_settings_changed()

    def _new_module_card(
        self,
        definition: DashboardModuleDefinition,
        *,
        render_mode: DashboardModuleRenderMode,
        compact_empty: bool = False,
        compact_card: bool = False,
        title_text: str | None = None,
        presentation: HomePresentationMode = "regular",
    ) -> tuple[QFrame, QVBoxLayout]:
        parts = create_home_module_card(
            self,
            module_id=definition.id,
            display_name=definition.display_name,
            title_text=title_text,
            render_mode=render_mode,
            presentation=presentation,
            compact_empty=compact_empty,
            compact_card=compact_card,
            layout_locked=self._layout_locked,
            event_filter=self,
            visual_priority="primary" if definition.id == "schedule" else "secondary",
            density=self._module_density(definition.id),
        )
        self._apply_card_appearance(parts.card, definition.id)
        self._module_drag_handles[definition.id] = parts.drag_handle
        if definition.id == self._expanded_module:
            self._add_details_toggle(parts.card, definition.id, "收起")
            scroll = QScrollArea(parts.card)
            scroll.setObjectName("HomeExpandedScroll")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setStyleSheet("QScrollArea#HomeExpandedScroll {background: transparent; border: 0;}")
            scroll.viewport().setAutoFillBackground(False)
            body = QWidget()
            body_layout = QVBoxLayout(body)
            body_layout.setContentsMargins(0, 0, 0, 0)
            body_layout.setSpacing(6)
            body_layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
            scroll.setWidget(body)
            body.setAutoFillBackground(False)
            parts.layout.addWidget(scroll, 1)
            return parts.card, body_layout
        return parts.card, parts.layout

    def _add_details_toggle(self, card: QWidget, module_id: str, text: str, hidden_count: int = 0) -> None:
        button = self._inline_button(text, card)
        button.setObjectName("HomeDetailsToggle")
        button.setAccessibleName(f"{self._definitions[module_id].display_name}，{text}")
        button.setToolTip(text)
        button.setProperty("detail_count", hidden_count)
        button.setEnabled(self._layout_locked)
        button.clicked.connect(lambda: self._set_expanded_module(
            "" if self._expanded_module == module_id else module_id
        ))
        card.layout().itemAt(0).layout().insertWidget(1, button)

    def _build_recent_module(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        excluded_paths = {
            self._program_usage_path_key(path)
            for path in self._list_setting("program_usage_excluded_paths")
        }
        pinned_paths = {
            self._program_usage_path_key(path)
            for path in self._list_setting("program_usage_pinned_paths")
        }
        programs: list[tuple[dict[str, object], str, str, int]] = []
        for payload in self._list_setting("program_usage_items")[:8]:
            if not isinstance(payload, dict):
                continue
            path = str(payload.get("path") or "").strip()
            name = str(payload.get("name") or Path(path).stem).strip()
            try:
                launch_count = int(payload.get("launch_count") or 0)
            except (TypeError, ValueError):
                continue
            if (
                not name
                or Path(path).suffix.casefold() != ".exe"
                or launch_count < 1
                or self._program_usage_path_key(path) in excluded_paths
            ):
                continue
            programs.append((payload, name, path, launch_count))

        card, layout = self._new_module_card(
            definition,
            render_mode=render_mode,
            compact_empty=not programs,
            presentation=presentation,
        )
        window_days = normalize_program_usage_window(
            get_module_setting(self._settings, "recent", "program_usage_window_days", default=7)
        )
        if presentation != "strip":
            period_row = QHBoxLayout()
            period_label = QLabel(f"统计：近 {window_days} 天启动次数", card)
            period_label.setProperty("class", "HomeMuted")
            period_label.setSizePolicy(
                QSizePolicy.Policy.Preferred,
                QSizePolicy.Policy.Fixed,
            )
            period_row.addWidget(
                period_label,
                1,
                Qt.AlignmentFlag.AlignBottom,
            )
            for days in (7, 30):
                period_button = self._inline_button(f"{days} 天", card)
                period_button.setObjectName(f"HomeProgramUsageWindow-{days}")
                period_button.setCheckable(True)
                period_button.setChecked(days == window_days)
                period_button.setProperty(
                    "class",
                    "HomeInlineButton HomeSegmentButton",
                )
                period_button.clicked.connect(
                    lambda _checked=False, selected_days=days: self._set_program_usage_window(
                        selected_days
                    )
                )
                period_row.addWidget(period_button)
            layout.addLayout(period_row)
        if not programs:
            status = str(get_module_setting(self._settings, "recent", "program_usage_status") or "inactive")
            if status == "unavailable":
                message = "暂时无法统计 Windows 程序启动次数。"
            elif status == "starting":
                message = "正在启动程序使用统计…"
            elif status == "active":
                message = "尚未积累启动记录。使用几天后会形成排名。"
            else:
                message = "程序使用统计将在应用运行后开始。"
            self._add_body_label(layout, message, muted=True)
            layout.addStretch(1)
            return card

        width_units = int(
            self._projected_module_layout.get(definition.id, {}).get(
                "w",
                definition.layout_default_w,
            )
        )
        height_units = int(
            self._projected_module_layout.get(definition.id, {}).get(
                "h",
                definition.layout_default_h,
            )
        )
        capacity = program_usage_capacity(
            width_units,
            height_units,
            presentation,
            total_count=len(programs),
        )
        visible_programs = programs if self._expanded_module == definition.id else programs[: capacity.visible_items]
        icon_size = 36 if presentation == "strip" else 48
        button_height = 58 if presentation == "strip" else 82
        grid = _HomeProgramUsageIconGrid(card)
        grid.set_layout_metrics(columns=capacity.columns, row_height=button_height)
        buttons: list[QToolButton] = []
        for index, (_payload, name, path, launch_count) in enumerate(visible_programs):
            button = QToolButton(grid)
            button.setObjectName(f"HomeProgramUsageOpen-{index}")
            button.setProperty("class", "HomeProgramUsageIconButton")
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(self._item_visual_provider.icon_for(Path(path), icon_size))
            button.setIconSize(QSize(icon_size, icon_size))
            button.setText(self._program_usage_button_text(name, launch_count))
            button.setAutoRaise(True)
            button.setFixedHeight(button_height)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setToolTip(
                f"{name}\n第 {index + 1} 名 · 近 {window_days} 天启动 {launch_count} 次\n{path}"
            )
            button.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
            open_action = QAction("打开", button)
            open_action.triggered.connect(
                lambda _checked=False, item_path=path: self.item_open_requested.emit(
                    item_path
                )
            )
            pin_action = QAction(
                "取消置顶"
                if self._program_usage_path_key(path) in pinned_paths
                else "置顶",
                button,
            )
            pin_action.triggered.connect(
                lambda _checked=False, item_path=path: self._toggle_program_usage_pin(
                    item_path
                )
            )
            exclude_action = QAction("从统计中排除", button)
            exclude_action.triggered.connect(
                lambda _checked=False, item_path=path: self._exclude_program_usage_path(
                    item_path
                )
            )
            button.addActions([open_action, pin_action, exclude_action])
            button.clicked.connect(
                lambda _checked=False, item_path=path: self.item_open_requested.emit(item_path)
            )
            buttons.append(button)
        grid.set_buttons(buttons, total_count=len(programs))
        if capacity.hidden_items and self._expanded_module != definition.id:
            self._add_details_toggle(card, definition.id, f"另有 {capacity.hidden_items} 个", capacity.hidden_items)
        layout.addWidget(grid)
        layout.addStretch(1)
        return card

    def _program_usage_button_text(self, name: str, launch_count: int) -> str:
        value = name.strip()
        if Path(value).suffix.casefold() == ".exe":
            value = Path(value).stem
        if len(value) > 11:
            value = value[:10].rstrip() + "…"
        return f"{value}\n{launch_count} 次"

    @staticmethod
    def _program_usage_path_key(path: object) -> str:
        return os.path.normcase(os.path.normpath(str(path))).casefold()

    def _set_program_usage_window(self, days: int) -> None:
        normalized = normalize_program_usage_window(days)
        if get_module_setting(self._settings, "recent", "program_usage_window_days") == normalized:
            return
        self._set_recent_setting("program_usage_window_days", normalized)
        self._refresh_program_usage_card()
        self._emit_settings_changed()

    def _toggle_program_usage_pin(self, path: str) -> None:
        paths = [str(value) for value in self._list_setting("program_usage_pinned_paths")]
        key = self._program_usage_path_key(path)
        existing = next(
            (value for value in paths if self._program_usage_path_key(value) == key),
            None,
        )
        if existing is None:
            paths.append(path)
        else:
            paths.remove(existing)
        self._set_recent_setting("program_usage_pinned_paths", paths)
        self._refresh_program_usage_card()
        self._emit_settings_changed()

    def _exclude_program_usage_path(self, path: str) -> None:
        excluded = [
            str(value) for value in self._list_setting("program_usage_excluded_paths")
        ]
        key = self._program_usage_path_key(path)
        if all(self._program_usage_path_key(value) != key for value in excluded):
            excluded.append(path)
        self._set_recent_setting("program_usage_excluded_paths", excluded)
        self._set_recent_setting(
            "program_usage_pinned_paths",
            [
                str(value)
                for value in self._list_setting("program_usage_pinned_paths")
                if self._program_usage_path_key(value) != key
            ],
        )
        self._refresh_program_usage_card()
        self._emit_settings_changed()

    def _build_schedule_module(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        selected = self._selected_date()
        today = date.today()
        events, tasks = split_schedule_for_date(
            self._schedule_entries(),
            selected.isoformat(),
            now=datetime.now(),
        )
        pending_tasks = [entry for entry in tasks if not bool(entry.get("done"))]
        expanded = self._expanded_module == definition.id
        display_tasks = tasks if presentation == "expanded" or expanded else pending_tasks
        has_undo = bool(
            self._schedule_undo_entry
            and self._schedule_undo_entry.get("date") == selected.isoformat()
        )
        if has_undo and self._schedule_undo_entry is not None:
            undo_entry_id = self._schedule_undo_entry.get("id")
            display_tasks = [
                entry for entry in display_tasks if entry.get("id") != undo_entry_id
            ]
        is_empty = not events and not display_tasks and not has_undo
        compact_empty = is_empty and presentation == "strip"
        title_text = "今日日程" if selected == today else f"{selected:%m-%d} 日程"
        card, layout = self._new_module_card(
            definition,
            render_mode=render_mode,
            compact_empty=compact_empty,
            compact_card=presentation in {"strip", "compact"},
            title_text=title_text,
            presentation=presentation,
        )
        card.setProperty("empty_state", is_empty)
        if presentation == "strip":
            selected_label = "今天" if selected == today else "选中日期"
            self._add_body_label(layout, selected_label, muted=True)
        else:
            self._add_schedule_date_context(layout, card, selected, today)

        focus_entry = self._schedule_focus_entry(events, pending_tasks)
        show_focus = bool(
            focus_entry and presentation in {"regular", "expanded"}
        )
        if show_focus and focus_entry is not None:
            self._add_schedule_focus(layout, card, focus_entry)

        remaining_events = [
            entry
            for entry in events
            if not focus_entry or entry.get("id") != focus_entry.get("id") or not show_focus
        ]
        remaining_tasks = [
            entry
            for entry in display_tasks
            if not focus_entry or entry.get("id") != focus_entry.get("id") or not show_focus
        ]
        capacity = schedule_entry_capacity(presentation)
        entries: list[tuple[str, dict[str, object]]] = [
            ("event", entry) for entry in remaining_events
        ] + [("task", entry) for entry in remaining_tasks]
        if focus_entry and not show_focus and not expanded:
            entries.sort(key=lambda pair: pair[1]["id"] != focus_entry["id"])
        visible_entries = entries if expanded else entries[:capacity]
        if visible_entries or presentation == "expanded":
            self._add_schedule_time_list(
                layout,
                card,
                visible_entries,
                columns=2 if presentation == "expanded" else 1,
            )

        if is_empty:
            if compact_empty:
                empty_text = "今天没有安排。" if selected == today else f"{selected:%m-%d} 没有安排。"
                self._add_body_label(layout, empty_text, muted=True)
            else:
                self._add_schedule_empty_state(
                    layout,
                    card,
                    is_today=selected == today,
                )
        consumed = len(visible_entries) + (1 if show_focus else 0)
        remaining = max(0, len(events) + len(display_tasks) - consumed)
        if not expanded:
            hidden = remaining + (0 if presentation == "expanded" else len(tasks) - len(pending_tasks))
            if has_undo and presentation != "expanded":
                hidden = max(0, hidden - 1)
            if hidden:
                self._add_details_toggle(card, definition.id, f"还有 {hidden} 项", hidden)
        if has_undo and self._schedule_undo_entry is not None:
            undo_row = QHBoxLayout()
            undo_label = QLabel(
                f"已完成：{self._schedule_undo_entry.get('title', '')}",
                card,
            )
            undo_label.setProperty("class", "HomeMuted")
            undo_button = self._inline_button("撤销", card)
            undo_button.setObjectName("HomeScheduleUndoButton")
            undo_button.clicked.connect(lambda _checked=False: self._undo_schedule_task())
            undo_row.addWidget(undo_label, 1)
            undo_row.addWidget(undo_button)
            if expanded:
                card.layout().insertLayout(1, undo_row)
            else:
                layout.addLayout(undo_row)
        if presentation not in {"strip", "compact"} and not is_empty:
            layout.addStretch(1)
        return card

    def _schedule_focus_entry(
        self,
        events: list[dict[str, object]],
        tasks: list[dict[str, object]],
    ) -> dict[str, object] | None:
        for status in ("current", "next", "all_day", "future"):
            focused = next(
                (entry for entry in events if entry.get("status") == status),
                None,
            )
            if focused is not None:
                return focused
        if tasks:
            return tasks[0]
        return next(
            (entry for entry in events if entry.get("status") != "completed"),
            None,
        )

    def _add_schedule_focus(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        entry: dict[str, object],
    ) -> None:
        focus = QFrame(card)
        focus.setObjectName("HomeScheduleNextFocus")
        focus_layout = QHBoxLayout(focus)
        focus_layout.setContentsMargins(11, 8, 11, 8)
        focus_layout.setSpacing(12)

        status = str(entry.get("status") or "")
        presentation = present_schedule_entry(entry)
        eyebrow_text = {
            "current": "进行中",
            "next": "接下来",
            "all_day": "全天日程",
            "overdue": "已逾期",
        }.get(status, "待办" if entry.get("kind") == "task" else "日程")
        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(2)
        eyebrow = QLabel(eyebrow_text, focus)
        eyebrow.setObjectName("HomeScheduleFocusEyebrow")
        title = QLabel(str(entry.get("title") or ""), focus)
        title.setObjectName("HomeScheduleFocusTitle")
        title.setWordWrap(False)
        meta_parts: list[str] = []
        start = presentation.primary_time
        end = presentation.secondary_time
        if start and end:
            meta_parts.append(f"{start} - {end}")
        elif entry.get("kind") == "task":
            meta_parts.append("今日待办" if self._selected_date() == date.today() else "当日待办")
        minutes_until = entry.get("minutes_until")
        if status == "next" and isinstance(minutes_until, int):
            meta_parts.append(f"{minutes_until} 分钟后")
        meta = QLabel(" · ".join(meta_parts), focus)
        meta.setObjectName("HomeScheduleFocusMeta")
        text_layout.addWidget(eyebrow)
        text_layout.addWidget(title)
        if meta_parts:
            text_layout.addWidget(meta)

        focus_layout.addLayout(text_layout, 1)
        if entry.get("kind") == "task":
            done_button = QPushButton("○", focus)
            done_button.setObjectName(f"HomeScheduleTaskDone-{entry['id']}")
            done_button.setProperty("class", "HomeScheduleTaskCheck")
            done_button.setFixedSize(24, 24)
            done_button.setToolTip("标记为完成")
            done_button.clicked.connect(
                lambda _checked=False, entry_id=str(entry["id"]): self._complete_schedule_task(
                    entry_id
                )
            )
            focus_layout.addWidget(done_button)
        else:
            time_label = QLabel(start, focus)
            time_label.setObjectName("HomeScheduleFocusTime")
            time_label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            focus_layout.addWidget(time_label)
        layout.addWidget(focus)

    def _add_schedule_time_list(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        entries: list[tuple[str, dict[str, object]]],
        *,
        columns: int,
    ) -> None:
        host = QFrame(card)
        host.setObjectName("HomeScheduleTimeList")
        host_layout = QHBoxLayout(host)
        host_layout.setContentsMargins(0, 0, 0, 0)
        host_layout.setSpacing(10)
        column_count = max(1, min(2, columns))
        split = (len(entries) + column_count - 1) // column_count
        for column_index in range(column_count):
            column = QWidget(host)
            column_layout = QVBoxLayout(column)
            column_layout.setContentsMargins(0, 0, 0, 0)
            column_layout.setSpacing(5)
            start_index = column_index * split
            end_index = min(len(entries), start_index + split)
            for kind, entry in entries[start_index:end_index]:
                if kind == "event":
                    self._add_schedule_event_row(column_layout, column, entry)
                else:
                    self._add_schedule_task_row(column_layout, column, entry)
            column_layout.addStretch(1)
            host_layout.addWidget(column, 1)
        layout.addWidget(host)

    def _add_schedule_date_context(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        selected: date,
        today: date,
    ) -> None:
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        day_number = QLabel(str(selected.day), card)
        day_number.setObjectName("HomeScheduleDateNumber")
        day_number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        day_number.setFixedWidth(40)

        context = QVBoxLayout()
        context.setContentsMargins(0, 0, 0, 0)
        context.setSpacing(1)
        weekday = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")[
            selected.weekday()
        ]
        context_label = QLabel(f"{selected.month}月 · {weekday}", card)
        context_label.setObjectName("HomeScheduleDateContext")
        relation_label = QLabel("今天" if selected == today else "选中日期", card)
        relation_label.setObjectName("HomeScheduleDateRelation")
        context.addWidget(context_label)
        context.addWidget(relation_label)

        row.addWidget(day_number)
        row.addLayout(context)
        row.addStretch(1)
        layout.addLayout(row)

    def _add_schedule_empty_state(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        *,
        is_today: bool,
    ) -> None:
        empty = QFrame(card)
        empty.setObjectName("HomeScheduleEmptyState")
        empty_layout = QVBoxLayout(empty)
        empty_layout.setContentsMargins(18, 16, 18, 16)
        empty_layout.setSpacing(6)

        empty_title = QLabel(
            "今天没有安排" if is_today else f"{self._selected_date():%m-%d} 没有安排",
            empty,
        )
        empty_title.setObjectName("HomeScheduleEmptyTitle")
        empty_title.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        empty_hint = QLabel("留一段完整时间给重要的事。", empty)
        empty_hint.setObjectName("HomeScheduleEmptyHint")
        empty_hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        add_button = self._inline_button("添加日程", empty)
        add_button.setObjectName("HomeScheduleAddButton")
        add_button.clicked.connect(
            lambda _checked=False: self.home_settings_requested.emit("schedule")
        )

        empty_layout.addStretch(1)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addSpacing(6)
        empty_layout.addWidget(
            add_button,
            0,
            Qt.AlignmentFlag.AlignHCenter,
        )
        empty_layout.addStretch(1)
        layout.addWidget(empty, 1)

    def _add_schedule_event_row(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        entry: dict[str, object],
    ) -> None:
        status = str(entry.get("status") or "")
        presentation = present_schedule_entry(entry)
        row = QFrame(card)
        row.setObjectName(f"HomeScheduleEvent-{entry['id']}")
        row.setProperty("class", "HomeScheduleEventRow")
        row.setProperty("schedule_status", status)
        row.setMinimumHeight(38)
        row.setMaximumHeight(44)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(8, 4, 8, 4)
        row_layout.setSpacing(7)

        color_bar = QFrame(row)
        color_bar.setObjectName(f"HomeScheduleColor-{entry['id']}")
        color_bar.setFixedWidth(4)
        color_bar.setStyleSheet(
            f"background: {self._schedule_color(str(entry.get('color') or 'rose'))};"
            " border: 0; border-radius: 2px;"
        )
        start = presentation.primary_time
        end = presentation.secondary_time
        time_label = QLabel(f"{start}\n{end}" if end else start, row)
        time_label.setObjectName(f"HomeScheduleEventTime-{entry['id']}")
        time_label.setProperty("class", "HomeScheduleTime")
        time_label.setFixedWidth(42)
        title_label = QLabel(str(entry.get("title") or ""), row)
        title_label.setProperty("class", "HomeModuleItem")
        title_label.setWordWrap(False)
        title_label.setMinimumWidth(0)
        title_label.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )

        status_text = presentation.status_text
        status_label = QLabel(status_text, row)
        status_label.setProperty("class", "HomeScheduleStatus")
        status_label.setProperty("schedule_status", status)

        row_layout.addWidget(color_bar)
        row_layout.addWidget(time_label)
        row_layout.addWidget(title_label, 1)
        if status_text:
            row_layout.addWidget(status_label)
        layout.addWidget(row)

    def _add_schedule_task_row(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        entry: dict[str, object],
    ) -> None:
        presentation = present_schedule_entry(entry)
        completed = str(entry.get("status") or "") == "completed"
        row = QHBoxLayout()
        done_button = QPushButton("✓" if completed else "○", card)
        done_button.setObjectName(f"HomeScheduleTaskDone-{entry['id']}")
        done_button.setProperty("class", "HomeScheduleTaskCheck")
        done_button.setFixedSize(24, 24)
        done_button.setToolTip("已完成" if completed else "标记为完成")
        done_button.setEnabled(not completed)
        if not completed:
            done_button.clicked.connect(
                lambda _checked=False, entry_id=str(entry["id"]): self._complete_schedule_task(entry_id)
            )
        label = QLabel(str(entry.get("title") or ""), card)
        label.setProperty("class", "HomeModuleItem")
        row.addWidget(done_button)
        row.addWidget(label, 1)
        if presentation.status_text:
            status_label = QLabel(presentation.status_text, card)
            status_label.setProperty("class", "HomeScheduleStatus")
            status_label.setProperty("schedule_status", str(entry.get("status") or ""))
            row.addWidget(status_label)
        layout.addLayout(row)

    def _schedule_color(self, color: str) -> str:
        return {
            "rose": "#2aa8ff",
            "blue": "#2aa8ff",
            "green": "#79c69a",
            "amber": "#e4b76d",
            "slate": "#a6adbb",
        }.get(color, "#2aa8ff")

    def _build_calendar_module(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        selected = self._selected_date()
        today = date.today()
        if presentation in {"strip", "compact"}:
            card, layout = self._new_module_card(
                definition,
                render_mode=render_mode,
                compact_card=presentation == "strip",
                presentation=presentation,
            )
            if presentation == "compact":
                header = self._add_body_label(layout, f"{selected.year} 年 {selected.month} 月")
                header.setObjectName("HomeCalendarMonth")
            self._add_calendar_week_strip(layout, card, selected, today)
            if presentation == "compact":
                today_button = self._inline_button("回到今天", card)
                today_button.setVisible(selected != today)
                today_button.setObjectName("HomeCalendarTodayButton")
                today_button.clicked.connect(lambda: self._select_calendar_date(date.today().isoformat()))
                layout.addWidget(today_button)
            return card

        card, layout = self._new_module_card(
            definition,
            render_mode=render_mode,
            presentation=presentation,
        )
        header_row = QHBoxLayout()
        header = QLabel(f"{selected.year} 年 {selected.month} 月", card)
        header.setProperty("class", "HomeModuleItem")
        header_row.addWidget(header, 1)
        today_button = self._inline_button("今天", card)
        today_button.setVisible(selected != today)
        today_button.setObjectName("HomeCalendarTodayButton")
        today_button.clicked.connect(lambda: self._select_calendar_date(date.today().isoformat()))
        header_row.addWidget(today_button)
        self._add_calendar_month_buttons(header_row, card)
        layout.addLayout(header_row)

        calendar_grid = QGridLayout()
        calendar_grid.setHorizontalSpacing(5)
        calendar_grid.setVerticalSpacing(5)
        for column, name in enumerate(("一", "二", "三", "四", "五", "六", "日")):
            label = QLabel(name, card)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setProperty("class", "HomeMuted")
            calendar_grid.addWidget(label, 0, column)

        reminder_dates = {
            entry["date"] for entry in self._reminder_entries() if not entry["done"]
        }
        for row, week in enumerate(calendar.monthcalendar(selected.year, selected.month), start=1):
            for column, day in enumerate(week):
                if day == 0:
                    spacer = QLabel("", card)
                    calendar_grid.addWidget(spacer, row, column)
                    continue
                day_date = date(selected.year, selected.month, day)
                button = _CalendarDayButton(f"{day:02d}", card)
                button.setObjectName(f"HomeCalendarDay-{day_date.isoformat()}")
                button.setProperty("class", "HomeCalendarDay")
                button.setProperty("selected", day_date == selected)
                button.setProperty("today", day_date == today)
                button.setProperty("has_reminder", day_date.isoformat() in reminder_dates)
                button.clicked.connect(
                    lambda _=False, iso=day_date.isoformat(): self._select_calendar_date(iso)
                )
                calendar_grid.addWidget(button, row, column)
        layout.addLayout(calendar_grid)
        layout.addStretch(1)
        return card

    def _add_calendar_week_strip(
        self,
        layout: QVBoxLayout,
        card: QWidget,
        selected: date,
        today: date,
    ) -> None:
        week_start = selected - timedelta(days=selected.weekday())
        reminder_dates = {
            entry["date"] for entry in self._reminder_entries() if not entry["done"]
        }
        week_grid = QGridLayout()
        week_grid.setHorizontalSpacing(4)
        week_grid.setVerticalSpacing(3)
        for column, weekday in enumerate(("一", "二", "三", "四", "五", "六", "日")):
            label = QLabel(weekday, card)
            label.setProperty("class", "HomeMuted")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            week_grid.addWidget(label, 0, column)
            day_date = week_start + timedelta(days=column)
            button = _CalendarDayButton(f"{day_date.day:02d}", card)
            button.setObjectName(f"HomeCalendarDay-{day_date.isoformat()}")
            button.setProperty("class", "HomeCalendarDay")
            button.setProperty("selected", day_date == selected)
            button.setProperty("today", day_date == today)
            button.setProperty("has_reminder", day_date.isoformat() in reminder_dates)
            button.setToolTip(f"{day_date.month}月{day_date.day}日 · 周{weekday}")
            button.clicked.connect(
                lambda _=False, iso=day_date.isoformat(): self._select_calendar_date(iso)
            )
            week_grid.addWidget(button, 1, column)
        layout.addLayout(week_grid)

    def _add_calendar_month_buttons(
        self,
        layout: QHBoxLayout,
        parent: QWidget,
    ) -> None:
        previous_button = self._inline_button("上月", parent)
        previous_button.setObjectName("HomeCalendarPreviousMonthButton")
        previous_button.clicked.connect(
            lambda: self._select_calendar_date(_shift_month(self._selected_date(), -1).isoformat())
        )
        layout.addWidget(previous_button)

        next_button = self._inline_button("下月", parent)
        next_button.setObjectName("HomeCalendarNextMonthButton")
        next_button.clicked.connect(
            lambda: self._select_calendar_date(_shift_month(self._selected_date(), 1).isoformat())
        )
        layout.addWidget(next_button)

    def _build_bookmarks_module(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        bookmarks = [
            entry
            for entry in self._module_list_setting("bookmarks", "bookmarks")
            if isinstance(entry, dict)
        ]
        card, layout = self._new_module_card(
            definition,
            render_mode=render_mode,
            compact_empty=not bookmarks,
            compact_card=compact,
            presentation=presentation,
        )
        valid = [(index, entry) for index, entry in enumerate(bookmarks) if str(entry.get("url") or "").strip()]
        if valid:
            rows = self._module_height_units(definition)
            capacity = max(1, (rows * (HOME_MODULE_MIN_HEIGHT + HOME_GRID_GAP) - 64) // 36)
            expanded = self._expanded_module == definition.id
            if len(valid) > capacity and not expanded:
                hidden = len(valid) - capacity
                self._add_details_toggle(card, definition.id, f"查看其余 {hidden} 个", hidden)
            for index, bookmark in (valid if expanded else valid[:capacity]):
                title = str(bookmark.get("title") or bookmark.get("url") or "").strip()
                url = str(bookmark.get("url") or "").strip()
                if not title or not url:
                    continue
                row = QHBoxLayout()
                open_button = self._text_button(title, card)
                open_button.setObjectName(f"HomeBookmarkOpen-{index}")
                open_button.clicked.connect(lambda _=False, u=url: self.url_open_requested.emit(u))
                open_button.setMinimumWidth(0)
                open_button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                menu_button = self._inline_button("⋯", card)
                menu_button.setObjectName(f"HomeBookmarkMenu-{index}")
                menu_button.setAccessibleName(f"{title}的操作")
                menu_button.setFixedWidth(38)
                menu = QMenu(menu_button)
                delete = menu.addAction("删除")
                delete.setObjectName(f"HomeBookmarkDelete-{index}")
                delete.triggered.connect(lambda _=False, i=index: self._delete_bookmark(i))
                menu_button.setMenu(menu)
                row.addWidget(open_button, 1)
                row.addWidget(menu_button)
                layout.addLayout(row)
        else:
            self._add_body_label(layout, "还没有收藏网页。", muted=True)
            add_button = self._inline_button("添加收藏", card)
            add_button.setObjectName("HomeBookmarkAddButton")
            add_button.clicked.connect(
                lambda _checked=False: self.home_settings_requested.emit("bookmarks")
            )
            layout.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignLeft)
        if not compact:
            layout.addStretch(1)
        return card

    def _build_weather_module(
        self,
        definition: DashboardModuleDefinition,
        *,
        compact: bool,
        render_mode: DashboardModuleRenderMode,
        presentation: HomePresentationMode,
    ) -> QWidget:
        weather = self._module_dict_setting("weather", "weather")
        city = str(weather.get("city") or "").strip()
        summary = str(weather.get("summary") or "").strip()
        error = str(weather.get("error") or "").strip()
        card, layout = self._new_module_card(
            definition,
            render_mode=render_mode,
            compact_empty=not city,
            compact_card=compact,
            presentation=presentation,
        )
        if city:
            self._add_body_label(layout, city)
            self._add_body_label(layout, summary or "等待天气数据", muted=not summary)
            self._add_body_label(layout, "\u6570\u636e\uff1aOpen-Meteo", muted=True)
            if error:
                self._add_body_label(layout, error, muted=True)
            refresh_button = self._inline_button("刷新天气", card)
            refresh_button.setObjectName("HomeWeatherRefreshInlineButton")
            refresh_button.clicked.connect(
                lambda _=False, current_city=city: self.weather_refresh_requested.emit(
                    current_city
                )
            )
            layout.addWidget(refresh_button, alignment=Qt.AlignmentFlag.AlignLeft)
        else:
            self._add_body_label(layout, error or "设置城市后显示天气。", muted=True)
            configure_button = self._inline_button("设置城市", card)
            configure_button.setObjectName("HomeWeatherConfigureButton")
            configure_button.clicked.connect(
                lambda _checked=False: self.home_settings_requested.emit("weather")
            )
            layout.addWidget(configure_button, alignment=Qt.AlignmentFlag.AlignLeft)
        if not compact:
            layout.addStretch(1)
        return card

    def _add_body_label(self, layout: QVBoxLayout, text: str, *, muted: bool = False) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(False)
        label.setProperty("class", "HomeMuted" if muted else "HomeModuleItem")
        layout.addWidget(label)
        return label

    def _inline_button(self, text: str, parent: QWidget) -> QPushButton:
        button = QPushButton(text, parent)
        button.setProperty("class", "HomeInlineButton")
        button.setMinimumHeight(HOME_INLINE_BUTTON_HEIGHT)
        return button

    def _text_button(self, text: str, parent: QWidget) -> QPushButton:
        button = QPushButton(text, parent)
        button.setProperty("class", "HomeTextButton")
        button.setToolTip(text)
        return button

    def _list_setting(self, key: str) -> list[Any]:
        owner = LEGACY_TOPLEVEL_MODULE_KEYS.get(key, "recent")
        value = get_module_setting(self._settings, owner, key)
        return list(value) if isinstance(value, list) else []

    def _dict_setting(self, key: str) -> dict[str, Any]:
        value = self._settings.get(key)
        return dict(value) if isinstance(value, dict) else {}

    def _module_dict(self, module_id: str) -> dict[str, Any]:
        return get_module_payload(self._settings, module_id)

    def _module_list_setting(
        self,
        module_id: str,
        key: str,
        *,
        legacy_key: str | None = None,
    ) -> list[Any]:
        value = get_module_setting(self._settings, module_id, key)
        if isinstance(value, list):
            return list(value)
        if legacy_key:
            fallback = get_module_setting(self._settings, module_id, legacy_key)
            return list(fallback) if isinstance(fallback, list) else []
        return []

    def _module_dict_setting(
        self,
        module_id: str,
        key: str,
        *,
        legacy_key: str | None = None,
    ) -> dict[str, Any]:
        value = get_module_setting(self._settings, module_id, key)
        if isinstance(value, dict):
            return dict(value)
        if legacy_key:
            fallback = get_module_setting(self._settings, module_id, legacy_key)
            return dict(fallback) if isinstance(fallback, dict) else {}
        return {}

    def _set_module_setting(
        self,
        module_id: str,
        key: str,
        value: Any,
        *,
        legacy_key: str | None = None,
    ) -> None:
        set_module_setting(self._settings, module_id, key, value)

    def _set_recent_setting(self, key: str, value: Any) -> None:
        set_module_setting(self._settings, "recent", key, value)

    def _refresh_schedule(self) -> None:
        card = self._module_cards_by_id.get("calendar")
        target = card.findChild(_CalendarDayButton, f"HomeCalendarDay-{self._selected_date_iso()}") if card else None
        if card is not None and target is None:
            self._refresh_cards("schedule", "calendar")
            return
        if target is not None:
            marked = {entry["date"] for entry in self._reminder_entries() if not entry["done"]}
            days = card.findChildren(_CalendarDayButton)
            previous = next((button for button in days if button.property("selected")), None)
            for button in days:
                iso = button.objectName().removeprefix("HomeCalendarDay-")
                self._set_dynamic_property(button, "selected", button is target)
                self._set_dynamic_property(button, "has_reminder", iso in marked)
            today_button = card.findChild(QPushButton, "HomeCalendarTodayButton")
            if today_button is not None:
                today_button.setVisible(self._selected_date() != date.today())
            header = card.findChild(QLabel, "HomeCalendarMonth")
            if header:
                header.setText(f"{self._selected_date().year} 年 {self._selected_date().month} 月")
            if previous is not None and previous is not target and not self._reduced_motion:
                self._slide_calendar_highlight(card, previous, target)
        self._refresh_cards("schedule")

    def _slide_calendar_highlight(self, card: QWidget, previous: QWidget, target: QWidget) -> None:
        outline = card.findChild(QFrame, "HomeCalendarHighlight")
        start = previous.geometry()
        if outline is not None:
            start = outline.geometry()
            outline.hide()
            outline.setObjectName("")
            outline.deleteLater()
        outline = QFrame(card)
        outline.setObjectName("HomeCalendarHighlight")
        outline.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        outline.setStyleSheet("background: transparent; border: 2px solid #9dd2ff; border-radius: 7px;")
        card.layout().activate()
        outline.setGeometry(start)
        outline.show()
        animation = QPropertyAnimation(outline, b"geometry", outline)
        animation.setDuration(120)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.setStartValue(start)
        animation.setEndValue(target.geometry())
        animation.finished.connect(outline.deleteLater)
        animation.start()

    def _commit_module_settings(self, module_id: str = "schedule") -> None:
        if module_id == "schedule":
            self._refresh_schedule()
        else:
            if module_id == "weather":
                self._update_clock()
            self._refresh_cards(module_id)
        self._emit_settings_changed()

    def _selected_date(self) -> date:
        return _parse_iso_date(
            get_module_setting(self._settings, "calendar", "selected_date")
        )

    def _selected_date_iso(self) -> str:
        return self._selected_date().isoformat()

    def _schedule_entries(self) -> list[dict[str, object]]:
        return normalize_schedule_entries(
            self._module_list_setting("schedule", "reminders"),
            fallback_date=self._selected_date(),
        )

    def _set_schedule_task_done(self, entry_id: str, done: bool) -> bool:
        reminders = self._schedule_entries()
        changed = False
        for entry in reminders:
            if entry.get("id") != entry_id or entry.get("kind") != "task":
                continue
            entry["done"] = done
            changed = True
            break
        if not changed:
            return False
        self._set_module_setting("schedule", "reminders", reminders)
        return True

    def _complete_schedule_task(self, entry_id: str) -> None:
        entry = next(
            (
                item
                for item in self._schedule_entries()
                if item.get("id") == entry_id and item.get("kind") == "task"
            ),
            None,
        )
        if entry is None or bool(entry.get("done")):
            return
        self._schedule_undo_entry = dict(entry)
        if not self._set_schedule_task_done(entry_id, True):
            self._schedule_undo_entry = None
            return
        self._schedule_undo_timer.start()
        self._commit_module_settings()

    def _undo_schedule_task(self) -> None:
        entry = self._schedule_undo_entry
        if entry is None:
            return
        entry_id = str(entry.get("id") or "")
        self._schedule_undo_timer.stop()
        self._schedule_undo_entry = None
        if self._set_schedule_task_done(entry_id, False):
            self._commit_module_settings()

    def _expire_schedule_undo(self) -> None:
        if self._schedule_undo_entry is None:
            return
        self._schedule_undo_entry = None
        self._refresh_cards("schedule")

    def _reminder_entries(self) -> list[dict[str, object]]:
        entries: list[dict[str, object]] = []
        for raw_index, item in enumerate(
            self._module_list_setting("schedule", "reminders")
        ):
            payload = self._reminder_payload(item)
            if payload is None:
                continue
            entries.append(
                {
                    "raw_index": raw_index,
                    "date": payload["date"],
                    "text": payload["text"],
                    "done": bool(payload.get("done")),
                }
            )
        return entries

    def _reminder_payload(self, item: Any) -> dict[str, object] | None:
        if isinstance(item, dict):
            text = str(item.get("text") or item.get("title") or "").strip()
            reminder_date = _parse_iso_date(item.get("date"))
            done = bool(item.get("done"))
        else:
            text = str(item).strip()
            reminder_date = date.today()
            done = False
        if not text:
            return None
        payload: dict[str, object] = {"date": reminder_date.isoformat(), "text": text}
        if done:
            payload["done"] = True
        return payload

    def _normalized_reminders(self, reminders: list[Any]) -> list[dict[str, object]]:
        cleaned = [
            payload
            for payload in (self._reminder_payload(item) for item in reminders)
            if payload is not None
        ]

        def sort_key(indexed: tuple[int, dict[str, object]]) -> tuple[str, int, int, int]:
            index, reminder = indexed
            reminder_date = str(reminder["date"])
            reminder_text = str(reminder["text"])
            match = _REMINDER_TIME_RE.match(reminder_text)
            if not match:
                return (reminder_date, 1, index, 0)
            hour = int(match.group("hour"))
            minute = int(match.group("minute"))
            if hour > 23:
                return (reminder_date, 1, index, 0)
            return (reminder_date, 0, hour * 60 + minute, index)

        return [reminder for _, reminder in sorted(enumerate(cleaned), key=sort_key)]

    def _select_calendar_date(self, iso_date: str) -> None:
        selected = _parse_iso_date(iso_date)
        selected_iso = selected.isoformat()
        if self._selected_date_iso() == selected_iso:
            return
        self._set_module_setting("calendar", "selected_date", selected_iso)
        self._commit_module_settings()

    def _add_reminder(self, text: str) -> None:
        value = str(text).strip()
        if not value:
            return
        reminders = list(self._module_list_setting("schedule", "reminders"))
        reminders.append({"date": self._selected_date_iso(), "text": value})
        self._set_module_setting(
            "schedule",
            "reminders",
            self._normalized_reminders(reminders)[:20],
        )
        self._commit_module_settings()

    def _delete_reminder(self, index: int) -> None:
        reminders = list(self._module_list_setting("schedule", "reminders"))
        if 0 <= index < len(reminders):
            del reminders[index]
            self._set_module_setting(
                "schedule",
                "reminders",
                self._normalized_reminders(reminders),
            )
            self._commit_module_settings()

    def _update_reminder(self, index: int, text: str) -> None:
        value = str(text).strip()
        if not value:
            return
        reminders = list(self._module_list_setting("schedule", "reminders"))
        if 0 <= index < len(reminders):
            payload = self._reminder_payload(reminders[index])
            if payload is None:
                return
            payload["text"] = value
            reminders[index] = payload
            self._set_module_setting(
                "schedule",
                "reminders",
                self._normalized_reminders(reminders),
            )
            self._commit_module_settings()

    def _complete_reminder(self, index: int) -> None:
        reminders = list(self._module_list_setting("schedule", "reminders"))
        if 0 <= index < len(reminders):
            payload = self._reminder_payload(reminders[index])
            if payload is None:
                return
            payload["done"] = True
            reminders[index] = payload
            self._set_module_setting(
                "schedule",
                "reminders",
                self._normalized_reminders(reminders),
            )
            self._commit_module_settings()

    def _restore_reminder(self, index: int) -> None:
        reminders = list(self._module_list_setting("schedule", "reminders"))
        if 0 <= index < len(reminders):
            payload = self._reminder_payload(reminders[index])
            if payload is None:
                return
            payload.pop("done", None)
            reminders[index] = payload
            self._set_module_setting(
                "schedule",
                "reminders",
                self._normalized_reminders(reminders),
            )
            self._commit_module_settings()

    def _add_bookmark(self, title: str, url: str) -> None:
        url_value = _normalize_bookmark_url(url)
        if url_value is None:
            return
        title_value = str(title).strip() or url_value
        bookmarks = [
            entry
            for entry in self._module_list_setting("bookmarks", "bookmarks")
            if isinstance(entry, dict)
        ]
        updated = False
        for index, bookmark in enumerate(bookmarks):
            existing_url = str(bookmark.get("url") or "").strip()
            if existing_url == url_value:
                bookmarks[index] = {"title": title_value, "url": url_value}
                updated = True
                break
        if not updated:
            bookmarks.append({"title": title_value, "url": url_value})
        self._set_module_setting("bookmarks", "bookmarks", bookmarks[:50])
        self._commit_module_settings("bookmarks")

    def _delete_bookmark(self, index: int) -> None:
        bookmarks = [
            entry
            for entry in self._module_list_setting("bookmarks", "bookmarks")
            if isinstance(entry, dict)
        ]
        if 0 <= index < len(bookmarks):
            del bookmarks[index]
            self._set_module_setting("bookmarks", "bookmarks", bookmarks)
            self._commit_module_settings("bookmarks")

    def _update_bookmark(self, index: int, title: str, url: str) -> None:
        url_value = _normalize_bookmark_url(url)
        if url_value is None:
            return
        title_value = str(title).strip() or url_value
        bookmarks = [
            entry
            for entry in self._module_list_setting("bookmarks", "bookmarks")
            if isinstance(entry, dict)
        ]
        if 0 <= index < len(bookmarks):
            bookmarks[index] = {"title": title_value, "url": url_value}
            self._set_module_setting("bookmarks", "bookmarks", bookmarks[:50])
            self._commit_module_settings("bookmarks")

    def _save_weather(self, city: str, summary: str) -> None:
        city_value = str(city).strip()
        summary_value = str(summary).strip()
        self._set_module_setting(
            "weather",
            "weather",
            (
                {"city": city_value, "summary": summary_value}
                if city_value or summary_value
                else {}
            ),
        )
        self._commit_module_settings("weather")
        if city_value and not summary_value:
            self.weather_refresh_requested.emit(city_value)

    def _request_weather_refresh(self, city: str) -> None:
        city_value = str(city).strip()
        if city_value:
            self.weather_refresh_requested.emit(city_value)

    def _weather_summary(self) -> tuple[str, str]:
        weather = self._module_dict_setting("weather", "weather")
        city = str(weather.get("city") or "").strip()
        if not city:
            return ("天气待设置", "在设置中添加城市")
        summary = str(weather.get("summary") or "等待天气数据").strip()
        return (city, summary)

    def _update_clock(self) -> None:
        today = date.today()
        current = QDateTime.currentDateTime()
        self._hero_time.setText(current.toString("HH:mm"))
        weekdays = ("周一", "周二", "周三", "周四", "周五", "周六", "周日")
        self._hero_date.setText(f"{today.month}月{today.day}日 · {weekdays[today.weekday()]}")
        city, summary = self._weather_summary()
        self._weather_city_label.setText(city)
        self._weather_summary_label.setText(summary)

    def _animate_entry(self) -> None:
        if self._reduced_motion:
            return
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(0.0)
        self.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(120)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        def cleanup(active_animation: QPropertyAnimation = animation) -> None:
            self.setGraphicsEffect(None)
            self._release_animation(active_animation)

        animation.finished.connect(cleanup)
        self._animations.append(animation)
        animation.start()

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self._apply_responsive_layout(force=True)
        self._position_editor_panel()


class HomeWidgetPlugin:
    id = "home"
    display_name = "主标签页"

    def definition(self) -> WidgetDefinition:
        return WidgetDefinition(
            id=self.id,
            display_name=self.display_name,
            description="桌面控制台首页，用于承载时间、常用程序、日程、收藏、日历和天气模块。",
            preview_title="今天",
            preview_body="常用程序 · 日程 · 日历 · 天气",
            visual=HOME_VISUAL,
        )

    def module_definitions(self) -> tuple[DashboardModuleDefinition, ...]:
        return default_dashboard_modules()

    def default_settings(self) -> dict[str, object]:
        modules = [
            entry.id for entry in self.module_definitions() if entry.default_visible
        ]
        specs = layout_specs_from_widgets(self.module_definitions())
        return {
            "modules": modules,
            "module_layout": build_recommended_home_layout(modules, specs),
            "module_settings": {},
            "module_appearance": {},
            "reduced_motion": False,
            "layout_locked": True,
            "layout_preset_version": HOME_LAYOUT_PRESET_VERSION,
        }

    def create_widget(self, settings: dict[str, object]) -> QWidget:
        merged = self.default_settings()
        incoming = dict(settings)
        normalize_home_settings(incoming)
        if incoming.get("module_layout") and "layout_preset_version" not in incoming:
            merged["layout_preset_version"] = 1
        incoming_modules = incoming.pop("module_settings", None)
        merged.update(incoming)
        if isinstance(incoming_modules, dict):
            base_modules = merged.get("module_settings")
            combined_modules = dict(base_modules) if isinstance(base_modules, dict) else {}
            for module_id, payload in incoming_modules.items():
                if isinstance(payload, dict):
                    existing = combined_modules.get(module_id)
                    combined_modules[module_id] = {
                        **(existing if isinstance(existing, dict) else {}),
                        **payload,
                    }
                else:
                    combined_modules[module_id] = payload
            merged["module_settings"] = combined_modules
        return HomeDashboardWidget(
            merged,
            module_definitions=self.module_definitions(),
            persist_layout_migration=True,
        )

class HomeModuleWidgetPlugin:
    """Standalone function-panel wrapper for a single Home dashboard module."""

    def __init__(self, module_definition: DashboardModuleDefinition) -> None:
        self._module_definition = module_definition
        self.id = f"home-{module_definition.id}"
        self.display_name = module_definition.display_name

    def definition(self) -> WidgetDefinition:
        visual = WidgetVisualPreset(
            preset_id=f"home-module-{self._module_definition.id}",
            accent_color=HOME_VISUAL.accent_color,
            background=HOME_VISUAL.background,
            foreground=HOME_VISUAL.foreground,
            secondary_foreground=HOME_VISUAL.secondary_foreground,
            card_background=HOME_VISUAL.card_background,
            recommended_width=320,
            recommended_height=220,
            min_width=240,
            min_height=140,
            max_width=420,
            max_height=320,
        )
        return WidgetDefinition(
            id=self.id,
            display_name=self.display_name,
            description=f"独立显示首页模块：{self.display_name}",
            preview_title=self.display_name,
            preview_body=self._module_definition.empty_state,
            visual=visual,
        )

    def default_settings(self) -> dict[str, object]:
        settings = HomeWidgetPlugin().default_settings()
        settings["module_layout"] = {
            self._module_definition.id: {
                "x": 0,
                "y": 0,
                "w": self._module_definition.layout_default_w,
                "h": self._module_definition.layout_default_h,
            }
        }
        settings["layout_locked"] = True
        settings["modules"] = [self._module_definition.id]
        return settings

    def create_widget(self, settings: dict[str, object]) -> QWidget:
        merged = self.default_settings()
        merged.update(settings)
        merged["modules"] = [self._module_definition.id]
        merged["module_layout"] = {
            self._module_definition.id: {
                "x": 0,
                "y": 0,
                "w": self._module_definition.layout_default_w,
                "h": self._module_definition.layout_default_h,
            }
        }
        merged["layout_locked"] = True
        return HomeDashboardWidget(
            merged,
            module_definitions=(self._module_definition,),
            standalone=True,
        )
