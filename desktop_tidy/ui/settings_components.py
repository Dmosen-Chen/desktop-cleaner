"""Shared, restrained building blocks for the settings surface."""

from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)


SETTINGS_CONTENT_MAX_WIDTH = 1080
SETTINGS_COMPACT_BREAKPOINT = 900
SETTINGS_NAV_CATEGORY_ROLE = Qt.ItemDataRole.UserRole.value + 200
SETTINGS_ACCENT_COLOR = "#2aa8ff"


_NAV_ICON_KINDS = {
    "面板": "grid",
    "主标签页设置": "home",
    "功能面板": "widget",
    "分类规则": "rules",
    "面板历史": "history",
    "诊断与恢复": "shield",
    "其他": "gear",
}


def _draw_nav_icon(painter: QPainter, kind: str, rect: QRect, color: QColor) -> None:
    """Draw a small line icon aligned with the S7 navigation treatment."""
    painter.save()
    pen = QPen(color)
    pen.setWidth(1)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    x, y = rect.x(), rect.y()

    def segments(points: list[tuple[int, int]]) -> None:
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            painter.drawLine(x + x1, y + y1, x + x2, y + y2)

    if kind == "grid":
        for dx in (0, 9):
            for dy in (0, 9):
                painter.drawRect(x + dx, y + dy, 7, 7)
    elif kind == "home":
        segments([(0, 8), (8, 1), (16, 8)])
        painter.drawRect(x + 3, y + 7, 10, 9)
    elif kind == "widget":
        painter.drawRect(x + 1, y + 1, 14, 14)
        painter.drawRect(x + 5, y + 5, 6, 6)
    elif kind == "rules":
        painter.drawLine(x + 2, y + 4, x + 15, y + 4)
        painter.drawLine(x + 2, y + 8, x + 15, y + 8)
        painter.drawLine(x + 2, y + 12, x + 11, y + 12)
        painter.setBrush(color)
        painter.drawEllipse(x + 12, y + 10, 4, 4)
    elif kind == "history":
        painter.drawEllipse(x + 1, y + 1, 14, 14)
        segments([(8, 4), (8, 8), (11, 10)])
    elif kind == "shield":
        segments([(8, 1), (15, 3), (15, 9), (8, 15), (1, 9), (1, 3), (8, 1)])
    else:
        painter.drawEllipse(x + 5, y + 5, 6, 6)
        for angle in (0, 90, 180, 270):
            r = math.radians(angle)
            painter.drawLine(
                x + 8 + int(6 * math.cos(r)),
                y + 8 + int(6 * math.sin(r)),
                x + 8 + int(8 * math.cos(r)),
                y + 8 + int(8 * math.sin(r)),
            )
    painter.restore()


class SettingsNavigationDelegate(QStyledItemDelegate):
    """Paints grouped navigation with an S7-style accent rail and line icons."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # type: ignore[no-untyped-def]
        category = str(index.data(SETTINGS_NAV_CATEGORY_ROLE) or "")
        return QSize(0, 56 if category else 40)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # type: ignore[no-untyped-def]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        category = str(index.data(SETTINGS_NAV_CATEGORY_ROLE) or "")
        item_rect = option.rect.adjusted(8, 1, -8, -1)
        if category:
            if index.row() > 0:
                line_color = QColor(255, 255, 255, 16)
                painter.setPen(QPen(line_color, 1))
                painter.drawLine(
                    option.rect.left() + 12,
                    option.rect.top() + 1,
                    option.rect.right() - 12,
                    option.rect.top() + 1,
                )
            category_rect = item_rect.adjusted(8, 8, -4, -(item_rect.height() - 24))
            painter.setPen(QColor("#76879c"))
            font = painter.font()
            font.setPointSize(max(8, font.pointSize() - 1))
            painter.setFont(font)
            painter.drawText(
                category_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                category,
            )
            item_rect.setTop(item_rect.top() + 22)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 18) if selected else QColor(255, 255, 255, 10))
            painter.drawRoundedRect(item_rect, 6, 6)
        if selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(SETTINGS_ACCENT_COLOR))
            painter.drawRoundedRect(
                QRect(item_rect.left(), item_rect.top() + 6, 3, item_rect.height() - 12),
                1.5,
                1.5,
            )

        label = str(index.data(Qt.ItemDataRole.DisplayRole) or "")
        icon_color = (
            QColor("#eaf4ff") if selected else QColor("#b9c7d8")
        )
        _draw_nav_icon(
            painter,
            _NAV_ICON_KINDS.get(label, "widget"),
            QRect(item_rect.left() + 11, item_rect.center().y() - 8, 16, 16),
            icon_color,
        )
        painter.setPen(QColor("#f2f6fb") if selected else QColor("#dbe4f0"))
        font = painter.font()
        font.setPointSize(max(9, font.pointSize()))
        font.setBold(selected)
        painter.setFont(font)
        painter.drawText(
            item_rect.adjusted(37, 0, -8, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            label,
        )

        painter.restore()


class SettingsPageHeader(QWidget):
    def __init__(self, title: str, description: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsPageHeader")
        title_label = QLabel(title, self)
        title_label.setObjectName("SettingsPageTitle")
        description_label = QLabel(description, self)
        description_label.setObjectName("SettingsPageDescription")
        description_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 4)
        layout.setSpacing(3)
        layout.addWidget(title_label)
        layout.addWidget(description_label)


class SettingsSection(QFrame):
    """One top-level settings card; nested groups use hairline separators."""

    def __init__(
        self,
        title: str,
        description: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsSection")
        self.setProperty("settingsSection", True)
        self.content_layout = QVBoxLayout(self)
        self.content_layout.setContentsMargins(16, 13, 16, 14)
        self.content_layout.setSpacing(6)

        title_label = QLabel(title, self)
        title_label.setObjectName("SettingsSectionTitle")
        self.content_layout.addWidget(title_label)
        if description:
            description_label = QLabel(description, self)
            description_label.setObjectName("SettingsSectionDescription")
            description_label.setWordWrap(True)
            self.content_layout.addWidget(description_label)


class SettingsActionBar(QFrame):
    """Compact floating confirmation bar, shown only while changes are pending."""

    apply_clicked = Signal()
    discard_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SettingsActionBar")
        self.setMinimumHeight(52)

        self.status_label = QLabel("没有未应用的更改", self)
        self.status_label.setObjectName("SettingsStatusLabel")
        self.status_label.setProperty("state", "clean")

        self.discard_button = QPushButton("撤销更改", self)
        self.discard_button.setObjectName("SettingsDiscardButton")
        self.discard_button.setProperty("variant", "secondary")
        self.discard_button.setEnabled(False)
        self.discard_button.clicked.connect(self.discard_clicked.emit)

        self.apply_button = QPushButton("应用", self)
        self.apply_button.setObjectName("SettingsSaveButton")
        self.apply_button.setProperty("variant", "primary")
        self.apply_button.setEnabled(False)
        self.apply_button.clicked.connect(self.apply_clicked.emit)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 10, 8)
        layout.setSpacing(8)
        layout.addWidget(self.status_label)
        layout.addSpacing(10)
        layout.addWidget(self.discard_button)
        layout.addWidget(self.apply_button)
        self.setVisible(False)

    def set_state(self, state: str, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setProperty("state", state)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        dirty = state == "dirty"
        self.discard_button.setEnabled(dirty)
        self.apply_button.setEnabled(dirty)
        self.setVisible(state in {"dirty", "error"})
