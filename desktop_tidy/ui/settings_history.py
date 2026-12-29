"""Compact list/detail presentation for saved panel layouts."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QIcon, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class HistoryListRow(QFrame):
    selected = Signal(object)
    restore_requested = Signal(str)

    def __init__(
        self,
        snapshot: object,
        icon: QIcon,
        preview_size: QSize,
        preview_tab_names: list[str],
        reason_label: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.snapshot = snapshot
        self.snapshot_id = str(getattr(snapshot, "id", ""))
        self.preview_tab_names = list(preview_tab_names)
        self.setObjectName("HistoryListRow")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        preview = QLabel(self)
        preview.setObjectName("HistoryRowPreview")
        preview.setFixedSize(preview_size)
        preview.setPixmap(icon.pixmap(preview_size))
        preview.setScaledContents(True)

        created_at = str(getattr(snapshot, "created_at", ""))
        group_count = int(getattr(snapshot, "group_count", 0) or 0)
        tab_count = int(getattr(snapshot, "tab_count", 0) or 0)
        title = QLabel(reason_label, self)
        title.setObjectName("HistoryRowTitle")
        timestamp = QLabel(created_at.replace("T", " "), self)
        timestamp.setObjectName("HistoryRowTimestamp")
        summary = QLabel(f"{group_count} 个面板 · {tab_count} 个标签", self)
        summary.setObjectName("HistoryRowSummary")

        text_layout = QVBoxLayout()
        text_layout.setContentsMargins(0, 2, 0, 2)
        text_layout.setSpacing(3)
        text_layout.addWidget(title)
        text_layout.addWidget(timestamp)
        text_layout.addWidget(summary)
        text_layout.addStretch(1)

        self.restore_button = QPushButton("恢复", self)
        self.restore_button.setObjectName("HistoryRowRestoreButton")
        self.restore_button.setProperty("variant", "secondary")
        self.restore_button.clicked.connect(
            lambda: self.restore_requested.emit(self.snapshot_id)
        )

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 9, 10, 9)
        layout.setSpacing(12)
        layout.addWidget(preview)
        layout.addLayout(text_layout, 1)
        layout.addWidget(self.restore_button, alignment=Qt.AlignmentFlag.AlignVCenter)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.snapshot)
        super().mousePressEvent(event)


class HistoryDetailPane(QFrame):
    restore_requested = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HistoryDetailPane")
        self._snapshot_id = ""

        self.title_label = QLabel("选择一条历史记录", self)
        self.title_label.setObjectName("HistoryDetailTitle")
        self.meta_label = QLabel("查看布局预览和恢复影响。", self)
        self.meta_label.setObjectName("HistoryDetailMeta")
        self.meta_label.setWordWrap(True)
        self.tags_label = QLabel("", self)
        self.tags_label.setObjectName("HistoryDetailTags")
        self.tags_label.setWordWrap(True)
        self.preview_label = QLabel(self)
        self.preview_label.setObjectName("HistoryDetailPreview")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(320, 180)
        self.preview_label.setMaximumHeight(320)
        self.preview_label.setScaledContents(True)
        self.restore_button = QPushButton("恢复此布局", self)
        self.restore_button.setObjectName("HistoryDetailRestoreButton")
        self.restore_button.setProperty("variant", "primary")
        self.restore_button.setEnabled(False)
        self.restore_button.clicked.connect(self._emit_restore)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(8)
        layout.addWidget(self.title_label)
        layout.addWidget(self.meta_label)
        layout.addWidget(self.tags_label)
        layout.addWidget(self.preview_label)
        layout.addWidget(
            self.restore_button,
            alignment=Qt.AlignmentFlag.AlignLeft,
        )

    def set_snapshot(
        self,
        snapshot: object,
        icon: QIcon,
        preview_size: QSize,
        reason_label: str,
        preview_tab_names: list[str],
    ) -> None:
        self._snapshot_id = str(getattr(snapshot, "id", ""))
        created_at = str(getattr(snapshot, "created_at", "")).replace("T", " ")
        group_count = int(getattr(snapshot, "group_count", 0) or 0)
        tab_count = int(getattr(snapshot, "tab_count", 0) or 0)
        tabs = "、".join(preview_tab_names[:5]) or "没有可显示的标签"
        self.title_label.setText(reason_label)
        self.meta_label.setText(
            f"{created_at}\n{group_count} 个面板 · {tab_count} 个标签"
        )
        self.tags_label.setText(f"标签：{tabs}")
        self.preview_label.setPixmap(icon.pixmap(preview_size))
        self.restore_button.setEnabled(bool(self._snapshot_id))

    def clear_snapshot(self) -> None:
        self._snapshot_id = ""
        self.title_label.setText("暂无历史记录")
        self.meta_label.setText("保存面板布局后，可在这里查看并恢复。")
        self.tags_label.clear()
        self.preview_label.clear()
        self.restore_button.setEnabled(False)

    def _emit_restore(self) -> None:
        if self._snapshot_id:
            self.restore_requested.emit(self._snapshot_id)

