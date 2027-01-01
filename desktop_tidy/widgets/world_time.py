"""World clocks and a date-aware meeting time comparison."""

from PySide6.QtCore import QDateTime, QTime, QTimeZone, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFrame, QHBoxLayout,
    QLabel, QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)


CITIES = {
    "北京": "Asia/Shanghai", "香港": "Asia/Hong_Kong", "东京": "Asia/Tokyo",
    "新加坡": "Asia/Singapore", "新德里": "Asia/Kolkata", "迪拜": "Asia/Dubai",
    "内罗毕": "Africa/Nairobi", "伦敦": "Europe/London", "巴黎": "Europe/Paris",
    "柏林": "Europe/Berlin", "斯德哥尔摩": "Europe/Stockholm", "纽约": "America/New_York",
    "芝加哥": "America/Chicago", "洛杉矶": "America/Los_Angeles", "悉尼": "Australia/Sydney",
}
DEFAULT_CITIES = ["北京", "伦敦", "纽约"]


def local_time(instant: QDateTime, city: str) -> QDateTime:
    return instant.toTimeZone(QTimeZone(CITIES[city].encode()))


def date_label(instant: QDateTime, base: QDateTime) -> str:
    delta = base.date().daysTo(instant.date())
    return {0: "当天", -1: "前一天", 1: "次日"}.get(delta, instant.toString("MM-dd"))


class WorldTimeWidget(QWidget):
    cities_changed = Signal(list)

    def __init__(self, cities: object, parent: QWidget) -> None:
        super().__init__(parent)
        valid = list(dict.fromkeys(c for c in cities if isinstance(c, str) and c in CITIES)) if isinstance(cities, list) else []
        self.cities = valid[:3] if len(valid) >= 3 else DEFAULT_CITIES.copy()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        clocks = QHBoxLayout()
        clocks.setSpacing(14)
        self.labels = []
        for index, _ in enumerate(self.cities):
            if index:
                divider = QFrame(self)
                divider.setObjectName("HomeWorldDivider")
                divider.setFixedWidth(1)
                divider.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
                clocks.addWidget(divider)
            column = QVBoxLayout()
            column.setSpacing(2)
            name, time, offset, day = QLabel(), QLabel(), QLabel(), QLabel()
            name.setProperty("class", "HomeWorldCity")
            if index == 0:
                name.setProperty("base_city", True)
            reading = QFont(self.font())
            reading.setPointSizeF(max(15, reading.pointSizeF() * 1.6))
            reading.setWeight(QFont.Weight.DemiBold)
            time.setFont(reading)
            time.setProperty("class", "HomeReading")
            offset.setProperty("class", "HomeModuleBody")
            day.setProperty("class", "HomeMuted")
            for label in (name, time, offset, day):
                column.addWidget(label)
            clocks.addLayout(column, 1)
            self.labels.append((name, time, offset, day))
        layout.addStretch()
        layout.addLayout(clocks)
        layout.addStretch()
        self.compare = QPushButton("换算时间…")
        self.compare.setProperty("class", "HomeInlineButton")
        self.compare.clicked.connect(self._compare)
        layout.addWidget(self.compare, alignment=Qt.AlignmentFlag.AlignLeft)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(15000)
        self.refresh()

    def refresh(self) -> None:
        now = QDateTime.currentDateTimeUtc()
        base = local_time(now, self.cities[0])
        for index, (city, (name, time, offset, day)) in enumerate(zip(self.cities, self.labels)):
            local = local_time(now, city)
            name.setText(city)
            time.setText(local.toString("HH:mm"))
            minutes = (local.offsetFromUtc() - base.offsetFromUtc()) // 60
            hours, remainder = divmod(abs(minutes), 60)
            if index == 0:
                difference = "基准城市"
            elif minutes == 0:
                difference = "无时差"
            else:
                difference = f"{'快' if minutes > 0 else '慢'} {hours}:{remainder:02d}"
            offset.setText(difference)
            offset.setToolTip(f"相对{self.cities[0]}的时差（小时:分钟）")
            relative_day = date_label(local, base)
            day.setText(local.toString("MM/dd") if relative_day == "当天" else relative_day)
            time.setAccessibleName(f"{city} {time.text()}，{relative_day}，{difference}")
            day.setToolTip(local.toString("yyyy-MM-dd"))

    def _compare(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("世界时间对比")
        dialog.setMinimumWidth(345)
        dialog.setStyleSheet("""
            QDialog { background: #1b2632; }
            QLabel, QDateEdit, QComboBox, QPushButton { color: #e6eff3; }
            QDateEdit, QComboBox, QPushButton { background: #2b3c49; padding: 5px 8px;
                border: 1px solid #526775; border-radius: 5px; }
            QCalendarWidget QWidget { color: #e6eff3; background: #253543; }
            QAbstractItemView { color: #e6eff3; background: #253543; }
        """)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(QLabel("选择北京时间，查看各地的同一时刻"))
        now = local_time(QDateTime.currentDateTimeUtc(), "北京")
        date = QDateEdit(now.date())
        date.setCalendarPopup(True)
        date.setDisplayFormat("yyyy-MM-dd")
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 1439)
        slider.setSingleStep(1)
        slider.setPageStep(15)
        slider.setValue(now.time().hour() * 60 + now.time().minute())
        reference = QLabel()
        reference.setMinimumWidth(100)
        controls = QHBoxLayout()
        controls.addWidget(date)
        controls.addWidget(reference)
        reset = QPushButton("现在")
        controls.addWidget(reset)
        layout.addLayout(controls)
        layout.addWidget(slider)
        rows = []
        for city in self.cities:
            row = QHBoxLayout()
            picker = QComboBox()
            picker.addItems(CITIES)
            picker.setCurrentText(city)
            value = QLabel()
            row.addWidget(picker)
            row.addWidget(value, 1)
            layout.addLayout(row)
            rows.append((picker, value))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存城市")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("关闭")
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        copy = buttons.addButton("复制对比", QDialogButtonBox.ButtonRole.ActionRole)
        copy.clicked.connect(lambda: QApplication.clipboard().setText("\n".join(
            f"{p.currentText()} {v.text()}" for p, v in rows
        )))
        layout.addWidget(buttons)

        def update() -> None:
            hour, minute = divmod(slider.value(), 60)
            instant = QDateTime(date.date(), QTime(hour, minute), QTimeZone(b"Asia/Shanghai"))
            reference.setText("北京 " + instant.toString("HH:mm"))
            for picker, value in rows:
                local = local_time(instant, picker.currentText())
                value.setText(f"{local.toString('yyyy-MM-dd  HH:mm')}   {date_label(local, instant)}")
            buttons.button(QDialogButtonBox.StandardButton.Save).setEnabled(len({p.currentText() for p, _ in rows}) == 3)

        def use_now() -> None:
            current = local_time(QDateTime.currentDateTimeUtc(), "北京")
            date.setDate(current.date())
            slider.setValue(current.time().hour() * 60 + current.time().minute())

        reset.clicked.connect(use_now)
        date.dateChanged.connect(update)
        slider.valueChanged.connect(update)
        for picker, _ in rows:
            picker.currentTextChanged.connect(update)
        update()
        dialog.adjustSize()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.cities = [p.currentText() for p, _ in rows]
            self.refresh()
            self.cities_changed.emit(self.cities)
        dialog.deleteLater()
