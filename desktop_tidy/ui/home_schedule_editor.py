"""Structured editor for Home schedule events and tasks."""

from __future__ import annotations

from datetime import date
from uuid import uuid4

from PySide6.QtCore import QDate, QTime, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from desktop_tidy.widgets.home_schedule import normalize_schedule_entries


class HomeScheduleEditorRow(QWidget):
    remove_requested = Signal(object)

    def __init__(self, payload: dict[str, object], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.entry_id = str(payload.get("id") or uuid4().hex)

        self.kind_combo = QComboBox(self)
        self.kind_combo.addItem("日程", "event")
        self.kind_combo.addItem("待办", "task")
        self.kind_combo.setObjectName(f"HomeScheduleKind-{self.entry_id}")

        self.date_edit = QDateEdit(self)
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("yyyy-MM-dd")
        self.date_edit.setObjectName(f"HomeScheduleDate-{self.entry_id}")

        self.start_edit = QTimeEdit(self)
        self.start_edit.setDisplayFormat("HH:mm")
        self.start_edit.setObjectName(f"HomeScheduleStart-{self.entry_id}")
        self.end_edit = QTimeEdit(self)
        self.end_edit.setDisplayFormat("HH:mm")
        self.end_edit.setObjectName(f"HomeScheduleEnd-{self.entry_id}")

        self.title_edit = QLineEdit(self)
        self.title_edit.setPlaceholderText("标题")
        self.title_edit.setObjectName(f"HomeScheduleTitle-{self.entry_id}")

        self.color_combo = QComboBox(self)
        for label, value in (
            ("玫红", "rose"),
            ("蓝色", "blue"),
            ("绿色", "green"),
            ("琥珀", "amber"),
            ("灰色", "slate"),
        ):
            self.color_combo.addItem(label, value)
        self.color_combo.setObjectName(f"HomeScheduleColor-{self.entry_id}")

        self.alert_combo = QComboBox(self)
        for label, value in (
            ("不提醒", None),
            ("准时", 0),
            ("提前 5 分钟", 5),
            ("提前 10 分钟", 10),
            ("提前 30 分钟", 30),
        ):
            self.alert_combo.addItem(label, value)
        self.alert_combo.setObjectName(f"HomeScheduleAlert-{self.entry_id}")

        remove_button = QPushButton("删除", self)
        remove_button.setObjectName(f"HomeScheduleRemove-{self.entry_id}")
        remove_button.clicked.connect(lambda: self.remove_requested.emit(self))

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(6)
        layout.addWidget(self.kind_combo)
        layout.addWidget(self.date_edit)
        layout.addWidget(self.start_edit)
        layout.addWidget(self.end_edit)
        layout.addWidget(self.title_edit, 1)
        layout.addWidget(self.color_combo)
        layout.addWidget(self.alert_combo)
        layout.addWidget(remove_button)

        self._set_payload(payload)
        self.kind_combo.currentIndexChanged.connect(self._sync_kind_controls)
        self._sync_kind_controls()

    def _set_payload(self, payload: dict[str, object]) -> None:
        kind = "event" if payload.get("kind") == "event" else "task"
        self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(kind)))
        parsed_date = QDate.fromString(str(payload.get("date") or date.today()), "yyyy-MM-dd")
        self.date_edit.setDate(parsed_date if parsed_date.isValid() else QDate.currentDate())
        start = QTime.fromString(str(payload.get("start_time") or "09:00"), "HH:mm")
        end = QTime.fromString(str(payload.get("end_time") or "10:00"), "HH:mm")
        self.start_edit.setTime(start if start.isValid() else QTime(9, 0))
        self.end_edit.setTime(end if end.isValid() else QTime(10, 0))
        self.title_edit.setText(str(payload.get("title") or ""))
        color_index = self.color_combo.findData(str(payload.get("color") or "rose"))
        self.color_combo.setCurrentIndex(max(0, color_index))
        alert_index = self.alert_combo.findData(payload.get("alert_minutes"))
        self.alert_combo.setCurrentIndex(max(0, alert_index))

    def _sync_kind_controls(self) -> None:
        is_event = self.kind_combo.currentData() == "event"
        for control in (self.start_edit, self.end_edit, self.color_combo, self.alert_combo):
            control.setVisible(is_event)

    def payload(self) -> dict[str, object]:
        title = self.title_edit.text().strip()
        if not title:
            raise ValueError("日程标题不能为空。")
        kind = str(self.kind_combo.currentData())
        result: dict[str, object] = {
            "id": self.entry_id,
            "kind": kind,
            "date": self.date_edit.date().toString("yyyy-MM-dd"),
            "title": title,
            "color": str(self.color_combo.currentData() or "slate"),
            "done": False,
        }
        if kind == "event":
            start = self.start_edit.time().toString("HH:mm")
            end = self.end_edit.time().toString("HH:mm")
            if end <= start:
                raise ValueError(f"“{title}”的结束时间必须晚于开始时间。")
            result.update(
                start_time=start,
                end_time=end,
                alert_minutes=self.alert_combo.currentData(),
            )
        return result


