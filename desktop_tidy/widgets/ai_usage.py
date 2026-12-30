"""A local-only usage card. Disk reads and imports run off the GUI thread."""

import os
from datetime import datetime, timezone
from pathlib import Path
from shiboken6 import isValid

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, Slot
from PySide6.QtGui import QFont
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
        self.period.setObjectName("UsagePeriod")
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
        total_row = QHBoxLayout()
        total_caption = QLabel("已记录合计")
        total_caption.setProperty("class", "HomeModuleBody")
        total_row.addWidget(total_caption)
        total_row.addStretch()
        self.total = QLabel("—")
        reading = QFont(self.font())
        reading.setPointSizeF(max(15, reading.pointSizeF() * 1.6))
        reading.setWeight(QFont.Weight.DemiBold)
        self.total.setFont(reading)
        self.total.setProperty("class", "HomeReading")
        total_row.addWidget(self.total)
        layout.addLayout(total_row)
        quota_row = QHBoxLayout()
        quota_row.setSpacing(6)
        quota_caption = QLabel("周额度剩余")
        quota_caption.setProperty("class", "HomeModuleBody")
        quota_row.addWidget(quota_caption)
        self.quota = QLabel("—")
        quota_font = QFont(self.font())
        quota_font.setPointSizeF(max(12, quota_font.pointSizeF() * 1.2))
        quota_font.setWeight(QFont.Weight.DemiBold)
        self.quota.setFont(quota_font)
        self.quota.setProperty("class", "HomeReading")
        quota_row.addWidget(self.quota)
        quota_row.addStretch()
        self.quota_reset = QLabel("")
        self.quota_reset.setProperty("class", "HomeMuted")
        quota_row.addWidget(self.quota_reset)
        layout.addLayout(quota_row)
        table = QGridLayout()
        table.setColumnStretch(1, 1)
        self.values = {}
        for row, (key, title) in enumerate((("codex", "Codex · 本机"), ("deepseek", "DeepSeek · 导入"))):
            caption = QLabel(title)
            caption.setProperty("class", "HomeModuleBody")
            table.addWidget(caption, row, 0)
            label = QLabel("—")
            label.setProperty("class", "HomeModuleBody")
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
        layout.addWidget(self.import_button, alignment=Qt.AlignmentFlag.AlignLeft)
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

    def _render_quota(self) -> None:
        limits = self.data.get("limits") or {}
        weekly = limits.get("weekly") or {}
        used = weekly.get("used_percent")
        if not isinstance(used, (int, float)):
            self.quota.setText("—")
            self.quota_reset.setText("等待 Codex 记录")
            self.quota.setToolTip("打开一次 Codex CLI 后会自动记录订阅额度")
            self.quota_reset.setToolTip("")
            return
        remaining = max(0.0, min(100.0, 100.0 - float(used)))
        self.quota.setText(f"{remaining:g}%")
        resets_at = weekly.get("resets_at")
        if isinstance(resets_at, (int, float)):
            reset = datetime.fromtimestamp(resets_at)
            seconds = (reset - datetime.now()).total_seconds()
            relative = (f"{int(seconds // 86400)} 天后" if seconds >= 86400
                        else f"{int(seconds // 3600)} 小时后" if seconds >= 3600 else "即将重置")
            self.quota_reset.setText(f"重置 {reset.strftime('%m/%d %H:%M')}")
            self.quota_reset.setToolTip(f"周额度重置：{reset.strftime('%Y-%m-%d %H:%M')}（{relative}）")
        else:
            self.quota_reset.setText("")
            self.quota_reset.setToolTip("")
        extra: list[str] = []
        five = limits.get("five_hour") or {}
        five_used = five.get("used_percent")
        if isinstance(five_used, (int, float)):
            five_text = f"5 小时额度剩余 {max(0.0, 100.0 - float(five_used)):g}%"
            five_reset = five.get("resets_at")
            if isinstance(five_reset, (int, float)):
                five_text += f"，重置 {datetime.fromtimestamp(five_reset).strftime('%m/%d %H:%M')}"
            extra.append(five_text)
        if limits.get("credits") not in (None, "", "0"):
            extra.append(f"额外额度余额 {limits['credits']}")
        extra.append("来自本机 Codex 会话日志，随每次请求刷新")
        self.quota.setToolTip(f"Codex {limits.get('plan_type') or '订阅'} 周额度 · 已用 {used:g}%\n" + "\n".join(extra))

    def _render(self) -> None:
        self._render_quota()
        today = datetime.now(timezone.utc).date().isoformat()
        prefix = (today[:7], today, "")[self.period.currentIndex()]
        combined = 0
        for key, label in self.values.items():
            days = self.data.get(key) or {}
            if days:
                count = sum(n for day, n in days.items() if day.startswith(prefix))
                combined += count
                label.setText(f"{count:,}")
                label.setToolTip(f"{count:,} Token · 记录日期 {min(days)} 至 {max(days)}（UTC）")
            else:
                label.setText("待导入" if key == "deepseek" else "暂无记录")
                label.setToolTip("")
        text = f"{combined:,}" if any(self.data.values()) else "—"
        self.total.setText(text)
        self.total.setAccessibleName(f"{self.period.currentText()}已记录 Token 合计：{text}")
