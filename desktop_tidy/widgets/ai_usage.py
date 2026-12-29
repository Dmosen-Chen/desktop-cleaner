"""A local-only usage card. Disk reads and imports run off the GUI thread."""

import os
from datetime import datetime, timezone
from pathlib import Path
from shiboken6 import isValid

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from desktop_tidy.services.token_usage import database_path, import_deepseek, read_usage


class _Result(QObject):
    finished = Signal(object, str)


class _ReadUsage(QRunnable):
    def __init__(self, file: Path | None) -> None:
        super().__init__()
        self.file = file
        self.result = _Result()

    def run(self) -> None:
        path = database_path()
        home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
        message = ""
        try:
            if self.file:
                count = import_deepseek(self.file, path)
                message = f"已核对 {count} 条用量明细"
            data = read_usage(path, home)
        except Exception as exc:
            data, message = None, f"读取失败：{exc}"
        if isValid(self.result):
            self.result.finished.emit(data, message)


class AiUsageWidget(QWidget):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.data = {}
        self.pending = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        toolbar = QHBoxLayout()
        self.period = QComboBox()
        self.period.addItems(["本月", "今日", "累计"])
        self.period.setAccessibleName("用量统计周期")
        self.period.setStyleSheet("QComboBox { color: #e6eff3; background: #30303a; padding: 3px; }"
                                  "QAbstractItemView { color: #e6eff3; background: #30303a; }")
        self.period.currentIndexChanged.connect(self._render)
        toolbar.addWidget(self.period)
        toolbar.addStretch()
        self.refresh = QPushButton("刷新")
        self.refresh.clicked.connect(lambda: self._start())
        toolbar.addWidget(self.refresh)
        layout.addLayout(toolbar)
        table = QGridLayout()
        table.setColumnStretch(1, 1)
        self.values = {}
        for row, (key, title) in enumerate((("codex", "Codex · 本机"), ("deepseek", "DeepSeek · 导入"))):
            caption = QLabel(title)
            caption.setProperty("class", "HomeModuleBody")
            table.addWidget(caption, row, 0)
            label = QLabel("—")
            label.setStyleSheet("font-size: 18px; font-weight: 650; color: #f5edf4;")
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.values[key] = label
            table.addWidget(label, row, 1)
        layout.addStretch()
        layout.addLayout(table)
        layout.addStretch()
        self.status = QLabel("准备读取用量")
        self.status.setWordWrap(True)
        self.status.setProperty("class", "HomeMuted")
        layout.addWidget(self.status)
        self.import_button = QPushButton("导入 DeepSeek 明细…")
        self.import_button.clicked.connect(self._import)
        layout.addWidget(self.import_button)
        for button in (self.refresh, self.import_button):
            button.setProperty("class", "HomeInlineButton")
        self.timer = QTimer(self)
        self.timer.setInterval(300000)
        self.timer.timeout.connect(self._start)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.timer.start()
        self._start()

    def hideEvent(self, event) -> None:
        self.timer.stop()
        super().hideEvent(event)

    def _import(self) -> None:
        file, _ = QFileDialog.getOpenFileName(self, "导入 DeepSeek 用量明细", "", "用量明细 (*.csv *.zip)")
        if file:
            self._start(Path(file))

    def _start(self, file: Path | None = None) -> None:
        if self.pending:
            return
        self.pending = True
        self.refresh.setEnabled(False)
        self.import_button.setEnabled(False)
        self.status.setText("正在导入…" if file else "正在读取本机记录…")
        job = _ReadUsage(file)
        job.result.finished.connect(self._finish)
        QThreadPool.globalInstance().start(job)

    @Slot(object, str)
    def _finish(self, data, message: str) -> None:
        self.pending = False
        self.refresh.setEnabled(True)
        self.import_button.setEnabled(True)
        if data is not None:
            self.data = data
            self._render()
            message = (message + " · " if message else "") + "Token · 按 UTC 日期统计 · 更新于 " + datetime.now().strftime("%H:%M")
        self.status.setText(message)
        self.status.setToolTip(message)

    def _render(self) -> None:
        today = datetime.now(timezone.utc).date().isoformat()
        prefix = (today[:7], today, "")[self.period.currentIndex()]
        for key, label in self.values.items():
            days = self.data.get(key) or {}
            if days:
                count = sum(n for day, n in days.items() if day.startswith(prefix))
                label.setText(f"{count:,}")
                label.setToolTip(f"{count:,} Token · 记录日期 {min(days)} 至 {max(days)}（UTC）")
            else:
                label.setText("待导入" if key == "deepseek" else "暂无记录")
                label.setToolTip("")