class HomeScheduleEditor(QWidget):
    """Owns schedule rows and exposes validated, schema-ready entries."""

    MAX_ENTRIES = 20
    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HomeScheduleEditor")
        self._rows: list[HomeScheduleEditorRow] = []

        self._rows_host = QWidget(self)
        self._rows_layout = QVBoxLayout(self._rows_host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(4)
        self._rows_layout.addStretch(1)

        scroll = QScrollArea(self)
        scroll.setObjectName("HomeScheduleRowsScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedHeight(190)
        scroll.viewport().setStyleSheet("background: transparent;")
        self._rows_host.setStyleSheet("background: transparent;")
        scroll.setWidget(self._rows_host)
        self._rows_scroll = scroll

        self.status_label = QLabel("", self)
        self.status_label.setObjectName("HomeScheduleEditorStatus")
        self.status_label.setWordWrap(True)
        add_button = QPushButton("添加日程或待办", self)
        add_button.setObjectName("HomeScheduleAddButton")
        add_button.clicked.connect(self.add_entry)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(scroll)
        layout.addWidget(self.status_label)
        layout.addWidget(add_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )

    def rows(self) -> tuple[HomeScheduleEditorRow, ...]:
        return tuple(self._rows)

    def set_entries(self, entries: list[object]) -> None:
        for row in list(self._rows):
            self._remove_row(row)
        normalized = normalize_schedule_entries(entries)
        for entry in normalized[: self.MAX_ENTRIES]:
            self._append_row(entry)
        self.status_label.clear()

    def add_entry(self, *, kind: str = "event") -> HomeScheduleEditorRow | None:
        if len(self._rows) >= self.MAX_ENTRIES:
            self.status_label.setText("最多添加 20 项日程或待办。")
            return None
        payload: dict[str, object] = {
            "id": uuid4().hex,
            "kind": kind,
            "date": date.today().isoformat(),
            "title": "",
            "color": "rose" if kind == "event" else "slate",
            "alert_minutes": None,
        }
        row = self._append_row(payload)
        row.title_edit.setFocus()
        return row

    def entries(self) -> list[dict[str, object]]:
        try:
            payloads = [row.payload() for row in self._rows]
        except ValueError as exc:
            self.status_label.setText(str(exc))
            raise
        self.status_label.clear()
        return payloads

    def _append_row(self, payload: dict[str, object]) -> HomeScheduleEditorRow:
        row = HomeScheduleEditorRow(payload, self._rows_host)
        row.remove_requested.connect(self._remove_row)
        row.kind_combo.currentIndexChanged.connect(lambda *_args: self.changed.emit())
        row.date_edit.dateChanged.connect(lambda *_args: self.changed.emit())
        row.start_edit.timeChanged.connect(lambda *_args: self.changed.emit())
        row.end_edit.timeChanged.connect(lambda *_args: self.changed.emit())
        row.title_edit.textChanged.connect(lambda *_args: self.changed.emit())
        row.color_combo.currentIndexChanged.connect(lambda *_args: self.changed.emit())
        row.alert_combo.currentIndexChanged.connect(lambda *_args: self.changed.emit())
        self._rows.append(row)
        self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
        self.changed.emit()
        return row

    def _remove_row(self, row: HomeScheduleEditorRow) -> None:
        if row not in self._rows:
            return
        self._rows.remove(row)
        self._rows_layout.removeWidget(row)
        row.deleteLater()
        self.changed.emit()
