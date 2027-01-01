"""Shared visual structure for Home dashboard module cards."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

HOME_CARD_TITLE_FONT_SIZE = 15
HOME_MUTED_FONT_SIZE = 12
HOME_INLINE_BUTTON_HEIGHT = 32
HOME_DRAG_HANDLE_HEIGHT = 22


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


def home_card_metrics(
    *,
    compact_empty: bool,
    compact_card: bool,
    density: str = "normal",
) -> HomeCardMetrics:
    if compact_empty:
        metrics = HomeCardMetrics((18, 12, 18, 12), 8, 132)
    elif compact_card:
        metrics = HomeCardMetrics((18, 15, 18, 13), 8, 164)
    else:
        metrics = HomeCardMetrics((18, 15, 18, 15), 10)
    if density == "compact":
        left, top, right, bottom = metrics.margins
        metrics = HomeCardMetrics(
            (max(10, left - 2), max(8, top - 3), max(10, right - 2), max(8, bottom - 3)),
            max(4, metrics.spacing - 2),
            metrics.maximum_height,
        )
    elif density == "comfortable":
        left, top, right, bottom = metrics.margins
        metrics = HomeCardMetrics(
            (left + 2, top + 3, right + 2, bottom + 3),
            metrics.spacing + 2,
            metrics.maximum_height,
        )
    return metrics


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
    density: str = "normal",
) -> HomeCardParts:
    metrics = home_card_metrics(
        compact_empty=compact_empty,
        compact_card=compact_card,
        density=density,
    )
    card = QFrame(parent)
    card.setObjectName(f"HomeModuleCard-{module_id}")
    card.setProperty("class", "HomeModuleCard")
    card.setProperty("render_mode", render_mode)
    card.setProperty("presentation", presentation)
    card.setProperty("visual_priority", visual_priority)
    card.setProperty("empty_state", compact_empty)
    card.setProperty("compact_empty", compact_empty)
    card.setProperty("card_accent", "")
    card.setProperty("card_opacity", "")
    card.setProperty("card_radius", "")
    card.setProperty("card_density", "")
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
