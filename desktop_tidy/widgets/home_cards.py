"""Shared visual structure for Home dashboard module cards."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

HOME_CARD_TITLE_FONT_SIZE = 17
HOME_MUTED_FONT_SIZE = 13
HOME_INLINE_BUTTON_HEIGHT = 32
HOME_DRAG_HANDLE_HEIGHT = 24


@dataclass(frozen=True)
class HomeCardMetrics:
    margins: tuple[int, int, int, int]
    spacing: int
    maximum_height: int | None = None


@dataclass(frozen=True)
class HomeCardParts:
    card: QFrame
    layout: QVBoxLayout
    drag_handle: QPushButton


def home_card_metrics(*, compact_empty: bool, compact_card: bool) -> HomeCardMetrics:
    if compact_empty:
        return HomeCardMetrics((16, 11, 16, 11), 6, 132)
    if compact_card:
        return HomeCardMetrics((16, 13, 16, 11), 6, 164)
    return HomeCardMetrics((16, 13, 16, 11), 8)


def create_home_module_card(
    parent: QWidget,
    *,
    module_id: str,
    display_name: str,
    title_text: str | None,
    render_mode: str,
    presentation: str,
    compact_empty: bool,
    compact_card: bool,
    layout_locked: bool,
    event_filter: QObject,
    visual_priority: str,
) -> HomeCardParts:
    metrics = home_card_metrics(
        compact_empty=compact_empty,
        compact_card=compact_card,
    )
    card = QFrame(parent)
    card.setObjectName(f"HomeModuleCard-{module_id}")
    card.setProperty("class", "HomeModuleCard")
    card.setProperty("render_mode", render_mode)
    card.setProperty("presentation", presentation)
    card.setProperty("visual_priority", visual_priority)
    card.setProperty("empty_state", compact_empty)
    card.setProperty("compact_empty", compact_empty)
    if metrics.maximum_height is not None:
        card.setMaximumHeight(metrics.maximum_height)

    layout = QVBoxLayout(card)
    layout.setContentsMargins(*metrics.margins)
    layout.setSpacing(metrics.spacing)
    header_row = QHBoxLayout()
    header_row.setContentsMargins(0, 0, 0, 0)
    header_row.setSpacing(8)
    title = QLabel(title_text or display_name, card)
    title.setProperty("class", "HomeModuleTitle")
    header_row.addWidget(title, 1)

    drag_handle = QPushButton("⋮⋮", card)
    drag_handle.setObjectName(f"HomeModuleDragHandle-{module_id}")
    drag_handle.setProperty("class", "HomeModuleDragHandle")
    drag_handle.setProperty("module_id", module_id)
    drag_handle.setProperty("module_drag_handle", True)
    drag_handle.setCursor(Qt.CursorShape.OpenHandCursor)
    drag_handle.setFixedHeight(HOME_DRAG_HANDLE_HEIGHT)
    drag_handle.setToolTip("拖动位置")
    drag_handle.setVisible(not layout_locked)
    drag_handle.installEventFilter(event_filter)
    header_row.addWidget(drag_handle)
    layout.addLayout(header_row)

    card.setProperty("module_id", module_id)
    card.setProperty("module_drag_surface", True)
    card.setProperty("dragging", False)
    card.setProperty("drop_target", False)
    card.setProperty("resizing", False)
    card.setCursor(
        Qt.CursorShape.ArrowCursor
        if layout_locked
        else Qt.CursorShape.OpenHandCursor
    )
    card.installEventFilter(event_filter)
    return HomeCardParts(card, layout, drag_handle)
