"""Shared, restrained building blocks for the settings surface."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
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


class SettingsNavigationDelegate(QStyledItemDelegate):
    """Paints grouped navigation without inserting non-page list rows."""

    def sizeHint(self, option: QStyleOptionViewItem, index) -> QSize:  # type: ignore[no-untyped-def]
        category = str(index.data(SETTINGS_NAV_CATEGORY_ROLE) or "")
        return QSize(0, 58 if category else 38)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index) -> None:  # type: ignore[no-untyped-def]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        category = str(index.data(SETTINGS_NAV_CATEGORY_ROLE) or "")
        item_rect = option.rect.adjusted(6, 2, -6, -2)
        if category:
            category_rect = item_rect.adjusted(8, 1, -4, -(item_rect.height() - 17))
            painter.setPen(QColor(157, 164, 178))
            font = painter.font()
            font.setPointSize(max(8, font.pointSize() - 1))
            painter.setFont(font)
            painter.drawText(
                category_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                category,
            )
            item_rect.setTop(item_rect.top() + 20)

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(
                QColor(217, 154, 189, 46) if selected else QColor(255, 255, 255, 18)
            )
            painter.drawRoundedRect(item_rect, 7, 7)

        painter.setPen(QColor(248, 250, 252) if selected else QColor(215, 219, 227))
        font = painter.font()
        font.setPointSize(max(9, font.pointSize()))
        font.setBold(selected)
        painter.setFont(font)
        painter.drawText(
            item_rect.adjusted(10, 0, -8, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            str(index.data(Qt.ItemDataRole.DisplayRole) or ""),
        )

        if option.state & QStyle.StateFlag.State_HasFocus:
            painter.setPen(QColor(232, 190, 214, 170))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(item_rect.adjusted(1, 1, -1, -1), 7, 7)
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
        layout.setSpacing(2)
        layout.addWidget(title_label)
        layout.addWidget(description_label)


class SettingsSection(QFrame):
    """One top-level settings section; nested card surfaces are intentionally avoided."""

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
        self.content_layout.setContentsMargins(14, 12, 14, 14)
        self.content_layout.setSpacing(8)

        title_label = QLabel(title, self)
        title_label.setObjectName("SettingsSectionTitle")
        self.content_layout.addWidget(title_label)
        if description:
            description_label = QLabel(description, self)
            description_label.setObjectName("SettingsSectionDescription")
            description_label.setWordWrap(True)
            self.content_layout.addWidget(description_label)


class SettingsActionBar(QFrame):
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
        layout.setContentsMargins(14, 7, 10, 7)
        layout.setSpacing(8)
        layout.addWidget(self.status_label)
        layout.addStretch(1)
        layout.addWidget(self.discard_button)
        layout.addWidget(self.apply_button)

    def set_state(self, state: str, message: str) -> None:
        self.status_label.setText(message)
        self.status_label.setProperty("state", state)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        dirty = state == "dirty"
        self.discard_button.setEnabled(dirty)
        self.apply_button.setEnabled(dirty)

