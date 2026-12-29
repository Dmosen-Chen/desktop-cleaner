"""Structured bookmark editor used by Home settings."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class HomeBookmarksEditor(QWidget):
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HomeBookmarksEditor")
        self._loading = False

        self.list_widget = QListWidget(self)
        self.list_widget.setObjectName("HomeBookmarksList")
        self.list_widget.setMinimumHeight(112)
        self.list_widget.currentItemChanged.connect(self._load_selected)

        self.name_edit = QLineEdit(self)
        self.name_edit.setObjectName("HomeBookmarkNameInput")
        self.name_edit.setProperty("settingsIgnoreDirty", True)
        self.name_edit.setPlaceholderText("名称")
        self.url_edit = QLineEdit(self)
        self.url_edit.setObjectName("HomeBookmarkUrlInput")
        self.url_edit.setProperty("settingsIgnoreDirty", True)
        self.url_edit.setPlaceholderText("https://example.com")
        self.add_button = QPushButton("添加", self)
        self.add_button.setObjectName("HomeBookmarkAddButton")
        self.add_button.clicked.connect(self._add_or_update)
        self.delete_button = QPushButton("删除", self)
        self.delete_button.setObjectName("HomeBookmarkDeleteButton")
        self.delete_button.setProperty("variant", "secondary")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self._delete_selected)
        self.status_label = QLabel("", self)
        self.status_label.setObjectName("HomeBookmarkStatus")

        editor_row = QHBoxLayout()
        editor_row.setContentsMargins(0, 0, 0, 0)
        editor_row.setSpacing(6)
        editor_row.addWidget(self.name_edit, 2)
        editor_row.addWidget(self.url_edit, 3)
        editor_row.addWidget(self.add_button)
        editor_row.addWidget(self.delete_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self.list_widget)
        layout.addLayout(editor_row)
        layout.addWidget(self.status_label)

    def set_bookmarks(self, bookmarks: list[object]) -> None:
        self._loading = True
        self.list_widget.clear()
        for item in bookmarks[:50]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title") or "").strip()
            url = str(item.get("url") or "").strip()
            if not url:
                continue
            self._append_item(title or url, url)
        self.list_widget.setCurrentRow(-1)
        self._clear_editor()
        self._loading = False

    def bookmarks(self) -> list[dict[str, str]]:
        result: list[dict[str, str]] = []
        for index in range(self.list_widget.count()):
            item = self.list_widget.item(index)
            payload = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(payload, dict):
                result.append(
                    {
                        "title": str(payload.get("title") or ""),
                        "url": str(payload.get("url") or ""),
                    }
                )
        return result

    def _append_item(self, title: str, url: str) -> QListWidgetItem:
        item = QListWidgetItem(f"{title}\n{url}")
        item.setData(Qt.ItemDataRole.UserRole, {"title": title, "url": url})
        item.setToolTip(url)
        self.list_widget.addItem(item)
        return item

    def _add_or_update(self) -> None:
        title = " ".join(self.name_edit.text().split())
        url = self.url_edit.text().strip()
        if not url:
            self.status_label.setText("请输入收藏地址。")
            self.url_edit.setFocus()
            return
        title = title or url
        current = self.list_widget.currentItem()
        if current is None:
            current = self._append_item(title, url)
        else:
            current.setText(f"{title}\n{url}")
            current.setData(Qt.ItemDataRole.UserRole, {"title": title, "url": url})
            current.setToolTip(url)
        self.status_label.clear()
        self.list_widget.setCurrentItem(current)
        self.changed.emit()

    def _delete_selected(self) -> None:
        row = self.list_widget.currentRow()
        if row < 0:
            return
        self.list_widget.takeItem(row)
        self._clear_editor()
        self.changed.emit()

    def _load_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        if current is None:
            self._clear_editor()
            return
        payload = current.data(Qt.ItemDataRole.UserRole)
        payload = payload if isinstance(payload, dict) else {}
        self.name_edit.setText(str(payload.get("title") or ""))
        self.url_edit.setText(str(payload.get("url") or ""))
        self.add_button.setText("更新")
        self.delete_button.setEnabled(True)

    def _clear_editor(self) -> None:
        self.name_edit.clear()
        self.url_edit.clear()
        self.add_button.setText("添加")
        self.delete_button.setEnabled(False)
        self.status_label.clear()

