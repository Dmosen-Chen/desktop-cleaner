"""Qt settings surface for the desktop panel."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCloseEvent,
    QFontMetrics,
    QIcon,
    QImage,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QBoxLayout,
    QColorDialog,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QStyledItemDelegate,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QScrollArea,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from desktop_tidy.domain.models import (
    Configuration,
    DEFAULT_NEW_ITEM_PLACEMENT,
    InvalidConfiguration,
    validate_configuration,
)
from desktop_tidy.domain.workspace import WorkspaceModel
from desktop_tidy.persistence.ui_preferences import DEFAULT_GROUP_ACCENT_COLOR, UiPreferences
from desktop_tidy.services.screens import ScreenInfo, available_screens
from desktop_tidy.version import APP_VERSION
from desktop_tidy.ui.app_icons import application_icon
from desktop_tidy.ui.home_bookmarks_editor import HomeBookmarksEditor
from desktop_tidy.ui.home_schedule_editor import HomeScheduleEditor
from desktop_tidy.ui.settings_components import (
    SETTINGS_COMPACT_BREAKPOINT,
    SETTINGS_CONTENT_MAX_WIDTH,
    SETTINGS_NAV_CATEGORY_ROLE,
    SettingsActionBar,
    SettingsNavigationDelegate,
    SettingsPageHeader,
    SettingsSection,
)
from desktop_tidy.ui.settings_history import HistoryDetailPane, HistoryListRow
from desktop_tidy.ui.panel_preview import (
    PanelPreviewWidget,
    layout_preview_tab_names as shared_layout_preview_tab_names,
    render_layout_preview_pixmap as shared_render_layout_preview_pixmap,
)
from desktop_tidy.widgets.models import WidgetDefinition
from desktop_tidy.widgets.module_settings import (
    get_module_setting,
    normalize_home_settings,
    set_module_setting,
)
from desktop_tidy.widgets.module_appearance import (
    ACCENT_PRESETS,
    DEFAULT_CARD_ACCENT,
    DEFAULT_CARD_DENSITY,
    DEFAULT_CARD_OPACITY,
    DEFAULT_CARD_RADIUS,
    DENSITY_LABELS,
    get_module_appearance,
    normalize_module_appearance,
    set_module_appearance,
)
from desktop_tidy.widgets.registry import BuiltinWidgetRegistry
from desktop_tidy.widgets.widget_spec import (
    SETTING_EDITOR_RUNTIME,
    SettingField,
    spec_schema_fields,
)
from desktop_tidy.widgets.home_layout import (
    HOME_LAYOUT_PRESET_VERSION,
    HomeLayoutSpec,
    build_recommended_home_layout,
    layout_specs_from_widgets,
    normalize_home_module_layout,
)

_SECTIONS = ["面板", "主标签页设置", "功能面板", "分类规则"]
_OPACITY_MIN = 0.10
_OPACITY_MAX = 1.00
_NEW_ITEM_PLACEMENT_CHOICES = [
    ("append_end", "放在末尾（默认）"),
    ("prepend_front", "放在最前"),
    ("resort_all", "出现新文件时按规则重排全部"),
]
_COLOR_SWATCHES = [
    "#000000",
    "#111827",
    "#2D2A32",
    "#4B5563",
    "#6D4C7D",
    "#8B3A5D",
    "#25636B",
    "#7C6A46",
]
_GROUP_ACCENT_SWATCHES = [
    "#8264D2",
    "#5078C8",
    "#48A878",
    "#C87848",
    "#C84878",
    "#3AAFA9",
]
_EXTENSION_PRESETS = {
    "图片": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg"],
    "文档": [
        ".pdf",
        ".doc",
        ".docx",
        ".rtf",
        ".odt",
        ".wps",
        ".xls",
        ".xlsx",
        ".csv",
        ".ppt",
        ".pptx",
        ".txt",
        ".md",
    ],
    "压缩包": [".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".bz2", ".iso"],
    "应用": [".lnk", ".url", ".exe", ".msi"],
    "代码": [".py", ".js", ".ts", ".html", ".css", ".json", ".md", ".sql"],
    "音频": [".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg"],
    "视频": [".mp4", ".mkv", ".mov", ".avi", ".wmv", ".webm"],
}
_DEFAULT_RULE_ROLES = {
    "rule-folders": "folders",
    "rule-documents": "documents",
    "rule-images": "images",
    "rule-archives": "archives",
    "rule-apps": "apps",
    "rule-other": "other",
}
_SECTIONS = _SECTIONS + ["面板历史", "诊断与恢复", "其他"]
_PANEL_COUNT_ROLE = Qt.ItemDataRole.UserRole.value + 64
SETTINGS_CONTROL_MIN_HEIGHT = 24

# S7 semantic tokens shared across settings previews and delegates.
S7_ACCENT = "#2aa8ff"
S7_ACCENT_HOVER = "#4bb8ff"
S7_ACCENT_DARK = "#1c4c70"
S7_SURFACE = "#1b2634"
S7_SURFACE_ALT = "#16212e"
S7_BORDER = "#314154"
S7_ON_SURFACE = "#edf3f7"
S7_MUTED = "#93a1b4"


def _settings_checkmark_image() -> str:
    """Create the small checkmark used by checked S7 checkboxes."""
    import os
    import tempfile

    path = os.path.join(tempfile.gettempdir(), "desktop_cleaner_s7_check.png")
    if not os.path.exists(path):
        image = QImage(16, 16, QImage.Format.Format_ARGB32)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(
            QPen(
                QColor("#ffffff"),
                2.2,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.drawPolyline([QPoint(4, 8), QPoint(7, 11), QPoint(12, 5)])
        painter.end()
        image.save(path)
    return path.replace("\\", "/")


_SETTINGS_WINDOW_STYLE = """
QWidget#DesktopCleanerSettings { color: #dbe4f0; font-family: "Microsoft YaHei UI", "Segoe UI"; font-size: 13px; }
QWidget#DesktopCleanerSettings QLabel, QWidget#DesktopCleanerSettings QCheckBox { background: transparent; color: #dbe4f0; border: none; }
QWidget#DesktopCleanerSettings QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px;
 border: 1px solid #4d637c; background: #223142; color: #ffffff; }
QWidget#DesktopCleanerSettings QCheckBox::indicator:checked { background: #2aa8ff; border-color: #2aa8ff;
 image: url("__SETTINGS_CHECKMARK__"); }
QWidget#SettingsTitleBar { background: transparent; border: none; }
QLabel#SettingsTitleText { font-size: 14px; font-weight: 600; color: #f2f6fb; }
QWidget#DesktopCleanerSettings QLabel#SettingsPageTitle { font-size: 26px; font-weight: 700; color: #f4f8fc; }
QWidget#DesktopCleanerSettings QLabel#SettingsSectionTitle { font-size: 14px; font-weight: 650; color: #eef4fb; }
QWidget#DesktopCleanerSettings QLabel#SettingsPageDescription, QWidget#DesktopCleanerSettings QLabel#SettingsSectionDescription,
QWidget#DesktopCleanerSettings QLabel#SettingsStatusLabel, QWidget#DesktopCleanerSettings QLabel.SettingsCaption,
QWidget#DesktopCleanerSettings QLabel#HistoryRowTimestamp, QWidget#DesktopCleanerSettings QLabel#HistoryDetailMeta { color: #93a1b4; }
QWidget#DesktopCleanerSettings QLabel#SettingsStatusLabel[state="dirty"] { color: #bfe4ff; }
QWidget#DesktopCleanerSettings QLabel#SettingsStatusLabel[state="error"] { color: #f6a7a2; }
QWidget#SettingsContentHost, QStackedWidget#SettingsPages, QWidget#DesktopCleanerSettings QScrollArea { background: transparent; border: none; }
QWidget#DesktopCleanerSettings QListWidget, QWidget#DesktopCleanerSettings QPlainTextEdit { color: #e2ebf3; background: #16212e;
 border: 1px solid #314154; border-radius: 6px; outline: none; padding: 3px; selection-color: #eef8ff; selection-background-color: #1c4c70; }
QWidget#DesktopCleanerSettings QListWidget#SettingsNavigation { background: #101722; border: none; padding: 6px 4px; border-radius: 8px; }
QWidget#DesktopCleanerSettings QListWidget::item { background: transparent; border: none; }
QWidget#DesktopCleanerSettings QListWidget::item:selected { color: #f2f6fb; background: transparent; }
QWidget#DesktopCleanerSettings QGroupBox, QFrame#SettingsSection, QFrame#HistoryDetailPane {
 background: #1b2634; color: #edf3f7; border: 1px solid #314154; border-radius: 8px; }
QWidget#DesktopCleanerSettings QGroupBox { margin-top: 22px; padding: 18px 12px 12px; }
QWidget#DesktopCleanerSettings QGroupBox::title { subcontrol-origin: margin; left: 12px; top: 0px; padding: 0 5px; color: #eef4fb; font-weight: 650; }
QWidget#DesktopCleanerSettings QGroupBox::indicator { width: 15px; height: 15px; border: 1px solid #4d637c; border-radius: 4px; background: #223142; }
QWidget#DesktopCleanerSettings QGroupBox::indicator:checked { background: #2aa8ff; border-color: #2aa8ff; image: url("__SETTINGS_CHECKMARK__"); }
QFrame#HomeModuleSettingsRow, QFrame#HistoryListRow { background: transparent; border-top: 1px solid #2b3a4b; border-radius: 0; }
QFrame#HistoryListRow[selected="true"] { background: #1d334c; }
QWidget#DesktopCleanerSettings QLabel#HistoryDetailTitle { font-size: 15px; font-weight: 650; color: #f2f6fb; }
QWidget#DesktopCleanerSettings QLabel#HistoryDetailTags { color: #dce9f6; background: #16212e;
 border: 1px solid #314154; border-radius: 6px; padding: 5px 8px; font-size: 12px; }
QFrame#SettingsActionBar { background: #233248; border: 1px solid #405875; border-radius: 10px; }
QWidget#DesktopCleanerSettings QPushButton, QWidget#DesktopCleanerSettings QComboBox,
QWidget#DesktopCleanerSettings QSpinBox, QWidget#DesktopCleanerSettings QLineEdit,
QWidget#DesktopCleanerSettings QTimeEdit, QWidget#DesktopCleanerSettings QDateEdit {
 color: #e6eef8; background: #263446; border: 1px solid #3b4e64; border-radius: 6px; padding: 3px 9px;
 min-height: __SETTINGS_CONTROL_MIN_HEIGHT__px; }
QWidget#DesktopCleanerSettings QPushButton:hover { background: #304258; border-color: #55718f; }
QWidget#DesktopCleanerSettings QPushButton:checked { color: #eaf6ff; background: #1c4c70; border-color: #2aa8ff; }
QWidget#DesktopCleanerSettings QPushButton:disabled { color: #7b8b9f; background: #1e2937; border-color: #2c3b4d; }
QWidget#DesktopCleanerSettings QPushButton[variant="primary"] { background: #2aa8ff; color: #ffffff; font-weight: 600; border-color: #2aa8ff; padding: 4px 16px; }
QWidget#DesktopCleanerSettings QPushButton[variant="primary"]:hover { background: #4bb8ff; }
QWidget#DesktopCleanerSettings QPushButton#SettingsTitleButton, QWidget#DesktopCleanerSettings QPushButton#SettingsCloseButton { background: transparent; border: none; padding: 0; }
QWidget#DesktopCleanerSettings QPushButton#SettingsTitleButton:hover { background: #2c3c50; }
QWidget#DesktopCleanerSettings QPushButton#SettingsCloseButton:hover { background: #934951; }
QWidget#DesktopCleanerSettings QComboBox:focus, QWidget#DesktopCleanerSettings QLineEdit:focus, QWidget#DesktopCleanerSettings QSpinBox:focus { border-color: #2aa8ff; }
QWidget#DesktopCleanerSettings QSlider::groove:horizontal { background: #34465b; height: 4px; border-radius: 2px; }
QWidget#DesktopCleanerSettings QSlider::sub-page:horizontal { background: #2aa8ff; border-radius: 2px; }
QWidget#DesktopCleanerSettings QSlider::handle:horizontal { background: #8dd3ff; width: 12px; margin: -4px 0; border-radius: 6px; }
QWidget#DesktopCleanerSettings QScrollBar:vertical { width: 7px; margin: 0; background: transparent; }
QWidget#DesktopCleanerSettings QScrollBar::handle:vertical { background: #465d78; min-height: 22px; border-radius: 3px; }
QWidget#DesktopCleanerSettings QScrollBar::add-line:vertical, QWidget#DesktopCleanerSettings QScrollBar::sub-line:vertical { height: 0; }
QWidget#DesktopCleanerSettings QScrollBar::add-page:vertical, QWidget#DesktopCleanerSettings QScrollBar::sub-page:vertical { background: transparent; }
QWidget#DesktopCleanerSettings QFrame#HomeAppearancePanel { background: #1b2634; border: 1px solid #314154; border-radius: 8px; }
QWidget#DesktopCleanerSettings QListWidget#HomeAppearanceModuleList { background: transparent; border: none; border-right: 1px solid #2b3a4b; border-radius: 0; padding: 8px 6px; outline: none; }
QWidget#DesktopCleanerSettings QListWidget#HomeAppearanceModuleList::item { color: #b9c7d8; padding: 7px 8px; border-radius: 6px; margin: 1px 0; }
QWidget#DesktopCleanerSettings QListWidget#HomeAppearanceModuleList::item:hover { background: #223142; }
QWidget#DesktopCleanerSettings QListWidget#HomeAppearanceModuleList::item:selected { background: #1c4c70; color: #f2f6fb; }
QWidget#DesktopCleanerSettings QStackedWidget#HomeAppearanceStack { background: transparent; border: none; }
QWidget#DesktopCleanerSettings QLabel#HomeAppearanceInspectorTitle { font-size: 16px; font-weight: 650; color: #f2f6fb; }
QWidget#DesktopCleanerSettings QLabel.HomeAppearanceStateChip { color: #9fb3c9; background: #223142; border: 1px solid #34495f; border-radius: 9px; padding: 2px 9px; font-size: 11px; }
QWidget#DesktopCleanerSettings QLabel.HomeAppearanceStateChip[overridden="true"] { color: #d9efff; background: #1c4c70; border-color: #2aa8ff; }
QWidget#DesktopCleanerSettings QLabel.HomeAppearanceFieldLabel { color: #93a1b4; font-size: 12px; }
QWidget#DesktopCleanerSettings QLabel.HomeAppearanceValue { color: #8fa0b5; font-size: 12px; }
QWidget#DesktopCleanerSettings QLabel.HomeAppearanceValue[overridden="true"] { color: #dff1ff; font-weight: 650; }
QWidget#DesktopCleanerSettings QPushButton.HomeAppearanceInheritChip { padding: 2px 10px; border-radius: 11px; font-size: 11px; min-height: 18px; }
QWidget#DesktopCleanerSettings QPushButton.HomeAppearanceResetLink { background: transparent; border: none; color: #6fa9d8; font-size: 11px; padding: 0 2px; min-height: 16px; }
QWidget#DesktopCleanerSettings QPushButton.HomeAppearanceResetLink:hover { background: transparent; color: #bfe4ff; }
QWidget#DesktopCleanerSettings QPushButton.HomeSettingsSegmentButton { padding: 2px 10px; min-height: 24px; font-size: 12px; }
""".replace("__SETTINGS_CONTROL_MIN_HEIGHT__", str(SETTINGS_CONTROL_MIN_HEIGHT)).replace(
    "__SETTINGS_CHECKMARK__", _settings_checkmark_image()
)


class SettingsTitleBar(QWidget):
    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._drag_start = QPoint()
        self._window_start = QPoint()
        self.setObjectName("SettingsTitleBar")
        self.setFixedHeight(48)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 10, 0)
        layout.setSpacing(10)

        icon_label = QLabel(self)
        icon_label.setObjectName("SettingsTitleIcon")
        icon_label.setFixedSize(32, 32)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon = application_icon()
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        icon_label.setPixmap(icon.pixmap(18, 18))
        self.title_label = QLabel("设置", self)
        self.title_label.setObjectName("SettingsTitleText")
        layout.addWidget(icon_label)
        layout.addWidget(self.title_label)
        layout.addStretch(1)

        self.minimize_button = self._make_button("−", "最小化")
        self.maximize_button = self._make_button("□", "最大化")
        self.close_button = self._make_button("×", "关闭设置")
        self.close_button.setObjectName("SettingsCloseButton")
        self.minimize_button.clicked.connect(window.showMinimized)
        self.maximize_button.clicked.connect(self._toggle_maximized)
        self.close_button.clicked.connect(window.close)
        layout.addWidget(self.minimize_button)
        layout.addWidget(self.maximize_button)
        layout.addWidget(self.close_button)

    def _make_button(self, text: str, tooltip: str) -> QPushButton:
        button = QPushButton(text, self)
        button.setObjectName("SettingsTitleButton")
        button.setToolTip(tooltip)
        button.setFixedSize(38, 32)
        return button

    def _toggle_maximized(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
            self.maximize_button.setText("□")
        else:
            self._window.showMaximized()
            self.maximize_button.setText("❐")

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = event.globalPosition().toPoint()
            self._window_start = self._window.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton and not self._window.isMaximized():
            self._window.move(self._window_start + event.globalPosition().toPoint() - self._drag_start)
            event.accept()
            return
        super().mouseMoveEvent(event)


class ScreenLayoutWidget(QWidget):
    screen_selected = Signal(str)
    identify_requested = Signal()

    def __init__(
        self,
        screens: list[ScreenInfo],
        selected_screen_id: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._screens = screens
        self._selected_screen_id = selected_screen_id
        self._buttons: dict[str, QPushButton] = {}
        self.setMinimumSize(420, 220)
        self.resize(420, 220)
        self._identify_button = QPushButton("识别", self)
        self._identify_button.clicked.connect(self.identify_requested.emit)
        self._rebuild_buttons()

    @property
    def buttons(self) -> dict[str, QPushButton]:
        return self._buttons

    def set_selected_screen(self, screen_id: str) -> None:
        self._selected_screen_id = screen_id
        self._sync_button_styles()

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self._layout_buttons()

    def _rebuild_buttons(self) -> None:
        for button in self._buttons.values():
            button.setParent(None)
            button.deleteLater()
        self._buttons = {}
        for index, screen in enumerate(self._screens, start=1):
            button = QPushButton(str(index), self)
            button.setCheckable(True)
            button.setToolTip(screen.label)
            button.clicked.connect(
                lambda _checked=False, value=screen.screen_id: self._select_screen(value)
            )
            self._buttons[screen.screen_id] = button
        self._layout_buttons()
        self._sync_button_styles()

    def _select_screen(self, screen_id: str) -> None:
        self._selected_screen_id = screen_id
        self._sync_button_styles()
        self.screen_selected.emit(screen_id)

    def _layout_buttons(self) -> None:
        if not self._screens:
            return
        geometries = [screen.geometry for screen in self._screens]
        min_x = min(rect.x() for rect in geometries)
        min_y = min(rect.y() for rect in geometries)
        max_x = max(rect.x() + rect.width() for rect in geometries)
        max_y = max(rect.y() + rect.height() for rect in geometries)
        total_width = max(1, max_x - min_x)
        total_height = max(1, max_y - min_y)
        margin = 16
        action_height = 42
        available_width = max(1, self.width() - margin * 2)
        available_height = max(1, self.height() - margin * 2 - action_height)
        scale = min(available_width / total_width, available_height / total_height)
        used_width = total_width * scale
        used_height = total_height * scale
        offset_x = margin + int((available_width - used_width) / 2)
        offset_y = margin + int((available_height - used_height) / 2)
        for screen in self._screens:
            rect = screen.geometry
            button = self._buttons[screen.screen_id]
            button.setGeometry(
                offset_x + int((rect.x() - min_x) * scale),
                offset_y + int((rect.y() - min_y) * scale),
                max(58, int(rect.width() * scale)),
                max(44, int(rect.height() * scale)),
            )
        self._identify_button.setGeometry(
            max(margin, self.width() - 116),
            max(margin, self.height() - 40),
            92,
            30,
        )

    def _sync_button_styles(self) -> None:
        for screen_id, button in self._buttons.items():
            checked = screen_id == self._selected_screen_id
            button.setChecked(checked)
            background = "#1c4c70" if checked else "#2F2F2F"
            button.setStyleSheet(
                f"QPushButton {{ color: #ffffff; background: {background}; "
                "border: 1px solid #555; border-radius: 8px; font-size: 28px; }"
                "QPushButton:hover { border-color: #9dd2ff; }"
            )


class FlowLayout(QLayout):
    """Simple wrapping layout for compact chip rows."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        margin: int = 0,
        spacing: int = 6,
    ) -> None:
        super().__init__(parent)
        self._items: list[object] = []
        self.setContentsMargins(margin, margin, margin, margin)
        self.setSpacing(spacing)

    def addItem(self, item) -> None:  # type: ignore[no-untyped-def]
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # type: ignore[no-untyped-def]
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # type: ignore[no-untyped-def]
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def row_count_for_width(self, width: int) -> int:
        return self._do_layout(QRect(0, 0, max(1, width), 0), test_only=True, count_rows=True)

    def _do_layout(
        self,
        rect: QRect,
        *,
        test_only: bool,
        count_rows: bool = False,
    ) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        rows = 1 if self._items else 0
        spacing = self.spacing()
        for item in self._items:
            hint = item.sizeHint()
            next_x = x + hint.width() + spacing
            if x > effective.x() and next_x - spacing > effective.right() + 1:
                x = effective.x()
                y += line_height + spacing
                next_x = x + hint.width() + spacing
                line_height = 0
                rows += 1
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        if count_rows:
            return rows
        return y + line_height - rect.y() + margins.bottom()


class ExtensionTagEditor(QWidget):
    """Small preset-and-chip editor for classification rule extensions."""

    changed = Signal()

    def __init__(self, extensions: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._extensions: list[str] = []
        self._chip_widgets: list[QPushButton] = []
        self._preset_combo = QComboBox(self)
        self._preset_combo.addItem("选择类型", "")
        for name in _EXTENSION_PRESETS:
            self._preset_combo.addItem(name, name)
        self._preset_button = QPushButton("添加预设", self)
        self._custom_input = QLineEdit(self)
        self._custom_input.setPlaceholderText(".ext")
        self._custom_button = QPushButton("添加", self)
        self._chips_host = QWidget(self)
        self._chips_flow = FlowLayout(self._chips_host, spacing=6)

        top = QHBoxLayout()
        top.addWidget(self._preset_combo)
        top.addWidget(self._preset_button)
        top.addWidget(self._custom_input)
        top.addWidget(self._custom_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(top)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(112)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(self._chips_host)
        self._chips_scroll = scroll
        layout.addWidget(scroll)

        self._preset_button.clicked.connect(self._apply_selected_preset)
        self._custom_button.clicked.connect(self._add_custom_extension)
        self._custom_input.returnPressed.connect(self._add_custom_extension)
        self.set_extensions(extensions)

    def extensions(self) -> list[str]:
        return list(self._extensions)

    def set_extensions(self, extensions: list[str]) -> None:
        normalized: list[str] = []
        for extension in extensions:
            value = self._normalize_extension(extension)
            if value and value not in normalized:
                normalized.append(value)
        self._extensions = normalized
        self._rebuild_chips()

    def apply_preset(self, name: str) -> None:
        changed = False
        for extension in _EXTENSION_PRESETS.get(name, []):
            normalized = self._normalize_extension(extension)
            if normalized and normalized not in self._extensions:
                self._extensions.append(normalized)
                changed = True
        if changed:
            self._rebuild_chips()
            self.changed.emit()

    def add_extension(self, extension: str) -> None:
        normalized = self._normalize_extension(extension)
        if not normalized:
            return
        if normalized not in self._extensions:
            self._extensions.append(normalized)
            self._rebuild_chips()
            self.changed.emit()

    def remove_extension(self, extension: str) -> None:
        normalized = extension.strip().lower()
        remaining = [entry for entry in self._extensions if entry != normalized]
        if remaining != self._extensions:
            self._extensions = remaining
            self._rebuild_chips()
            self.changed.emit()

    def is_flow_layout_enabled(self) -> bool:
        return True

    def chip_row_count_for_width(self, width: int) -> int:
        return self._chips_flow.row_count_for_width(width)

    def scroll_height_range(self) -> tuple[int, int]:
        return (self._chips_scroll.minimumHeight(), self._chips_scroll.maximumHeight())

    def _apply_selected_preset(self) -> None:
        name = str(self._preset_combo.currentData() or "")
        if name:
            self.apply_preset(name)

    def _add_custom_extension(self) -> None:
        self.add_extension(self._custom_input.text())
        self._custom_input.clear()

    def _rebuild_chips(self) -> None:
        while self._chips_flow.count():
            item = self._chips_flow.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._chip_widgets = []
        for extension in self._extensions:
            chip = QPushButton(extension, self._chips_host)
            chip.setToolTip("点击移除此后缀")
            chip.setStyleSheet(
                "QPushButton { color: #ffffff; background: #3b3b3b; "
                "border: 1px solid #555; border-radius: 8px; padding: 2px 8px; }"
                "QPushButton:hover { background: #555; }"
            )
            chip.clicked.connect(lambda _checked=False, value=extension: self.remove_extension(value))
            self._chips_flow.addWidget(chip)
            self._chip_widgets.append(chip)
        self._chips_host.adjustSize()

    def _normalize_extension(self, extension: str) -> str:
        normalized = extension.strip().lower()
        if not normalized:
            return ""
        if not normalized.startswith("."):
            normalized = f".{normalized}"
        return normalized


class EditableRowWidget(QWidget):
    rename_committed = Signal(str)

    def __init__(self, text: str, count: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self.label = QLabel(text, self)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.label.setMinimumWidth(0)
        self.count_label = QLabel(count, self)
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.editor = QLineEdit(text, self)
        self.editor.hide()
        self.editor.editingFinished.connect(self._finish_edit)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 2, 8, 2)
        layout.addWidget(self.label, stretch=1)
        if count:
            self.count_label.setFixedWidth(32)
            layout.addWidget(self.count_label)
        else:
            self.count_label.hide()
        layout.addWidget(self.editor, stretch=1)

    def set_text(self, text: str) -> None:
        self._text = text
        self.label.setText(text)
        self.editor.setText(text)

    def begin_edit(self) -> None:
        self.editor.setText(self._text)
        self.label.hide()
        self.count_label.hide()
        self.editor.show()
        self.editor.setFocus(Qt.FocusReason.MouseFocusReason)
        self.editor.selectAll()

    def mouseDoubleClickEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        self.begin_edit()
        event.accept()

    def _finish_edit(self) -> None:
        if not self.editor.isVisible():
            return
        text = self.editor.text().strip()
        self.editor.hide()
        self.label.show()
        if self.count_label.text():
            self.count_label.show()
        if text and text != self._text:
            self._text = text
            self.label.setText(text)
            self.rename_committed.emit(text)
        else:
            self.editor.setText(self._text)


class PanelListDelegate(QStyledItemDelegate):
    """Paints stable panel rows without embedding per-row widgets."""

    def paint(self, painter: QPainter, option, index) -> None:  # type: ignore[no-untyped-def]
        painter.save()
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        rect = option.rect.adjusted(4, 3, -4, -3)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(S7_ACCENT_DARK if selected else "#202f3b"))
        painter.drawRoundedRect(rect, 6, 6)
        if selected:
            painter.setBrush(QColor(S7_ACCENT))
            painter.drawRoundedRect(rect.adjusted(0, 6, -rect.width() + 4, -6), 2, 2)
        count = str(index.data(_PANEL_COUNT_ROLE) or "")
        count_width = 34 if count else 0
        text_rect = rect.adjusted(12, 0, -count_width - 8, 0)
        metrics = QFontMetrics(option.font)
        name = metrics.elidedText(str(index.data(Qt.ItemDataRole.DisplayRole) or ""), Qt.TextElideMode.ElideRight, text_rect.width())
        painter.setPen(QColor("#ffffff"))
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, name)
        if count:
            painter.drawText(
                rect.adjusted(rect.width() - count_width - 8, 0, -8, 0),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                count,
            )
        painter.restore()

    def sizeHint(self, option, index) -> QSize:  # type: ignore[no-untyped-def]
        return QSize(110, 38)


def _history_reason_label(reason: str) -> str:
    labels = {
        "add-item-panel": "新增面板",
        "add-item-tab": "新增标签",
        "add-widget-panel:clock": "新增时间面板",
        "app-exit": "退出保存",
        "appearance-change": "外观调整",
        "delete-item-panel": "删除面板",
        "delete-item-tab": "删除标签",
        "detach-tab": "拆出标签",
        "geometry-change": "移动或缩放",
        "layout-adjustment": "调整面板",
        "merge-group": "合并面板",
        "move": "移动或缩放",
        "panel-change": "面板调整",
        "settings-preview-move": "预览拖动面板",
        "settings-rename": "重命名",
        "settings-save": "保存设置",
        "tab-reorder": "调整标签顺序",
    }
    return labels.get(reason, "布局变化")


class _CurrentPageStack(QStackedWidget):
    """Report the active settings page size instead of the largest page."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.currentChanged.connect(lambda _index: self.updateGeometry())

    def sizeHint(self) -> QSize:
        current = self.currentWidget()
        return current.sizeHint() if current is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        current = self.currentWidget()
        return (
            current.minimumSizeHint()
            if current is not None
            else super().minimumSizeHint()
        )


class HomeLayoutPreviewWidget(QWidget):
    """Small, read-only preview of the normalized eight-column Home layout."""

    _FALLBACK_COLOR = "#42586c"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HomeLayoutPreview")
        self.setMinimumHeight(220)
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self._module_layout: dict[str, dict[str, int]] = {}
        self._visible_modules: list[str] = []
        self._display_names: dict[str, str] = {}
        self._colors: dict[str, str] = {}

    def set_state(
        self,
        module_layout: dict[str, dict[str, int]],
        visible_modules: list[str],
        display_names: dict[str, str],
        colors: dict[str, str] | None = None,
    ) -> None:
        normalized: dict[str, dict[str, int]] = {}
        for module_id, value in module_layout.items():
            try:
                normalized[str(module_id)] = {
                    "x": int(value.get("x", 0)),
                    "y": int(value.get("y", 0)),
                    "w": int(value.get("w", 1)),
                    "h": int(value.get("h", 1)),
                }
            except (AttributeError, TypeError, ValueError):
                continue
        self._module_layout = normalized
        self._visible_modules = [
            module_id
            for module_id in visible_modules
            if module_id in self._module_layout
        ]
        self._display_names = dict(display_names)
        if colors is not None:
            self._colors = dict(colors)
        self.update()

    def layout_snapshot(self) -> dict[str, dict[str, int]]:
        return {
            module_id: dict(value)
            for module_id, value in self._module_layout.items()
        }

    def visible_module_ids(self) -> list[str]:
        return list(self._visible_modules)

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        canvas = self.rect().adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor(255, 255, 255, 38), 1))
        painter.setBrush(QColor(18, 21, 27, 232))
        painter.drawRoundedRect(canvas, 10, 10)

        plot = canvas.adjusted(12, 12, -12, -12)
        visible_layout = [
            self._module_layout[module_id]
            for module_id in self._visible_modules
            if module_id in self._module_layout
        ]
        row_count = max(
            3,
            min(
                8,
                max(
                    (item["y"] + item["h"] for item in visible_layout),
                    default=3,
                ),
            ),
        )
        gap = 4
        cell_width = max(1.0, (plot.width() - gap * 7) / 8)
        cell_height = max(1.0, (plot.height() - gap * (row_count - 1)) / row_count)

        painter.setPen(QPen(QColor(255, 255, 255, 18), 1))
        for column in range(1, 8):
            x = int(plot.left() + column * (cell_width + gap) - gap / 2)
            painter.drawLine(x, plot.top(), x, plot.bottom())

        for module_id in self._visible_modules:
            value = self._module_layout.get(module_id)
            if value is None or value["y"] >= row_count:
                continue
            x = int(plot.left() + value["x"] * (cell_width + gap))
            y = int(plot.top() + value["y"] * (cell_height + gap))
            width = int(value["w"] * cell_width + (value["w"] - 1) * gap)
            height = int(value["h"] * cell_height + (value["h"] - 1) * gap)
            module_rect = QRect(x, y, max(1, width), max(1, height))
            color = QColor(self._colors.get(module_id, self._FALLBACK_COLOR))
            color.setAlpha(210)
            painter.setBrush(color)
            painter.setPen(QPen(QColor(90, 127, 161, 160), 1))
            painter.drawRoundedRect(module_rect, 7, 7)
            label_rect = module_rect.adjusted(8, 4, -8, -4)
            label = self._display_names.get(module_id, module_id)
            label = f"{label}  {value['w']}x{value['h']}"
            label = painter.fontMetrics().elidedText(
                label,
                Qt.TextElideMode.ElideRight,
                max(0, label_rect.width()),
            )
            painter.setPen(QColor("#dce9f6"))
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

class _HomeAppearancePreview(QFrame):
    """Mini card that mirrors the resolved appearance of the selected module."""

    _BASE_RGB = (21, 27, 38)

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("HomeAppearancePreview")
        self.setProperty("class", "HomeAppearancePreview")
        self.setFixedSize(196, 104)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(2)
        self.title = QLabel(name, self)
        self.title.setObjectName("HomeAppearancePreviewTitle")
        self.subtitle = QLabel("卡片外观预览", self)
        self.subtitle.setObjectName("HomeAppearancePreviewSubtitle")
        layout.addWidget(self.title)
        layout.addWidget(self.subtitle)
        layout.addStretch(1)

    def apply(
        self,
        *,
        name: str,
        accent: str,
        accent_overridden: bool,
        opacity: float,
        radius: int,
        density: str,
    ) -> None:
        try:
            red, green, blue = (
                int(accent[1:3], 16),
                int(accent[3:5], 16),
                int(accent[5:7], 16),
            )
        except (TypeError, ValueError):
            red, green, blue = (42, 168, 255)
        base_red, base_green, base_blue = self._BASE_RGB
        alpha = round(max(0.35, min(1.0, opacity)) * 255)
        border_alpha = 110 if accent_overridden else 40
        title_size = {"compact": 13, "normal": 15, "comfortable": 17}.get(density, 15)
        margins = {
            "compact": (12, 10, 12, 10),
            "normal": (14, 12, 14, 12),
            "comfortable": (16, 14, 16, 14),
        }.get(density, (14, 12, 14, 12))
        layout = self.layout()
        if layout is not None:
            layout.setContentsMargins(*margins)
            layout.setSpacing(6 if density == "comfortable" else 2)
        self.title.setText(name)
        self.setStyleSheet(
            "QFrame.HomeAppearancePreview {"
            f" background: rgba({base_red}, {base_green}, {base_blue}, {alpha});"
            f" border: 1px solid rgba({red}, {green}, {blue}, {border_alpha});"
            f" border-radius: {radius}px; }}"
            "QLabel#HomeAppearancePreviewTitle {"
            f" color: #f2f6fb; font-size: {title_size}px; font-weight: 700;"
            " background: transparent; border: none; }"
            "QLabel#HomeAppearancePreviewSubtitle {"
            " color: rgba(200, 214, 230, 150); font-size: 11px;"
            " background: transparent; border: none; }"
        )


class SettingsWindow(QWidget):
    PANEL_COUNT_ROLE = _PANEL_COUNT_ROLE

    config_saved = Signal()
    home_weather_search_requested = Signal(str)
    home_program_usage_clear_requested = Signal()
    validation_failed = Signal(str)
    restore_desktop_requested = Signal()
    add_item_panel_requested = Signal()
    add_item_tab_requested = Signal()
    delete_item_panel_requested = Signal(str)
    delete_item_tab_requested = Signal(str)
    identify_screens_requested = Signal()
    add_widget_panel_requested = Signal(str)
    history_restore_requested = Signal(str)
    ui_preferences_changed = Signal()
    management_metadata_changed = Signal()
    management_group_geometry_changed = Signal(str, object, bool)
    appearance_live_changed = Signal(str, str, float)
    appearance_live_save_requested = Signal(str)
    management_tab_reordered = Signal(str, str, int, bool)
    diagnostics_refresh_requested = Signal()
    diagnostics_restore_icons_requested = Signal()
    diagnostics_refresh_takeover_requested = Signal()
    takeover_live_changed = Signal(bool)
    diagnostics_open_logs_requested = Signal()
    diagnostics_export_requested = Signal()
    update_check_requested = Signal()
    update_download_requested = Signal()
    update_open_folder_requested = Signal()
    update_replace_requested = Signal()

    def __init__(
        self,
        config: Configuration,
        *,
        group_id: str | None = None,
        screen_infos: list[ScreenInfo] | None = None,
        screen_options: list[tuple[str, str]] | None = None,
        ui_preferences: UiPreferences | None = None,
        takeover_confirmation: Callable[[], bool] | None = None,
        delete_confirmation: Callable[[str, str], tuple[bool, bool]] | None = None,
        close_decision_provider: Callable[[], str] | None = None,
        history_restore_confirmation: Callable[[object], bool] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        app = QApplication.instance()
        if app is not None:
            app.setQuitOnLastWindowClosed(False)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self._config = config
        self._group_id = group_id or config.panel_groups[0].id
        if screen_infos is None and screen_options is not None:
            screen_infos = [
                ScreenInfo(screen_id, label, QRect(index * 1280, 0, 1280, 720))
                for index, (screen_id, label) in enumerate(screen_options)
            ]
        self._screen_infos = screen_infos or available_screens()
        self._selected_screen_id = self._target_group(config).screen_id or config.desktop.primary_screen_id
        self._screen_layout_buttons: dict[str, QPushButton] = {}
        self._rule_extension_editors: dict[str, ExtensionTagEditor] = {}
        self._color_swatch_buttons: dict[str, QPushButton] = {}
        self._group_accent_swatch_buttons: dict[str, QPushButton] = {}
        self._selected_color = self._target_group(config).appearance.background_color
        self._ui_preferences = ui_preferences or UiPreferences()
        self._pending_group_accent_color = self._ui_preferences.group_accent_color
        self._takeover_confirmation = takeover_confirmation
        self._close_decision_provider = close_decision_provider
        self._history_restore_confirmation = history_restore_confirmation
        self._suppress_takeover_signal = False
        self._delete_confirmation = delete_confirmation
        self._suspend_dirty_tracking = True
        self._dirty = False
        self._baseline_configuration = Configuration.from_dict(config.to_dict())
        self._baseline_group_accent_color = self._ui_preferences.group_accent_color
        self._management_selection_kind = "panel"
        self._selected_tab_id = ""
        self._history_snapshots: list[object] = []
        self._inline_edit_kind = ""
        self._inline_edit_id = ""
        self._active_rule_id = ""
        self._home_module_controls: dict[str, tuple[QCheckBox, QSpinBox, QSpinBox, QPushButton, QPushButton]] = {}
        self._home_layout_reset_requested = False
        self._home_weather_saved_payload: dict[str, object] = {}
        self._home_weather_selected_location: dict[str, object] | None = None
        self._home_weather_search_query = ""
        self.setObjectName("DesktopCleanerSettings")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(_SETTINGS_WINDOW_STYLE)
        self.setWindowTitle("设置")
        self.setMinimumSize(900, 620)
        self.resize(1240, 840)
        self.setMouseTracking(True)
        self._resize_active = False
        self._resize_edges = (False, False, False, False)
        self._resize_start_geom = QRect()
        self._resize_start_pos = QPoint()

        self._section_list = QListWidget(self)
        self._section_list.setObjectName("SettingsNavigation")
        self._section_list.setItemDelegate(SettingsNavigationDelegate(self._section_list))
        self._section_list.setMouseTracking(True)
        self._section_list.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        category_starts = {
            "面板": "布局",
            "分类规则": "自动整理",
            "面板历史": "安全与系统",
        }
        for name in _SECTIONS:
            item = QListWidgetItem(name)
            item.setData(SETTINGS_NAV_CATEGORY_ROLE, category_starts.get(name, ""))
            self._section_list.addItem(item)
        self._section_list.setFixedWidth(244)

        self._pages = QStackedWidget(self)
        self._pages.setObjectName("SettingsPages")
        self._pages.setMaximumWidth(SETTINGS_CONTENT_MAX_WIDTH)
        self._pages.addWidget(self._build_panel_management_page())
        self._pages.addWidget(self._build_home_settings_page())
        self._pages.addWidget(self._build_widgets_page())
        self._pages.addWidget(self._build_rules_page())
        self._pages.addWidget(self._build_history_page())
        self._pages.addWidget(self._build_diagnostics_page())
        self._pages.addWidget(self._build_other_page())

        self._section_list.currentRowChanged.connect(self._pages.setCurrentIndex)
        self._section_list.setCurrentRow(0)

        self._action_bar = SettingsActionBar(self)
        self._save_button = self._action_bar.apply_button
        self._discard_button = self._action_bar.discard_button
        self._settings_status_label = self._action_bar.status_label
        self._action_bar.apply_clicked.connect(self._save)
        self._action_bar.discard_clicked.connect(self._discard_pending_changes)

        body = QHBoxLayout()
        body.setSpacing(10)
        body.addWidget(self._section_list)
        self._content_host = QWidget(self)
        self._content_host.setObjectName("SettingsContentHost")
        content_layout = QHBoxLayout(self._content_host)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addStretch(1)
        content_layout.addWidget(self._pages, stretch=100)
        content_layout.addStretch(1)
        body.addWidget(self._content_host, stretch=1)

        self._title_bar = SettingsTitleBar(self)
        self._title_label = self._title_bar.title_label
        self._title_minimize_button = self._title_bar.minimize_button
        self._title_maximize_button = self._title_bar.maximize_button
        self._title_close_button = self._title_bar.close_button

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(8)
        layout.addWidget(self._title_bar)
        layout.addLayout(body)

        self._connect_dirty_tracking()
        self._suspend_dirty_tracking = False
        self._set_clean_state("没有未应用的更改")
        self._position_action_bar()

    def _connect_dirty_tracking(self) -> None:
        for edit in self.findChildren(QLineEdit):
            if not edit.isReadOnly() and not edit.property("settingsIgnoreDirty"):
                edit.textChanged.connect(self._mark_dirty)
        for edit in self.findChildren(QPlainTextEdit):
            if not edit.isReadOnly():
                edit.textChanged.connect(self._mark_dirty)
        for checkbox in self.findChildren(QCheckBox):
            checkbox.toggled.connect(self._mark_dirty)
        for combo in self.findChildren(QComboBox):
            combo.currentIndexChanged.connect(self._mark_dirty)
        for spinbox in self.findChildren(QSpinBox):
            spinbox.valueChanged.connect(self._mark_dirty)
        for slider in self.findChildren(QSlider):
            slider.valueChanged.connect(self._mark_dirty)
        if hasattr(self._home_schedule_editor, "changed"):
            self._home_schedule_editor.changed.connect(self._mark_dirty)
        if hasattr(self, "_home_bookmarks_editor"):
            self._home_bookmarks_editor.changed.connect(self._mark_dirty)
        for editor in self.findChildren(ExtensionTagEditor):
            if hasattr(editor, "changed"):
                editor.changed.connect(self._mark_dirty)

    def has_pending_changes(self) -> bool:
        return self._dirty

    def _mark_dirty(self, *_args: object) -> None:
        if self._suspend_dirty_tracking:
            return
        self._dirty = True
        self._action_bar.set_state("dirty", "有未应用的更改")

    def _set_clean_state(self, message: str = "已应用") -> None:
        self._dirty = False
        self._action_bar.set_state("clean", message)

    def _set_error_state(self, message: str) -> None:
        self._action_bar.set_state("error", message)

    def _capture_settings_baseline(self) -> None:
        self._baseline_configuration = Configuration.from_dict(self._config.to_dict())
        self._baseline_group_accent_color = self._ui_preferences.group_accent_color
        self._pending_group_accent_color = self._ui_preferences.group_accent_color

    def _restore_live_appearance_from_baseline(self) -> None:
        baseline = self._baseline_configuration
        self._config.appearance_defaults.background_color = (
            baseline.appearance_defaults.background_color
        )
        self._config.appearance_defaults.background_opacity = (
            baseline.appearance_defaults.background_opacity
        )
        baseline_groups = {group.id: group for group in baseline.panel_groups}
        for group in self._config.panel_groups:
            source = baseline_groups.get(group.id)
            if source is None:
                continue
            group.appearance.background_color = source.appearance.background_color
            group.appearance.background_opacity = source.appearance.background_opacity
        target = baseline_groups.get(self._group_id)
        if target is not None:
            self.appearance_live_changed.emit(
                self._group_id,
                target.appearance.background_color,
                target.appearance.background_opacity,
            )

    def _discard_pending_changes(self) -> None:
        if not self._dirty:
            return
        self._suspend_dirty_tracking = True
        try:
            self._restore_live_appearance_from_baseline()
            self._pending_group_accent_color = self._baseline_group_accent_color
            self.set_configuration(self._config, group_id=self._group_id)
            self._sync_group_accent_swatch_states()
        finally:
            self._suspend_dirty_tracking = False
        self._set_clean_state("已撤销未应用的更改")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._dirty:
            decision = self._close_decision()
            if decision == "apply":
                if not self._save():
                    event.ignore()
                    return
            elif decision == "discard":
                self._discard_pending_changes()
            else:
                event.ignore()
                return
        self.hide()
        event.ignore()

    def _close_decision(self) -> str:
        if self._close_decision_provider is not None:
            return str(self._close_decision_provider() or "cancel").lower()
        box = QMessageBox(self)
        box.setWindowTitle("尚未应用更改")
        box.setText("设置中还有未应用的更改。")
        box.setInformativeText("应用后关闭，或放弃本次修改。")
        apply_button = box.addButton("应用", QMessageBox.ButtonRole.AcceptRole)
        discard_button = box.addButton("放弃", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("取消", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(apply_button)
        box.exec()
        clicked = box.clickedButton()
        if clicked is apply_button:
            return "apply"
        if clicked is discard_button:
            return "discard"
        return "cancel"

    _RESIZE_MARGIN = 8

    def _resize_edges_at(self, pos: QPoint) -> tuple[bool, bool, bool, bool]:
        margin = self._RESIZE_MARGIN
        left = pos.x() <= margin
        right = pos.x() >= self.width() - margin
        top = pos.y() <= margin
        bottom = pos.y() >= self.height() - margin
        return left, top, right, bottom

    def _cursor_for_edges(self, edges: tuple[bool, bool, bool, bool]):
        left, top, right, bottom = edges
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return Qt.CursorShape.ArrowCursor

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self.isMaximized():
            edges = self._resize_edges_at(event.position().toPoint())
            if any(edges):
                self._resize_active = True
                self._resize_edges = edges
                self._resize_start_geom = QRect(self.geometry())
                self._resize_start_pos = event.globalPosition().toPoint()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._resize_active:
            self._perform_edge_resize(event.globalPosition().toPoint())
            event.accept()
            return
        if not self.isMaximized():
            self.setCursor(
                self._cursor_for_edges(self._resize_edges_at(event.position().toPoint()))
            )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._resize_active:
            self._resize_active = False
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _perform_edge_resize(self, global_pos: QPoint) -> None:
        left, top, right, bottom = self._resize_edges
        geom = QRect(self._resize_start_geom)
        delta = global_pos - self._resize_start_pos
        min_w = self.minimumWidth()
        min_h = self.minimumHeight()
        if left:
            geom.setLeft(min(geom.left() + delta.x(), geom.right() - min_w))
        if right:
            geom.setRight(max(geom.right() + delta.x(), geom.left() + min_w))
        if top:
            geom.setTop(min(geom.top() + delta.y(), geom.bottom() - min_h))
        if bottom:
            geom.setBottom(max(geom.bottom() + delta.y(), geom.top() + min_h))
        self.setGeometry(geom)

    def paintEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        # 顶级 QWidget 不会自动绘制 QSS 的 background,
        # 叠加 WA_TranslucentBackground 后整窗透明,这里手动画 S7 深蓝灰底 + 蓝色光晕 + 圆角边框。
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)
        painter.fillPath(path, QColor("#111a28"))
        glow_center = QPoint(int(self.width() * 0.62), int(self.height() * 0.34))
        glow = QRadialGradient(glow_center, max(self.width(), self.height()) * 0.6)
        glow.setColorAt(0.0, QColor(38, 108, 205, 72))
        glow.setColorAt(0.55, QColor(24, 64, 140, 26))
        glow.setColorAt(1.0, QColor(17, 26, 40, 0))
        glow_brush = QBrush(glow)
        painter.save()
        painter.setClipPath(path)
        painter.fillPath(path, glow_brush)
        painter.restore()
        pen = QPen(QColor(255, 255, 255, 34))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        super().paintEvent(event)

    def _position_action_bar(self) -> None:
        bar = getattr(self, "_action_bar", None)
        if bar is None:
            return
        bar.adjustSize()
        bar.move(max(16, self.width() - bar.width() - 26), max(16, self.height() - bar.height() - 24))
        bar.raise_()

    def resizeEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        super().resizeEvent(event)
        self._position_action_bar()
        self._reflow_responsive_settings_layouts()
        self._reflow_history_grid_if_needed()

    def _reflow_responsive_settings_layouts(self) -> None:
        available = min(SETTINGS_CONTENT_MAX_WIDTH, max(0, self.width() - 260))
        compact = available < SETTINGS_COMPACT_BREAKPOINT
        direction = (
            QBoxLayout.Direction.TopToBottom
            if compact
            else QBoxLayout.Direction.LeftToRight
        )
        if hasattr(self, "_panel_management_body"):
            stacked = available < 630
            self._panel_management_body.setDirection(QBoxLayout.Direction.TopToBottom if stacked else QBoxLayout.Direction.LeftToRight)
        if hasattr(self, "_rules_body_layout"):
            self._rules_body_layout.setDirection(direction)
            self._rule_list.setMaximumHeight(170 if compact else 16777215)
        if hasattr(self, "_widget_cards_grid"):
            columns = 3 if available >= 820 else (2 if available >= 540 else 1)
            grid = self._widget_cards_grid
            for column in range(3):
                grid.setColumnStretch(column, 1 if column < columns else 0)
            for index, card in enumerate(self._widget_cards):
                grid.addWidget(card, index // columns, index % columns)

    def _target_group(self, config: Configuration | None = None):
        config = config or self._config
        for group in config.panel_groups:
            if group.id == self._group_id:
                return group
        return config.panel_groups[0]

    def set_configuration(
        self,
        config: Configuration,
        *,
        group_id: str | None = None,
    ) -> None:
        previous = self._suspend_dirty_tracking
        self._suspend_dirty_tracking = True
        try:
            self._config = config
            if group_id is not None:
                self._group_id = group_id
            self._desktop_path_edit.setText(config.desktop.path)
            self._set_takeover_checkbox_silently(config.desktop.takeover_enabled)
            self._startup_checkbox.setChecked(config.desktop.startup_enabled)
            self._update_takeover_status_label()
            self._selected_screen_id = (
                self._target_group(config).screen_id or config.desktop.primary_screen_id
            )
            self._reload_screen_layout(config)
            self._reload_panel_management(config)
            self._reload_rules_editor()
            self._sync_home_settings_page(config)
            group = self._target_group(config)
            self._sync_appearance_controls_from_group(group)
            self._sync_new_item_placement_combo()
            self._capture_settings_baseline()
        finally:
            self._suspend_dirty_tracking = previous
        self._set_clean_state("没有未应用的更改")

    def visible_section_names(self) -> list[str]:
        return list(_SECTIONS)

    def select_section(self, name: str) -> bool:
        if name in {"modules", "schedule", "bookmarks", "weather"}:
            self._section_list.setCurrentRow(_SECTIONS.index("主标签页设置"))
            self._select_home_settings_section({"modules": 0, "schedule": 1}.get(name, 2))
            target = {
                "modules": self._home_reduced_motion,
                "schedule": self._home_schedule_editor.findChild(QPushButton, "HomeScheduleAddButton"),
                "bookmarks": self._home_bookmarks_editor.name_edit,
                "weather": self._home_weather_city_input,
            }[name]
            if target is not None:
                target.setFocus(Qt.FocusReason.OtherFocusReason)
                scroll = self.findChild(QScrollArea, "HomeSettingsPageScroll")
                if scroll:
                    scroll.ensureWidgetVisible(target)
            return True
        try:
            row = _SECTIONS.index(name)
        except ValueError:
            return False
        self._section_list.setCurrentRow(row)
        return True

    def current_section_name(self) -> str:
        row = self._section_list.currentRow()
        if 0 <= row < len(_SECTIONS):
            return _SECTIONS[row]
        return ""

    def all_text(self) -> str:
        parts: list[str] = []
        for index in range(self._section_list.count()):
            parts.append(self._section_list.item(index).text())
        for widget in self.findChildren(QWidget):
            if isinstance(widget, QLineEdit):
                parts.append(widget.text())
                parts.append(widget.placeholderText())
            elif isinstance(widget, (QLabel, QPushButton, QCheckBox)):
                parts.append(widget.text())
            elif isinstance(widget, QComboBox):
                parts.append(widget.currentText())
            elif isinstance(widget, QPlainTextEdit):
                parts.append(widget.toPlainText())
        if hasattr(self, "_rules_table"):
            for row in range(self._rules_table.rowCount()):
                for column in range(self._rules_table.columnCount()):
                    item = self._rules_table.item(row, column)
                    if item is not None:
                        parts.append(item.text())
        return "\n".join(part for part in parts if part)

    def panel_background_color(self) -> str:
        return self._selected_color

    def panel_background_opacity(self) -> float:
        return self._slider_to_opacity(self._opacity_slider.value())

    def panel_opacity_minimum(self) -> float:
        return _OPACITY_MIN

    def panel_opacity_maximum(self) -> float:
        return _OPACITY_MAX

    def selected_screen_id(self) -> str:
        return self._selected_screen_id or "primary"

    def selected_group_id(self) -> str:
        return self._group_id

    def _build_basic_page(self) -> QWidget:
        page = QWidget(self)
        self._basic_page = page
        form = QFormLayout(page)
        self._desktop_path_edit = QLineEdit(self._config.desktop.path, page)
        browse = QPushButton("选择文件夹", page)
        browse.clicked.connect(self._browse_desktop_path)
        path_row = QHBoxLayout()
        path_row.addWidget(self._desktop_path_edit)
        path_row.addWidget(browse)
        form.addRow("桌面路径", path_row)
        self._screen_layout_widget = ScreenLayoutWidget(
            self._screen_infos,
            self.selected_screen_id(),
            page,
        )
        self._screen_layout_widget.screen_selected.connect(self._select_screen)
        self._screen_layout_widget.identify_requested.connect(
            self.identify_screens_requested.emit
        )
        self._screen_layout_buttons = self._screen_layout_widget.buttons
        form.addRow("显示器布局", self._screen_layout_widget)
        self._takeover_checkbox = QCheckBox("启用桌面接管", page)
        self._takeover_checkbox.setChecked(self._config.desktop.takeover_enabled)
        form.addRow(self._takeover_checkbox)
        self._startup_checkbox = QCheckBox("开机启动", page)
        self._startup_checkbox.setChecked(self._config.desktop.startup_enabled)
        form.addRow(self._startup_checkbox)
        self._takeover_status_label = QLabel("", page)
        form.addRow("接管状态", self._takeover_status_label)
        self._update_takeover_status_label()
        return page

    def _build_panel_management_page(self) -> QWidget:
        page = QWidget(self)
        self._panel_management_page = page
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "桌面面板",
                "选择面板以调整位置、标签和外观。",
                page,
            )
        )
        body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._panel_management_body = body
        body.setSpacing(12)
        monitor = SettingsSection("显示器布局", parent=page)
        inventory = SettingsSection("面板与标签", parent=page)
        body.addWidget(monitor, stretch=3)
        body.addWidget(inventory, stretch=2)
        left = inventory.content_layout
        self._panel_group_list = QListWidget(page)
        self._panel_group_list.setItemDelegate(PanelListDelegate(self._panel_group_list))
        self._panel_group_list.currentRowChanged.connect(self._select_panel_group_row)
        self._panel_group_list.itemDoubleClicked.connect(self._rename_panel_from_item)
        self._panel_group_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._panel_group_list.setMinimumHeight(84)
        self._panel_group_list.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        left.addWidget(self._panel_group_list, stretch=1)

        self._management_add_button = QPushButton("新建", page)
        self._management_add_button.setToolTip("新建面板或标签")
        self._management_delete_button = QPushButton("删除", page)
        self._management_delete_button.setToolTip("删除当前选中的面板或标签")
        self._management_add_button.setFixedWidth(64)
        self._management_delete_button.setFixedWidth(64)
        self._management_add_button.clicked.connect(self._request_management_add)
        self._management_delete_button.clicked.connect(self._request_management_delete)
        self._panel_inline_editor = QLineEdit(page)
        self._panel_inline_editor.hide()
        self._panel_inline_editor.editingFinished.connect(self._finish_inline_edit)
        actions = QHBoxLayout()
        actions.addWidget(self._management_add_button)
        actions.addWidget(self._management_delete_button)
        actions.addStretch(1)
        self._panel_summary_label = QLabel("", page)
        self._panel_summary_label.setProperty("class", "SettingsCaption")
        monitor.content_layout.addWidget(self._panel_summary_label)
        self._panel_layout_preview = PanelPreviewWidget(
            self._config,
            self._screen_infos,
            show_detail=False,
            parent=page,
        )
        self._panel_layout_preview.group_selected.connect(self._select_panel_from_preview)
        self._panel_layout_preview.tab_selected.connect(self._select_tab_from_preview)
        self._panel_layout_preview.tab_reordered.connect(self._reorder_tab_from_preview)
        self._panel_layout_preview.screen_selected.connect(self._select_screen)
        self._panel_layout_preview.group_rename_requested.connect(self._begin_panel_inline_rename_by_id)
        self._panel_layout_preview.tab_rename_requested.connect(self._begin_tab_inline_rename_by_id)
        self._panel_layout_preview.group_geometry_changed.connect(
            self.management_group_geometry_changed.emit
        )
        self._panel_layout_preview.setMinimumHeight(160)
        monitor.content_layout.addWidget(self._panel_layout_preview, stretch=1)
        tab_section_label = QLabel("当前面板的标签", page)
        tab_section_label.setObjectName("SettingsSectionTitle")
        left.addWidget(tab_section_label)
        self._panel_tab_list = QListWidget(page)
        self._panel_tab_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._panel_tab_list.currentRowChanged.connect(self._select_panel_tab_row)
        self._panel_tab_list.itemClicked.connect(self._select_panel_tab_item)
        self._panel_tab_list.itemDoubleClicked.connect(self._rename_tab_from_item)
        self._panel_tab_list.setMinimumHeight(84)
        self._panel_tab_list.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        left.addWidget(self._panel_tab_list, stretch=2)
        left.addLayout(actions)
        layout.addLayout(body)
        appearance = SettingsSection("所选面板外观", parent=page)
        appearance.content_layout.addWidget(self._build_appearance_page())
        layout.addWidget(appearance)
        layout.addStretch()
        self._reload_panel_management(self._config)
        return self._scrollable_settings_page(
            page,
            object_name="PanelSettingsPageScroll",
        )

    def _reload_screen_layout(self, config: Configuration) -> None:
        current = self._selected_screen_id or self._target_group(config).screen_id or config.desktop.primary_screen_id
        valid_ids = {screen.screen_id for screen in self._screen_infos}
        if current not in valid_ids:
            current = "primary"
        self._selected_screen_id = current
        if hasattr(self, "_screen_layout_widget"):
            self._screen_layout_widget.set_selected_screen(current)
            self._screen_layout_buttons = self._screen_layout_widget.buttons
        if hasattr(self, "_panel_layout_preview"):
            self._panel_layout_preview.set_selected_screen(current)

    def _select_screen(self, screen_id: str) -> None:
        self._selected_screen_id = screen_id
        if hasattr(self, "_screen_layout_widget"):
            self._screen_layout_widget.set_selected_screen(screen_id)
        if hasattr(self, "_panel_layout_preview"):
            self._panel_layout_preview.set_selected_screen(screen_id)
        if hasattr(self, "_screen_hint_label"):
            self._screen_hint_label.setText(f"显示器：{self._screen_label(screen_id)}")

    def _reload_panel_management(self, config: Configuration) -> None:
        if not hasattr(self, "_panel_group_list"):
            return
        self._panel_group_list.blockSignals(True)
        self._panel_group_list.clear()
        selected_row = 0
        for index, group in enumerate(config.panel_groups):
            item = QListWidgetItem(group.name or f"面板 {index + 1}")
            item.setSizeHint(QSize(220, 40))
            item.setData(Qt.ItemDataRole.UserRole, group.id)
            item.setData(_PANEL_COUNT_ROLE, len(group.tab_ids))
            self._panel_group_list.addItem(item)
            if group.id == self._group_id:
                selected_row = index
        self._panel_group_list.setCurrentRow(selected_row)
        self._panel_group_list.blockSignals(False)
        self._rebuild_panel_preview()
        self._sync_panel_detail()

    def _select_panel_group_row(self, row: int) -> None:
        item = self._panel_group_list.item(row)
        if item is None:
            return
        group_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if group_id:
            self._group_id = group_id
            self._management_selection_kind = "panel"
            self._selected_tab_id = ""
            self._selected_screen_id = self._target_group().screen_id or self.selected_screen_id()
            self._sync_appearance_controls_from_group()
            self._sync_panel_detail()

    def _select_panel_tab_row(self, row: int) -> None:
        item = self._panel_tab_list.item(row)
        if item is None:
            return
        self._select_panel_tab_item(item)

    def _select_panel_tab_item(self, item: QListWidgetItem) -> None:
        tab_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if tab_id:
            self._selected_tab_id = tab_id
            self._management_selection_kind = "tab"
            group = self._target_group()
            if tab_id in group.tab_ids:
                group.active_tab_id = tab_id
            self._rebuild_panel_preview()

    def _sync_panel_detail(self) -> None:
        if not hasattr(self, "_panel_tab_list"):
            return
        group = self._target_group()
        tabs_by_id = {tab.id: tab for tab in self._config.panel_tabs}
        self._panel_summary_label.setText(f"位置：{self._screen_label(group.screen_id)}")
        self._panel_tab_list.blockSignals(True)
        self._panel_tab_list.clear()
        for tab_id in group.tab_ids:
            tab = tabs_by_id.get(tab_id)
            if tab is None:
                continue
            marker = "当前 · " if tab.id == group.active_tab_id else ""
            item = QListWidgetItem(f"{marker}{tab.name}")
            item.setSizeHint(QSize(100, 32))
            item.setData(Qt.ItemDataRole.UserRole, tab.id)
            self._panel_tab_list.addItem(item)
        if self._panel_tab_list.count():
            active_row = max(0, group.tab_ids.index(group.active_tab_id))
            self._panel_tab_list.setCurrentRow(active_row)
            self._selected_tab_id = group.active_tab_id
        self._panel_tab_list.blockSignals(False)
        self._rebuild_panel_preview()

    def _screen_label(self, screen_id: str) -> str:
        for screen in self._screen_infos:
            if screen.screen_id == screen_id:
                return "主屏" if screen_id == "primary" else screen.label
        return "主屏" if screen_id == "primary" else screen_id

    def _rebuild_panel_preview(self) -> None:
        if not hasattr(self, "_panel_layout_preview"):
            return
        self._panel_layout_preview.set_state(
            self._config,
            self._screen_infos,
            self._group_id,
            self._selected_tab_id or self._target_group().active_tab_id,
        )

    def _sync_appearance_controls_from_group(self, group=None) -> None:  # type: ignore[no-untyped-def]
        if not hasattr(self, "_opacity_slider"):
            return
        group = group or self._target_group()
        self._selected_color = group.appearance.background_color
        self._sync_color_swatch_states()
        value = self._opacity_to_slider(group.appearance.background_opacity)
        self._opacity_slider.blockSignals(True)
        self._opacity_slider.setValue(value)
        self._opacity_slider.blockSignals(False)
        if hasattr(self, "_opacity_spinbox"):
            self._opacity_spinbox.blockSignals(True)
            self._opacity_spinbox.setValue(value)
            self._opacity_spinbox.blockSignals(False)

    def _select_panel_from_preview(self, group_id: str) -> None:
        for row in range(self._panel_group_list.count()):
            item = self._panel_group_list.item(row)
            if str(item.data(Qt.ItemDataRole.UserRole) or "") == group_id:
                self._panel_group_list.setCurrentRow(row)
                break

    def _select_tab_from_preview(self, tab_id: str) -> None:
        tab = next((entry for entry in self._config.panel_tabs if entry.id == tab_id), None)
        if tab is None:
            return
        self._select_panel_from_preview(tab.group_id)
        group = self._target_group()
        group.active_tab_id = tab.id
        self._sync_panel_detail()
        for row in range(self._panel_tab_list.count()):
            item = self._panel_tab_list.item(row)
            if str(item.data(Qt.ItemDataRole.UserRole) or "") == tab_id:
                self._panel_tab_list.setCurrentRow(row)
                break

    def _reorder_tab_from_preview(
        self,
        group_id: str,
        tab_id: str,
        target_index: int,
        final: bool,
    ) -> None:
        group = next((entry for entry in self._config.panel_groups if entry.id == group_id), None)
        if group is None or tab_id not in group.tab_ids:
            return
        current_index = group.tab_ids.index(tab_id)
        clamped = max(0, min(target_index, len(group.tab_ids) - 1))
        if clamped != current_index:
            group.tab_ids.pop(current_index)
            group.tab_ids.insert(clamped, tab_id)
            for order, current_tab_id in enumerate(group.tab_ids):
                tab = next((entry for entry in self._config.panel_tabs if entry.id == current_tab_id), None)
                if tab is not None:
                    tab.order = order
            group.active_tab_id = tab_id
            self._selected_tab_id = tab_id
            self._sync_panel_detail()
        self.management_tab_reordered.emit(group_id, tab_id, clamped, final)

    def _build_rules_page(self) -> QWidget:
        page = QWidget(self)
        self._rules_page = page
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "分类规则",
                "定义文件类型与目标标签，未匹配项目保留在其他分类。",
                page,
            )
        )
        custom_row = QHBoxLayout()
        self._custom_type_name_edit = QLineEdit(page)
        self._custom_type_name_edit.setPlaceholderText("自定义类型名称")
        self._create_custom_type_button = QPushButton("新增类型", page)
        self._delete_custom_rule_button = QPushButton("删除类型", page)
        self._create_custom_type_button.clicked.connect(self._create_custom_classification_type)
        self._delete_custom_rule_button.clicked.connect(self._delete_current_custom_rule)
        custom_row.addWidget(self._custom_type_name_edit, stretch=1)
        custom_row.addWidget(self._create_custom_type_button)
        custom_row.addWidget(self._delete_custom_rule_button)
        layout.addLayout(custom_row)
        body = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._rules_body_layout = body
        self._rule_list = QListWidget(page)
        self._rule_list.currentRowChanged.connect(self._select_rule_row)
        body.addWidget(self._rule_list, stretch=1)
        detail = QVBoxLayout()
        self._rule_enabled_checkbox = QCheckBox("启用", page)
        self._rule_name_label = QLabel("", page)
        self._rule_target_combo = QComboBox(page)
        self._rule_extension_editor = ExtensionTagEditor([], page)
        self._rule_extension_panel = QFrame(page)
        self._rule_extension_panel.setFixedHeight(156)
        extension_panel_layout = QVBoxLayout(self._rule_extension_panel)
        extension_panel_layout.setContentsMargins(0, 0, 0, 0)
        extension_panel_layout.addWidget(self._rule_extension_editor)
        self._rule_folder_note = QLabel("按文件夹类型整理", page)
        self._rule_type_label = QLabel("", page)
        self._rule_current_preset_label = QLabel("", page)
        self._rule_preset_buttons: dict[str, QPushButton] = {}
        self._rule_preset_host = QWidget(page)
        self._rule_preset_flow = FlowLayout(self._rule_preset_host, spacing=8)
        for preset in ("图片", "文档", "压缩包", "应用", "代码"):
            button = QPushButton(preset, page)
            button.setCheckable(True)
            button.clicked.connect(lambda _checked=False, value=preset: self._apply_rule_preset(value))
            self._rule_preset_flow.addWidget(button)
            self._rule_preset_buttons[preset] = button
        self._rule_preset_host.setFixedHeight(72)
        self._rule_detail_card = QFrame(page)
        self._rule_detail_card.setObjectName("SettingsSection")
        self._rule_detail_card.setFrameShape(QFrame.Shape.NoFrame)
        self._rule_detail_card.setMaximumHeight(520)
        self._rule_detail_layout = QVBoxLayout(self._rule_detail_card)
        self._rule_detail_layout.setContentsMargins(12, 12, 12, 12)
        self._rule_detail_layout.setSpacing(6)
        self._rule_detail_layout.addWidget(self._rule_enabled_checkbox)
        self._rule_detail_layout.addWidget(self._rule_name_label)
        self._rule_detail_layout.addWidget(QLabel("规则类型", page))
        self._rule_detail_layout.addWidget(self._rule_type_label)
        self._rule_detail_layout.addWidget(QLabel("整理到", page))
        self._rule_detail_layout.addWidget(self._rule_target_combo)
        self._rule_detail_layout.addWidget(QLabel("当前预设", page))
        self._rule_detail_layout.addWidget(self._rule_current_preset_label)
        self._rule_detail_layout.addWidget(self._rule_preset_host)
        self._rule_detail_layout.addWidget(QLabel("后缀列表", page))
        self._rule_detail_layout.addWidget(self._rule_folder_note)
        self._rule_detail_layout.addWidget(self._rule_extension_panel)
        detail.addWidget(self._rule_detail_card, alignment=Qt.AlignmentFlag.AlignTop)
        detail.addStretch(1)
        body.addLayout(detail, stretch=2)
        layout.addLayout(body, stretch=1)
        self._reload_rules_editor()
        return self._scrollable_settings_page(
            page,
            object_name="RuleSettingsPageScroll",
        )

    def _build_appearance_page(self) -> QWidget:
        page = QWidget(self)
        form = QFormLayout(page)
        group = self._target_group()
        self._selected_color = group.appearance.background_color
        color_row = QHBoxLayout()
        for color in _COLOR_SWATCHES:
            button = QPushButton("", page)
            button.setCheckable(True)
            button.setFixedSize(28, 28)
            button.setToolTip(color)
            button.clicked.connect(lambda _checked=False, value=color: self._select_color(value))
            color_row.addWidget(button)
            self._color_swatch_buttons[color] = button
        self._more_color_button = QPushButton("更多颜色", page)
        self._more_color_button.clicked.connect(self._choose_custom_color)
        color_row.addWidget(self._more_color_button)
        color_row.addStretch(1)
        form.addRow("背景颜色", color_row)
        self._opacity_slider = QSlider(Qt.Orientation.Horizontal, page)
        self._opacity_slider.setMinimum(self._opacity_to_slider(_OPACITY_MIN))
        self._opacity_slider.setMaximum(self._opacity_to_slider(_OPACITY_MAX))
        self._opacity_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._opacity_slider.setTickInterval(10)
        self._opacity_slider.setSingleStep(10)
        self._opacity_slider.setPageStep(10)
        self._opacity_slider.setValue(self._opacity_to_slider(group.appearance.background_opacity))
        self._opacity_spinbox = QSpinBox(page)
        self._opacity_spinbox.setRange(0, 100)
        self._opacity_spinbox.setSuffix("%")
        self._opacity_spinbox.setSingleStep(10)
        self._opacity_spinbox.setMinimumHeight(38)
        self._opacity_spinbox.setMinimumWidth(110)
        self._opacity_spinbox.setValue(self._opacity_slider.value())
        self._opacity_slider.valueChanged.connect(self._sync_opacity_from_slider)
        self._opacity_spinbox.valueChanged.connect(self._sync_opacity_from_spinbox)
        opacity_row = QHBoxLayout()
        opacity_row.addWidget(self._opacity_slider, stretch=1)
        opacity_row.addWidget(self._opacity_spinbox)
        form.addRow("背景透明度", opacity_row)
        self._new_item_placement_combo = QComboBox(page)
        for value, label in _NEW_ITEM_PLACEMENT_CHOICES:
            self._new_item_placement_combo.addItem(label, value)
        self._sync_new_item_placement_combo()
        form.addRow("新文件位置（自动归类时）", self._new_item_placement_combo)
        self._new_item_placement_combo.setToolTip(
            "只影响自动归类产生的新图标；手动拖入面板时按拖动落点插入。"
        )
        self._sync_color_swatch_states()
        return page

    def _sync_new_item_placement_combo(self) -> None:
        combo = getattr(self, "_new_item_placement_combo", None)
        if combo is None:
            return
        placement = self._config.new_item_placement
        index = combo.findData(placement)
        combo.setCurrentIndex(index if index >= 0 else 0)

    def new_item_placement_value(self) -> str:
        combo = getattr(self, "_new_item_placement_combo", None)
        if combo is None:
            return self._config.new_item_placement
        value = combo.currentData()
        return value if isinstance(value, str) else DEFAULT_NEW_ITEM_PLACEMENT

    def _build_history_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "面板历史",
                "查看保存的布局状态，确认影响后再恢复。",
                page,
            )
        )
        self._history_card_preview_size = QSize(160, 90)
        self._history_detail_preview_size = QSize(640, 360)
        self._history_cards: list[HistoryListRow] = []
        self._history_content_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._history_content_layout.setContentsMargins(0, 0, 0, 0)
        self._history_content_layout.setSpacing(10)
        self._history_scroll = QScrollArea(page)
        self._history_scroll.setObjectName("HistoryListScroll")
        self._history_scroll.setWidgetResizable(True)
        self._history_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._history_scroll.viewport().setAutoFillBackground(False)
        self._history_scroll.viewport().setStyleSheet("background: transparent;")
        self._history_list_host = QWidget(self._history_scroll)
        self._history_list_host.setObjectName("HistoryListHost")
        self._history_list_host.setStyleSheet("background: transparent;")
        self._history_list_layout = QVBoxLayout(self._history_list_host)
        self._history_list_layout.setContentsMargins(0, 0, 0, 0)
        self._history_list_layout.setSpacing(8)
        self._history_list_layout.addStretch(1)
        self._history_scroll.setWidget(self._history_list_host)
        self._history_detail = HistoryDetailPane(page)
        self._history_detail.clear_snapshot()
        self._history_detail.restore_requested.connect(self._request_history_restore)
        self._history_content_layout.addWidget(self._history_scroll, 3)
        self._history_content_layout.addWidget(self._history_detail, 2)
        layout.addLayout(self._history_content_layout, stretch=1)
        return self._scrollable_settings_page(
            page,
            object_name="HistorySettingsPageScroll",
        )

    def _build_home_settings_page(self) -> QWidget:
        page = QWidget(self)
        page.setObjectName("HomeSettingsPageContent")
        self._home_settings_page = page
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "主标签页设置",
                "配置模块布局、日程、收藏和天气数据。",
                page,
            )
        )

        modules_group = QGroupBox("首页模块", page)
        modules_layout = QVBoxLayout(modules_group)
        self._home_reduced_motion = QCheckBox("减少动效", modules_group)
        self._home_reduced_motion.setObjectName("HomeReducedMotion")
        modules_layout.addWidget(self._home_reduced_motion)

        self._home_module_help = QLabel(
            "勾选后显示在主页；S / M / L 为尺寸档位，切换时其他卡片自动让位。",
            modules_group,
        )
        self._home_module_help.setProperty("class", "SettingsCaption")
        self._home_module_help.setWordWrap(True)
        modules_layout.addWidget(self._home_module_help)

        self._home_module_controls = {}
        self._home_module_tier_groups: dict[str, QButtonGroup] = {}
        self._home_module_tier_buttons: dict[str, dict[str, QPushButton]] = {}
        self._home_module_custom_buttons: dict[str, QPushButton] = {}
        self._home_module_custom_rows: dict[str, QWidget] = {}
        self._home_module_size_labels: dict[str, QLabel] = {}
        registry = BuiltinWidgetRegistry()
        self._home_module_order = [
            definition.id for definition in registry.home_plugin().module_definitions()
        ]
        for definition in registry.home_plugin().module_definitions():
            row_host = QFrame(modules_group)
            row_host.setObjectName("HomeModuleSettingsRow")
            row_layout = QVBoxLayout(row_host)
            row_layout.setContentsMargins(8, 7, 8, 7)
            row_layout.setSpacing(6)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(6)
            toggle = QCheckBox(definition.display_name, row_host)
            toggle.setObjectName(f"HomeSettingsModuleToggle-{definition.id}")
            tier_group = QButtonGroup(row_host)
            tier_group.setExclusive(True)
            tier_buttons: dict[str, QPushButton] = {}
            for label, tier in definition.tier_choices():
                short = label.split()[0] if " " in label else label
                button = QPushButton(short, row_host)
                button.setObjectName(f"HomeSettingsModuleTier-{definition.id}-{tier}")
                button.setToolTip(f"{label}：切换后其他卡片自动让位")
                button.setProperty("class", "HomeSettingsSegmentButton")
                button.setCheckable(True)
                button.setFixedWidth(32)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                tier_group.addButton(button)
                tier_buttons[tier] = button
                button.clicked.connect(
                    lambda _checked=False, mid=definition.id, t=tier: self._on_home_module_tier_clicked(mid, t)
                )
            custom_button = QPushButton("自定义", row_host)
            custom_button.setObjectName(f"HomeSettingsModuleCustom-{definition.id}")
            custom_button.setProperty("class", "HomeSettingsSegmentButton")
            custom_button.setCheckable(True)
            custom_button.setCursor(Qt.CursorShape.PointingHandCursor)
            custom_button.setToolTip("手动设置宽度与高度")
            custom_button.clicked.connect(
                lambda checked=False, mid=definition.id: self._on_home_module_custom_clicked(mid, checked)
            )
            size_label = QLabel("", row_host)
            size_label.setObjectName(f"HomeSettingsModuleSize-{definition.id}")
            size_label.setProperty("class", "SettingsCaption")
            size_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            size_label.setFixedWidth(40)
            up_button = QPushButton("", row_host)
            up_button.setObjectName(f"HomeSettingsModuleUp-{definition.id}")
            up_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowUp))
            up_button.setToolTip("上移模块")
            down_button = QPushButton("", row_host)
            down_button.setObjectName(f"HomeSettingsModuleDown-{definition.id}")
            down_button.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ArrowDown))
            down_button.setToolTip("下移模块")
            up_button.setFixedSize(28, 28)
            down_button.setFixedSize(28, 28)
            up_button.clicked.connect(
                lambda _checked=False, module_id=definition.id: self._move_home_settings_module(module_id, -1)
            )
            down_button.clicked.connect(
                lambda _checked=False, module_id=definition.id: self._move_home_settings_module(module_id, 1)
            )
            row.addWidget(toggle, 1)
            for button in tier_buttons.values():
                row.addWidget(button)
            row.addWidget(custom_button)
            row.addWidget(size_label)
            row.addSpacing(2)
            row.addWidget(up_button)
            row.addWidget(down_button)
            row_layout.addLayout(row)

            custom_row_host = QWidget(row_host)
            custom_row_host.setObjectName(f"HomeSettingsModuleCustomRow-{definition.id}")
            custom_row = QHBoxLayout(custom_row_host)
            custom_row.setContentsMargins(22, 0, 0, 0)
            custom_row.setSpacing(6)
            width_caption = QLabel("宽", custom_row_host)
            width_caption.setProperty("class", "SettingsCaption")
            width_spin = QSpinBox(custom_row_host)
            width_spin.setObjectName(f"HomeSettingsModuleWidth-{definition.id}")
            width_spin.setRange(definition.layout_min_w, definition.layout_max_w)
            width_spin.setFixedWidth(64)
            height_caption = QLabel("高", custom_row_host)
            height_caption.setProperty("class", "SettingsCaption")
            height_spin = QSpinBox(custom_row_host)
            height_spin.setObjectName(f"HomeSettingsModuleHeight-{definition.id}")
            height_spin.setRange(definition.layout_min_h, definition.layout_max_h)
            height_spin.setFixedWidth(64)
            custom_row.addWidget(width_caption)
            custom_row.addWidget(width_spin)
            custom_row.addSpacing(4)
            custom_row.addWidget(height_caption)
            custom_row.addWidget(height_spin)
            custom_row.addStretch(1)
            custom_row_host.setVisible(False)
            row_layout.addWidget(custom_row_host)

            modules_layout.addWidget(row_host)
            self._home_module_tier_groups[definition.id] = tier_group
            self._home_module_tier_buttons[definition.id] = tier_buttons
            self._home_module_custom_buttons[definition.id] = custom_button
            self._home_module_custom_rows[definition.id] = custom_row_host
            self._home_module_size_labels[definition.id] = size_label
            self._home_module_controls[definition.id] = (
                toggle,
                width_spin,
                height_spin,
                up_button,
                down_button,
            )
        reset_button = QPushButton("应用推荐布局", modules_group)
        reset_button.setObjectName("HomeSettingsResetLayoutButton")
        reset_button.clicked.connect(self._reset_home_settings_layout)
        modules_layout.addWidget(reset_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(modules_group)

        self._home_module_specs = {
            entry.id: entry for entry in registry.home_plugin().module_definitions()
        }
        self._home_schema_widgets: dict[tuple[str, str], QWidget] = {}
        self._home_schema_readers: dict[tuple[str, str], object] = {}
        self._home_schema_setters: dict[tuple[str, str], object] = {}

        section_nav = QHBoxLayout()
        section_nav.setContentsMargins(0, 0, 0, 0)
        section_nav.setSpacing(6)
        self._home_settings_section_buttons: list[QPushButton] = []
        section_specs = (
            ("layout", "\u5e03\u5c40"),
            ("schedule", "\u65e5\u7a0b"),
            ("content", "\u5185\u5bb9\u4e0e\u6570\u636e"),
            ("appearance", "\u5355\u5361\u5916\u89c2"),
        )
        for index, (section_id, label) in enumerate(section_specs):
            button = QPushButton(label, page)
            button.setObjectName(f"HomeSettingsSection-{section_id}")
            button.setProperty("class", "HomeSettingsSectionButton")
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setMinimumWidth(104)
            button.clicked.connect(
                lambda checked=False, target=index: (
                    self._select_home_settings_section(target)
                    if checked
                    else None
                )
            )
            section_nav.addWidget(button)
            self._home_settings_section_buttons.append(button)
        section_nav.addStretch(1)

        self._home_settings_section_stack = _CurrentPageStack(page)
        self._home_settings_section_stack.setObjectName(
            "HomeSettingsSectionStack"
        )
        self._home_settings_section_stack.setStyleSheet(
            "QStackedWidget#HomeSettingsSectionStack {"
            " background: transparent; border: none; }"
        )

        layout_page = QWidget(self._home_settings_section_stack)
        layout_page.setObjectName("HomeSettingsLayoutSection")
        layout_page_layout = QVBoxLayout(layout_page)
        layout_page_layout.setContentsMargins(0, 0, 0, 0)
        layout_page_layout.setSpacing(10)
        preview_group = QGroupBox("\u5e03\u5c40\u9884\u89c8", layout_page)
        preview_layout = QVBoxLayout(preview_group)
        self._home_layout_preview = HomeLayoutPreviewWidget(preview_group)
        preview_layout.addWidget(self._home_layout_preview)
        layout_page_layout.addWidget(preview_group)
        layout_page_layout.addWidget(modules_group)
        layout_page_layout.addStretch(1)

        module_specs = registry.home_plugin().module_definitions()
        schedule_page = self._build_home_schema_section("schedule", module_specs)
        content_page = self._build_home_schema_section("content", module_specs)
        appearance_page = self._build_home_appearance_section(module_specs)

        self._home_settings_section_stack.addWidget(layout_page)
        self._home_settings_section_stack.addWidget(schedule_page)
        self._home_settings_section_stack.addWidget(content_page)
        self._home_settings_section_stack.addWidget(appearance_page)
        layout.insertLayout(1, section_nav)
        layout.insertWidget(2, self._home_settings_section_stack)

        self._home_module_display_names = {
            definition.id: definition.display_name
            for definition in module_specs
        }
        for controls in self._home_module_controls.values():
            toggle, width_spin, height_spin, _up_button, _down_button = controls
            toggle.toggled.connect(self._refresh_home_layout_preview)
            width_spin.valueChanged.connect(self._refresh_home_layout_preview)
            height_spin.valueChanged.connect(self._refresh_home_layout_preview)
        for module_id in self._home_module_tier_buttons:
            controls = self._home_module_controls.get(module_id)
            if controls is not None:
                controls[1].valueChanged.connect(
                    lambda _value, mid=module_id: self._sync_home_module_tier_buttons(mid)
                )
                controls[2].valueChanged.connect(
                    lambda _value, mid=module_id: self._sync_home_module_tier_buttons(mid)
                )
        self._select_home_settings_section(0)
        layout.addStretch(1)
        self._sync_home_settings_page(self._config)
        return self._scrollable_settings_page(
            page,
            object_name="HomeSettingsPageScroll",
        )

    # -- per-card appearance overrides ------------------------------------
    def _build_home_appearance_section(self, specs: object) -> QWidget:
        """Master-detail appearance inspector: module list + per-card controls."""
        page = QWidget(self._home_settings_section_stack)
        page.setObjectName("HomeSettingsAppearanceSection")
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(10)

        panel = QFrame(page)
        panel.setObjectName("HomeAppearancePanel")
        panel_layout = QHBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(0)

        self._home_appearance_list = QListWidget(panel)
        self._home_appearance_list.setObjectName("HomeAppearanceModuleList")
        self._home_appearance_list.setFixedWidth(172)
        self._home_appearance_list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._home_appearance_list.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        panel_layout.addWidget(self._home_appearance_list)

        self._home_appearance_stack = QStackedWidget(panel)
        self._home_appearance_stack.setObjectName("HomeAppearanceStack")
        panel_layout.addWidget(self._home_appearance_stack, 1)

        self._home_appearance_controls: dict[str, dict[str, object]] = {}
        self._home_appearance_specs = {spec.id: spec for spec in specs}
        self._home_appearance_module_ids: list[str] = []
        for spec in specs:
            self._home_appearance_module_ids.append(spec.id)
            item = QListWidgetItem(spec.display_name)
            item.setData(Qt.ItemDataRole.UserRole, spec.id)
            self._home_appearance_list.addItem(item)
            self._home_appearance_stack.addWidget(
                self._build_home_appearance_inspector(spec)
            )
        self._home_appearance_list.currentRowChanged.connect(
            self._home_appearance_stack.setCurrentIndex
        )
        if self._home_appearance_module_ids:
            self._home_appearance_list.setCurrentRow(0)

        page_layout.addWidget(panel)
        hint = QLabel(
            "左侧选择卡片，右侧调整外观；未改动的项目继承全局 S7 外观。"
            "强调色会实时反映到“布局”预览，应用后主页卡片生效。",
            page,
        )
        hint.setProperty("class", "SettingsCaption")
        hint.setWordWrap(True)
        page_layout.addWidget(hint)
        page_layout.addStretch(1)
        return page

    def _build_home_appearance_inspector(self, spec: object) -> QWidget:
        page = QWidget(self._home_appearance_stack)
        page.setObjectName(f"HomeAppearanceInspector-{spec.id}")
        outer = QHBoxLayout(page)
        outer.setContentsMargins(18, 14, 18, 14)
        outer.setSpacing(18)

        column = QVBoxLayout()
        column.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel(spec.display_name, page)
        title.setObjectName("HomeAppearanceInspectorTitle")
        state = QLabel("继承全局", page)
        state.setObjectName(f"HomeAppearanceState-{spec.id}")
        state.setProperty("class", "HomeAppearanceStateChip")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(state)
        column.addLayout(header)

        controls: dict[str, object] = {}

        accent_caption = QLabel("强调色", page)
        accent_caption.setProperty("class", "HomeAppearanceFieldLabel")
        accent_caption.setFixedWidth(62)
        accent_row = QHBoxLayout()
        accent_row.setSpacing(8)
        accent_row.addWidget(accent_caption)
        accent_group = QButtonGroup(page)
        accent_group.setExclusive(True)
        inherit_chip = QPushButton("继承", page)
        inherit_chip.setObjectName(f"HomeAppearanceAccent-{spec.id}-inherit")
        inherit_chip.setProperty("class", "HomeAppearanceInheritChip")
        inherit_chip.setCheckable(True)
        inherit_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        inherit_chip.setToolTip("跟随全局强调色")
        accent_group.addButton(inherit_chip)
        accent_row.addWidget(inherit_chip)
        for label, value in ACCENT_PRESETS:
            if not value:
                continue
            swatch = QPushButton(page)
            swatch.setObjectName(
                f"HomeAppearanceAccent-{spec.id}-{value.lstrip('#')}"
            )
            swatch.setCheckable(True)
            swatch.setCursor(Qt.CursorShape.PointingHandCursor)
            swatch.setToolTip(label)
            swatch.setFixedSize(22, 22)
            swatch.setProperty("accent_value", value)
            swatch.setStyleSheet(
                f"QPushButton {{ background-color: {value};"
                " border: 2px solid rgba(255, 255, 255, 30); border-radius: 11px;"
                " padding: 0; min-width: 22px; max-width: 22px;"
                " min-height: 22px; max-height: 22px; }"
                "QPushButton:hover { border: 2px solid rgba(255, 255, 255, 170); }"
                "QPushButton:checked { border: 2px solid #f2f6fb; }"
            )
            accent_group.addButton(swatch)
            accent_row.addWidget(swatch)
        accent_row.addStretch(1)
        column.addLayout(accent_row)
        controls["accent_group"] = accent_group
        controls["accent_inherit"] = inherit_chip
        accent_group.buttonClicked.connect(
            lambda _button, mid=spec.id: self._on_home_appearance_edited(mid)
        )

        opacity_slider = QSlider(Qt.Orientation.Horizontal, page)
        opacity_slider.setObjectName(f"HomeAppearanceOpacity-{spec.id}")
        opacity_slider.setRange(50, 100)
        opacity_slider.setSingleStep(1)
        opacity_slider.setPageStep(5)
        opacity_slider.setFixedWidth(220)
        opacity_slider.setToolTip("卡片背景不透明度")
        opacity_value = QLabel("", page)
        opacity_value.setObjectName(f"HomeAppearanceOpacityValue-{spec.id}")
        opacity_value.setProperty("class", "HomeAppearanceValue")
        opacity_value.setFixedWidth(44)
        opacity_reset = QPushButton("重置", page)
        opacity_reset.setObjectName(f"HomeAppearanceResetOpacity-{spec.id}")
        opacity_reset.setProperty("class", "HomeAppearanceResetLink")
        opacity_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        opacity_reset.setToolTip("恢复继承全局")
        column.addLayout(
            self._home_appearance_slider_row(
                page, "不透明度", opacity_slider, opacity_value, opacity_reset
            )
        )
        controls["opacity"] = opacity_slider
        controls["opacity_value"] = opacity_value
        controls["opacity_reset"] = opacity_reset
        opacity_slider.valueChanged.connect(
            lambda _value, mid=spec.id: self._on_home_appearance_slider(mid, "opacity")
        )
        opacity_reset.clicked.connect(
            lambda _checked=False, mid=spec.id: self._reset_home_appearance_field(
                mid, "opacity"
            )
        )

        radius_slider = QSlider(Qt.Orientation.Horizontal, page)
        radius_slider.setObjectName(f"HomeAppearanceRadius-{spec.id}")
        radius_slider.setRange(0, 24)
        radius_slider.setSingleStep(1)
        radius_slider.setPageStep(4)
        radius_slider.setFixedWidth(220)
        radius_slider.setToolTip("卡片圆角半径（像素）")
        radius_value = QLabel("", page)
        radius_value.setObjectName(f"HomeAppearanceRadiusValue-{spec.id}")
        radius_value.setProperty("class", "HomeAppearanceValue")
        radius_value.setFixedWidth(44)
        radius_reset = QPushButton("重置", page)
        radius_reset.setObjectName(f"HomeAppearanceResetRadius-{spec.id}")
        radius_reset.setProperty("class", "HomeAppearanceResetLink")
        radius_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        radius_reset.setToolTip("恢复继承全局")
        column.addLayout(
            self._home_appearance_slider_row(
                page, "圆角", radius_slider, radius_value, radius_reset
            )
        )
        controls["radius"] = radius_slider
        controls["radius_value"] = radius_value
        controls["radius_reset"] = radius_reset
        radius_slider.valueChanged.connect(
            lambda _value, mid=spec.id: self._on_home_appearance_slider(mid, "radius")
        )
        radius_reset.clicked.connect(
            lambda _checked=False, mid=spec.id: self._reset_home_appearance_field(
                mid, "radius"
            )
        )

        density_caption = QLabel("密度", page)
        density_caption.setProperty("class", "HomeAppearanceFieldLabel")
        density_caption.setFixedWidth(62)
        density_row = QHBoxLayout()
        density_row.setSpacing(6)
        density_row.addWidget(density_caption)
        density_group = QButtonGroup(page)
        density_group.setExclusive(True)
        density_buttons: dict[str, QPushButton] = {}
        density_options = (("跟随全局", ""),) + tuple(
            (label, value) for label, value in DENSITY_LABELS
        )
        for label, value in density_options:
            button = QPushButton(label, page)
            button.setObjectName(
                f"HomeAppearanceDensity-{spec.id}-{value or 'inherit'}"
            )
            button.setProperty("class", "HomeSettingsSegmentButton")
            button.setProperty("density_value", value)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            density_group.addButton(button)
            density_row.addWidget(button)
            density_buttons[value] = button
        density_row.addStretch(1)
        column.addLayout(density_row)
        controls["density_group"] = density_group
        controls["density_buttons"] = density_buttons
        density_group.buttonClicked.connect(
            lambda _button, mid=spec.id: self._on_home_appearance_edited(mid)
        )

        column.addStretch(1)

        preview = _HomeAppearancePreview(spec.display_name, page)
        preview.setObjectName(f"HomeAppearancePreview-{spec.id}")
        outer.addLayout(column, 1)
        outer.addWidget(preview, 0, Qt.AlignmentFlag.AlignTop)

        controls["state"] = state
        controls["preview"] = preview
        self._home_appearance_controls[spec.id] = controls
        return page

    @staticmethod
    def _home_appearance_slider_row(
        page: QWidget,
        caption: str,
        slider: QSlider,
        value_label: QLabel,
        reset_button: QPushButton,
    ) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(8)
        label = QLabel(caption, page)
        label.setProperty("class", "HomeAppearanceFieldLabel")
        label.setFixedWidth(62)
        row.addWidget(label)
        row.addWidget(slider)
        row.addWidget(value_label)
        row.addWidget(reset_button)
        row.addStretch(1)
        return row

    def _home_appearance_payload_for(self, module_id: str) -> dict[str, object]:
        controls = self._home_appearance_controls.get(module_id)
        if controls is None:
            return {}
        payload: dict[str, object] = {}
        accent_button = controls["accent_group"].checkedButton()
        accent = accent_button.property("accent_value") if accent_button is not None else None
        if isinstance(accent, str) and accent:
            payload["accent_color"] = accent
        opacity_slider = controls["opacity"]
        if bool(opacity_slider.property("overridden")):
            payload["opacity"] = round(int(opacity_slider.value()) / 100, 2)
        radius_slider = controls["radius"]
        if bool(radius_slider.property("overridden")):
            payload["radius"] = int(radius_slider.value())
        density_button = controls["density_group"].checkedButton()
        density = density_button.property("density_value") if density_button is not None else ""
        if isinstance(density, str) and density:
            payload["density"] = density
        return payload

    def _apply_home_appearance_payload(
        self,
        module_id: str,
        payload: dict[str, object],
    ) -> None:
        controls = self._home_appearance_controls.get(module_id)
        if controls is None:
            return
        accent = str(payload.get("accent_color") or "")
        accent_target = controls["accent_inherit"]
        for button in controls["accent_group"].buttons():
            value = button.property("accent_value")
            if isinstance(value, str) and value == accent:
                accent_target = button
                break
        accent_target.setChecked(True)

        opacity = payload.get("opacity")
        self._set_home_appearance_slider(
            module_id,
            "opacity",
            round(
                float(opacity) * 100
                if opacity is not None
                else DEFAULT_CARD_OPACITY * 100
            ),
            opacity is not None,
        )
        radius = payload.get("radius")
        self._set_home_appearance_slider(
            module_id,
            "radius",
            int(radius) if radius is not None else int(DEFAULT_CARD_RADIUS),
            radius is not None,
        )

        density = str(payload.get("density") or "")
        density_buttons = controls["density_buttons"]
        target = density_buttons.get(density) or density_buttons[""]
        target.setChecked(True)

    def _set_home_appearance_slider(
        self,
        module_id: str,
        key: str,
        value: int,
        overridden: bool,
    ) -> None:
        controls = self._home_appearance_controls.get(module_id)
        if controls is None:
            return
        slider = controls[key]
        blocked = slider.blockSignals(True)
        slider.setValue(int(value))
        slider.blockSignals(blocked)
        slider.setProperty("overridden", bool(overridden))

    def _on_home_appearance_slider(self, module_id: str, key: str) -> None:
        controls = self._home_appearance_controls.get(module_id)
        if controls is None:
            return
        controls[key].setProperty("overridden", True)
        self._on_home_appearance_edited(module_id)

    def _reset_home_appearance_field(self, module_id: str, key: str) -> None:
        controls = self._home_appearance_controls.get(module_id)
        if controls is None:
            return
        if key == "opacity":
            self._set_home_appearance_slider(
                module_id, "opacity", round(DEFAULT_CARD_OPACITY * 100), False
            )
        else:
            self._set_home_appearance_slider(
                module_id, "radius", int(DEFAULT_CARD_RADIUS), False
            )
        self._on_home_appearance_edited(module_id)

    def _on_home_appearance_edited(self, module_id: str) -> None:
        self._refresh_home_appearance_inspector(module_id)
        self._refresh_home_layout_preview()
        self._mark_dirty()

    def _resolved_home_appearance(self, module_id: str) -> dict[str, object]:
        payload = self._home_appearance_payload_for(module_id)
        spec = self._home_appearance_specs.get(module_id)
        fallback_accent = DEFAULT_CARD_ACCENT
        if spec is not None:
            spec_color = spec.visual_overrides.get("preview_color")
            if spec_color:
                fallback_accent = str(spec_color)
        return {
            "accent": str(payload.get("accent_color") or fallback_accent),
            "accent_overridden": "accent_color" in payload,
            "opacity": float(payload.get("opacity") or DEFAULT_CARD_OPACITY),
            "radius": int(payload.get("radius", DEFAULT_CARD_RADIUS)),
            "density": str(payload.get("density") or DEFAULT_CARD_DENSITY),
            "payload": payload,
        }

    def _refresh_home_appearance_inspector(self, module_id: str) -> None:
        controls = self._home_appearance_controls.get(module_id)
        spec = self._home_appearance_specs.get(module_id)
        if controls is None or spec is None:
            return
        resolved = self._resolved_home_appearance(module_id)
        payload = resolved["payload"]

        chip = controls["state"]
        chip.setText("继承全局" if not payload else f"已覆盖 {len(payload)} 项")
        chip.setProperty("overridden", bool(payload))
        chip.style().unpolish(chip)
        chip.style().polish(chip)

        opacity_slider = controls["opacity"]
        opacity_overridden = bool(opacity_slider.property("overridden"))
        opacity_value = controls["opacity_value"]
        opacity_value.setText(f"{int(opacity_slider.value())}%")
        opacity_value.setProperty("overridden", opacity_overridden)
        opacity_value.style().unpolish(opacity_value)
        opacity_value.style().polish(opacity_value)
        controls["opacity_reset"].setVisible(opacity_overridden)

        radius_slider = controls["radius"]
        radius_overridden = bool(radius_slider.property("overridden"))
        radius_value = controls["radius_value"]
        radius_value.setText(f"{int(radius_slider.value())} px")
        radius_value.setProperty("overridden", radius_overridden)
        radius_value.style().unpolish(radius_value)
        radius_value.style().polish(radius_value)
        controls["radius_reset"].setVisible(radius_overridden)

        preview = controls["preview"]
        preview.apply(
            name=spec.display_name,
            accent=str(resolved["accent"]),
            accent_overridden=bool(resolved["accent_overridden"]),
            opacity=float(resolved["opacity"]),
            radius=int(resolved["radius"]),
            density=str(resolved["density"]),
        )
        if module_id in self._home_appearance_module_ids:
            row = self._home_appearance_module_ids.index(module_id)
            item = self._home_appearance_list.item(row)
            if item is not None:
                item.setIcon(self._home_appearance_swatch_icon(str(resolved["accent"])))

    @staticmethod
    def _home_appearance_swatch_icon(color: str) -> QIcon:
        pixmap = QPixmap(14, 14)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(2, 2, 10, 10)
        painter.end()
        return QIcon(pixmap)

    def _sync_home_appearance_controls(self, settings: dict[str, object]) -> None:
        for module_id in list(getattr(self, "_home_appearance_controls", {})):
            payload = get_module_appearance(settings, module_id)
            self._apply_home_appearance_payload(module_id, payload)
            self._refresh_home_appearance_inspector(module_id)

    def _write_home_appearance_controls(self, settings: dict[str, object]) -> None:
        for module_id in list(getattr(self, "_home_appearance_controls", {})):
            payload = self._home_appearance_payload_for(module_id)
            set_module_appearance(settings, module_id, payload or None)
        normalize_module_appearance(settings)

    # -- schema-driven Home module data forms -----------------------------
    def _build_home_schema_section(
        self,
        section_id: str,
        specs: object,
    ) -> QWidget:
        """Render every module data field declared for one settings section."""
        page = QWidget(self._home_settings_section_stack)
        page.setObjectName(
            {
                "schedule": "HomeSettingsScheduleSection",
                "content": "HomeSettingsContentSection",
            }.get(section_id, "HomeSettingsContentSection")
        )
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.setSpacing(10)
        grouped: dict[str, list[SettingField]] = {}
        for module_id, field in spec_schema_fields(specs, section=section_id):
            if field.editor == SETTING_EDITOR_RUNTIME:
                continue
            grouped.setdefault(module_id, []).append(field)
        for module_id, fields in grouped.items():
            group = self._build_home_schema_group(module_id, fields, page)
            if group is not None:
                page_layout.addWidget(group)
        page_layout.addStretch(1)
        return page

    def _build_home_schema_group(
        self,
        module_id: str,
        fields: list[SettingField],
        parent: QWidget,
    ) -> QGroupBox | None:
        spec = self._home_module_specs.get(module_id)
        title = next((entry.group_title for entry in fields if entry.group_title), "")
        if not title:
            title = spec.display_name if spec is not None else module_id
        group = QGroupBox(title, parent)
        group_layout = QVBoxLayout(group)
        rendered = 0
        for field in fields:
            editor = self._create_home_field_editor(module_id, field, group)
            if editor is not None:
                group_layout.addWidget(editor)
                rendered += 1
        if rendered == 0:
            group.deleteLater()
            return None
        return group

    def _create_home_field_editor(
        self,
        module_id: str,
        field: SettingField,
        parent: QWidget,
    ) -> QWidget | None:
        builders = {
            "program_usage_window": self._build_program_usage_field,
            "schedule_editor": self._build_schedule_field,
            "bookmarks_editor": self._build_bookmarks_field,
            "weather_form": self._build_weather_field,
        }
        builder = builders.get(field.editor)
        if builder is not None:
            return builder(module_id, field, parent)
        return self._build_generic_home_field(module_id, field, parent)

    def _build_program_usage_field(
        self,
        module_id: str,
        field: SettingField,
        parent: QWidget,
    ) -> QWidget:
        row = QWidget(parent)
        row.setObjectName(f"HomeSchemaEditor-{module_id}-{field.key}")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        caption = QLabel(field.help_text or field.label, row)
        caption.setWordWrap(True)
        row_layout.addWidget(caption, 1)
        combo = QComboBox(row)
        combo.setObjectName(
            "HomeProgramUsageWindowCombo"
            if field.key == "program_usage_window_days"
            else f"HomeSchemaField-{module_id}-{field.key}"
        )
        for text, value in field.choices:
            combo.addItem(text, value)
        row_layout.addWidget(combo)
        if field.key == "program_usage_window_days":
            self._home_program_usage_window_combo = combo
            clear_button = QPushButton("清除统计", row)
            clear_button.setObjectName("HomeProgramUsageClearButton")
            clear_button.clicked.connect(self._confirm_clear_program_usage)
            row_layout.addWidget(clear_button)
        return row

    def _build_schedule_field(
        self,
        _module_id: str,
        _field: SettingField,
        parent: QWidget,
    ) -> QWidget:
        editor = HomeScheduleEditor(parent)
        self._home_schedule_editor = editor
        return editor

    def _build_bookmarks_field(
        self,
        _module_id: str,
        _field: SettingField,
        parent: QWidget,
    ) -> QWidget:
        editor = HomeBookmarksEditor(parent)
        self._home_bookmarks_editor = editor
        return editor

    def _build_weather_field(
        self,
        _module_id: str,
        _field: SettingField,
        parent: QWidget,
    ) -> QWidget:
        container = QWidget(parent)
        container.setObjectName("HomeWeatherEditor")
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(8)

        weather_form = QFormLayout()
        self._home_weather_city_input = QLineEdit(container)
        self._home_weather_city_input.setObjectName("HomeSettingsWeatherCityInput")
        self._home_weather_city_input.setPlaceholderText("\u8f93\u5165\u4e2d\u6587\u6216\u82f1\u6587\u57ce\u5e02\u540d")
        self._home_weather_search_button = QPushButton("\u641c\u7d22", container)
        self._home_weather_search_button.setObjectName("HomeSettingsWeatherSearchButton")
        weather_search_row = QHBoxLayout()
        weather_search_row.setContentsMargins(0, 0, 0, 0)
        weather_search_row.addWidget(self._home_weather_city_input, 1)
        weather_search_row.addWidget(self._home_weather_search_button)
        weather_form.addRow("\u5929\u6c14\u57ce\u5e02", weather_search_row)

        self._home_weather_location_combo = QComboBox(container)
        self._home_weather_location_combo.setObjectName("HomeSettingsWeatherLocationCombo")
        self._home_weather_location_combo.addItem("\u8bf7\u5148\u641c\u7d22\u5e76\u9009\u62e9\u57ce\u5e02", None)
        self._home_weather_location_combo.setEnabled(False)
        weather_form.addRow("\u641c\u7d22\u7ed3\u679c", self._home_weather_location_combo)

        self._home_weather_summary_input = QLineEdit(container)
        self._home_weather_summary_input.setObjectName("HomeSettingsWeatherSummaryInput")
        self._home_weather_summary_input.setReadOnly(True)
        weather_form.addRow("\u5f53\u524d\u5929\u6c14", self._home_weather_summary_input)
        container_layout.addLayout(weather_form)

        self._home_weather_search_status = QLabel(
            "\u641c\u7d22\u540e\u9009\u62e9\u51c6\u786e\u7684\u57ce\u5e02\u3002",
            container,
        )
        self._home_weather_search_status.setObjectName("HomeSettingsWeatherSearchStatus")
        self._home_weather_search_status.setWordWrap(True)
        container_layout.addWidget(self._home_weather_search_status)
        attribution = QLabel(
            "\u5929\u6c14\u6570\u636e\uff1aOpen-Meteo\uff1b\u641c\u7d22\u6570\u636e \u00a9 OpenStreetMap contributors",
            container,
        )
        attribution.setObjectName("HomeSettingsWeatherAttribution")
        attribution.setWordWrap(True)
        container_layout.addWidget(attribution)

        self._home_weather_search_button.clicked.connect(
            self._request_home_weather_search
        )
        self._home_weather_city_input.returnPressed.connect(
            self._request_home_weather_search
        )
        self._home_weather_city_input.textEdited.connect(
            self._on_home_weather_city_edited
        )
        self._home_weather_location_combo.currentIndexChanged.connect(
            self._on_home_weather_location_selected
        )
        return container

    def _build_generic_home_field(
        self,
        module_id: str,
        field: SettingField,
        parent: QWidget,
    ) -> QWidget | None:
        """Auto-generate an editor for a plain declared field (no custom editor)."""
        key = (module_id, field.key)
        object_name = f"HomeSchemaField-{module_id}-{field.key}"
        if field.kind == "bool":
            checkbox = QCheckBox(field.label, parent)
            checkbox.setObjectName(object_name)
            checkbox.toggled.connect(self._mark_dirty)
            self._home_schema_widgets[key] = checkbox
            self._home_schema_readers[key] = checkbox.isChecked
            self._home_schema_setters[key] = checkbox.setChecked
            return checkbox

        if field.kind not in {"int", "choice", "text"}:
            return None
        row = QWidget(parent)
        row.setObjectName(f"HomeSchemaEditor-{module_id}-{field.key}")
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        caption = QLabel(field.help_text or field.label, row)
        caption.setWordWrap(True)
        row_layout.addWidget(caption, 1)
        if field.kind == "int":
            control = QSpinBox(row)
            control.setObjectName(object_name)
            control.setRange(field.minimum, field.maximum)
            self._home_schema_readers[key] = control.value
            self._home_schema_setters[key] = control.setValue
        elif field.kind == "choice":
            control = QComboBox(row)
            control.setObjectName(object_name)
            for text, value in field.choices:
                control.addItem(text, value)
            self._home_schema_readers[key] = control.currentData
            self._home_schema_setters[key] = control.setCurrentIndex
            control.setProperty("schema_choices", True)
        else:
            control = QLineEdit(row)
            control.setObjectName(object_name)
            self._home_schema_readers[key] = control.text
            self._home_schema_setters[key] = control.setText
        control.setMinimumWidth(140)
        row_layout.addWidget(control)
        self._home_schema_widgets[key] = control
        return row

    def _sync_home_schema_fields(self, settings: dict[str, object]) -> None:
        for (module_id, key), setter in getattr(self, "_home_schema_setters", {}).items():
            spec = getattr(self, "_home_module_specs", {}).get(module_id)
            field = spec.setting(key) if spec is not None else None
            if field is None:
                continue
            value = field.coerce(
                get_module_setting(settings, module_id, key, default=field.default)
            )
            widget = self._home_schema_widgets.get((module_id, key))
            if field.kind == "choice" and widget is not None and isinstance(widget, QComboBox):
                index = widget.findData(value)
                setter(max(0, index))
            else:
                setter(value)

    def _write_home_schema_fields(self, settings: dict[str, object]) -> None:
        for (module_id, key), reader in getattr(self, "_home_schema_readers", {}).items():
            spec = getattr(self, "_home_module_specs", {}).get(module_id)
            field = spec.setting(key) if spec is not None else None
            if field is None:
                continue
            set_module_setting(settings, module_id, key, field.coerce(reader()))

    def _scrollable_settings_page(
        self,
        page: QWidget,
        *,
        object_name: str,
        maximum_content_width: int = SETTINGS_CONTENT_MAX_WIDTH,
    ) -> QScrollArea:
        page.setMaximumWidth(maximum_content_width)
        scroll = QScrollArea(self)
        scroll.setObjectName(object_name)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop
        )
        scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        scroll.viewport().setAutoFillBackground(False)
        scroll.setStyleSheet(
            f"QScrollArea#{object_name} {{ background: transparent; border: none; }}"
            f"QScrollArea#{object_name} > QWidget > QWidget {{ background: transparent; }}"
        )
        scroll.setWidget(page)
        return scroll

    def _confirm_clear_program_usage(self) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("清除常用程序统计")
        box.setText("确定清除已记录的程序启动次数吗？")
        box.setInformativeText("清除后将从零开始重新统计，此操作无法撤销。")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() == QMessageBox.StandardButton.Yes:
            self.home_program_usage_clear_requested.emit()

    def _request_home_weather_search(self) -> None:
        query = " ".join(self._home_weather_city_input.text().split())
        if not query:
            self._home_weather_search_status.setText("\u8bf7\u5148\u8f93\u5165\u57ce\u5e02\u540d\u3002")
            return
        self._home_weather_search_query = query
        self._home_weather_search_button.setEnabled(False)
        self._home_weather_search_status.setText("\u6b63\u5728\u641c\u7d22\u57ce\u5e02\u2026")
        blocked = self._home_weather_location_combo.blockSignals(True)
        self._home_weather_location_combo.clear()
        self._home_weather_location_combo.addItem("\u6b63\u5728\u641c\u7d22\u2026", None)
        self._home_weather_location_combo.setEnabled(False)
        self._home_weather_location_combo.blockSignals(blocked)
        self.home_weather_search_requested.emit(query)

    def _on_home_weather_city_edited(self, _text: str) -> None:
        self._home_weather_selected_location = None
        self._home_weather_search_status.setText(
            "\u8bf7\u641c\u7d22\u5e76\u9009\u62e9\u51c6\u786e\u7684\u57ce\u5e02\u3002"
        )

    def _on_home_weather_location_selected(self, index: int) -> None:
        payload = self._home_weather_location_combo.itemData(index)
        if not isinstance(payload, dict):
            return
        self._home_weather_selected_location = dict(payload)
        self._home_weather_city_input.setText(str(payload.get("city") or ""))
        self._home_weather_summary_input.clear()
        self._home_weather_search_status.setText(
            f"\u5df2\u9009\u62e9\uff1a{self._home_weather_location_combo.itemText(index)}"
        )

    def set_home_weather_location_results(
        self,
        query: str,
        locations: list[object],
        *,
        error: str = "",
    ) -> None:
        if " ".join(str(query).split()).casefold() != " ".join(
            self._home_weather_city_input.text().split()
        ).casefold():
            return
        self._home_weather_search_button.setEnabled(True)
        blocked = self._home_weather_location_combo.blockSignals(True)
        self._home_weather_location_combo.clear()
        self._home_weather_location_combo.addItem("\u8bf7\u9009\u62e9\u57ce\u5e02", None)
        added = 0
        for location in locations:
            payload = self._home_weather_location_payload(location)
            if payload is None:
                continue
            label_parts = [
                str(payload.get(key) or "").strip()
                for key in ("city", "admin1", "country")
            ]
            label = ", ".join(dict.fromkeys(part for part in label_parts if part))
            self._home_weather_location_combo.addItem(label, payload)
            added += 1
        self._home_weather_location_combo.setCurrentIndex(0)
        self._home_weather_location_combo.setEnabled(added > 0)
        self._home_weather_location_combo.blockSignals(blocked)
        if error:
            self._home_weather_search_status.setText(str(error))
        elif added:
            self._home_weather_search_status.setText(
                "\u8bf7\u9009\u62e9\u56fd\u5bb6\u548c\u5730\u533a\u6b63\u786e\u7684\u57ce\u5e02\u3002"
            )
        else:
            self._home_weather_search_status.setText(
                "\u672a\u627e\u5230\u5339\u914d\u57ce\u5e02\uff0c\u8bf7\u5c1d\u8bd5\u5176\u4ed6\u540d\u79f0\u3002"
            )

    def _home_weather_location_payload(
        self,
        location: object,
    ) -> dict[str, object] | None:
        if isinstance(location, dict):
            source = location
            value = lambda key, default="": source.get(key, default)
        else:
            value = lambda key, default="": getattr(location, key, default)
        try:
            latitude = float(value("latitude"))
            longitude = float(value("longitude"))
        except (TypeError, ValueError):
            return None
        city = str(value("name") or value("city") or "").strip()
        if not city:
            return None
        return {
            "city": city,
            "country": str(value("country") or "").strip(),
            "admin1": str(value("admin1") or "").strip(),
            "latitude": latitude,
            "longitude": longitude,
            "location_provider": str(
                value("provider") or value("location_provider") or ""
            ).strip(),
        }

    def _home_weather_selection_is_valid(self) -> bool:
        city = " ".join(self._home_weather_city_input.text().split())
        if not city:
            return True
        selected = self._home_weather_selected_location
        if isinstance(selected, dict):
            selected_city = " ".join(str(selected.get("city") or "").split())
            if selected_city.casefold() == city.casefold():
                return True
        saved_city = " ".join(
            str(self._home_weather_saved_payload.get("city") or "").split()
        )
        return bool(saved_city and saved_city.casefold() == city.casefold())

    def _home_tab_for_config(self, config: Configuration):
        for tab in config.panel_tabs:
            if tab.content_kind == "widget" and tab.widget_type == "home":
                return tab
        return None

    def _home_settings_from_config(self, config: Configuration) -> dict[str, object]:
        registry = BuiltinWidgetRegistry()
        settings = registry.home_plugin().default_settings()
        tab = self._home_tab_for_config(config)
        if tab is not None and isinstance(tab.widget_settings, dict):
            settings.update(tab.widget_settings)
        return settings

    def _home_default_span_value(self, module_id: str) -> tuple[int, int]:
        spec = self._home_layout_specs().get(module_id)
        if spec is None:
            return (2, 1)
        return (spec.default_w, spec.default_h)

    def _home_preview_colors(self) -> dict[str, str]:
        registry = BuiltinWidgetRegistry()
        colors: dict[str, str] = {}
        for definition in registry.home_plugin().module_definitions():
            value = definition.visual_overrides.get("preview_color")
            if value:
                colors[definition.id] = str(value)
        for module_id in getattr(self, "_home_appearance_controls", {}):
            accent = self._home_appearance_payload_for(module_id).get("accent_color")
            if isinstance(accent, str) and accent:
                colors[module_id] = accent
        return colors

    def _home_layout_specs(self) -> dict[str, HomeLayoutSpec]:
        registry = BuiltinWidgetRegistry()
        return layout_specs_from_widgets(registry.home_plugin().module_definitions())

    def _home_span_value(
        self,
        settings: dict[str, object],
        module_id: str,
    ) -> tuple[int, int]:
        default_width, default_height = self._home_default_span_value(module_id)
        layout = settings.get("module_layout")
        if isinstance(layout, dict):
            value = layout.get(module_id)
            if isinstance(value, dict):
                try:
                    return (
                        max(1, min(8, int(value.get("w", default_width)))),
                        max(1, min(3, int(value.get("h", default_height)))),
                    )
                except (TypeError, ValueError):
                    return (default_width, default_height)
        spans = settings.get("module_spans")
        value = spans.get(module_id) if isinstance(spans, dict) else None
        if isinstance(value, dict):
            width_value = value.get("w", value.get("width", default_width))
            height_value = value.get("h", value.get("height", default_height))
        else:
            width_value = value if value is not None else default_width
            height_value = default_height
        try:
            width = int(width_value)
            height = int(height_value)
        except (TypeError, ValueError):
            return (default_width, default_height)
        return (max(1, min(8, width)), max(1, min(3, height)))

    def _sync_home_settings_page(self, config: Configuration | None = None) -> None:
        if not hasattr(self, "_home_module_controls"):
            return
        config = config or self._config
        settings = self._home_settings_from_config(config)
        self._home_reduced_motion.setChecked(bool(settings.get("reduced_motion", False)))
        visible_modules = [
            str(entry)
            for entry in settings.get("modules", [])
            if isinstance(entry, str)
        ]
        if visible_modules:
            known = set(self._home_module_controls)
            remainder = [mid for mid in self._home_module_order if mid not in visible_modules]
            self._home_module_order = [
                mid for mid in visible_modules if mid in known
            ] + remainder
        for module_id, controls in self._home_module_controls.items():
            toggle, width_spin, height_spin, up_button, down_button = controls
            custom_button = self._home_module_custom_buttons.get(module_id)
            if custom_button is not None:
                blocked_custom = custom_button.blockSignals(True)
                custom_button.setChecked(False)
                custom_button.blockSignals(blocked_custom)
            toggle.setChecked(module_id in visible_modules)
            width, height = self._home_span_value(settings, module_id)
            blocked_width = width_spin.blockSignals(True)
            blocked_height = height_spin.blockSignals(True)
            width_spin.setValue(width)
            height_spin.setValue(height)
            width_spin.blockSignals(blocked_width)
            height_spin.blockSignals(blocked_height)
            self._sync_home_module_tier_buttons(module_id)
        self._sync_home_order_buttons()
        self._sync_home_schema_fields(settings)
        self._sync_home_appearance_controls(settings)
        usage_days = 30 if get_module_setting(settings, "recent", "program_usage_window_days") == 30 else 7
        usage_index = self._home_program_usage_window_combo.findData(usage_days)
        self._home_program_usage_window_combo.setCurrentIndex(max(0, usage_index))

        reminders = get_module_setting(settings, "schedule", "reminders", default=[])
        self._home_schedule_editor.set_entries(
            list(reminders) if isinstance(reminders, list) else []
        )
        bookmarks = get_module_setting(settings, "bookmarks", "bookmarks", default=[])
        self._home_bookmarks_editor.set_bookmarks(
            list(bookmarks) if isinstance(bookmarks, list) else []
        )

        weather = get_module_setting(settings, "weather", "weather", default={})
        weather = weather if isinstance(weather, dict) else {}
        self._home_weather_saved_payload = dict(weather)
        self._home_weather_city_input.setText(str(weather.get("city") or ""))
        self._home_weather_summary_input.setText(str(weather.get("summary") or ""))
        self._home_weather_selected_location = self._home_weather_location_payload(
            {
                "city": weather.get("city"),
                "country": weather.get("country"),
                "admin1": weather.get("admin1"),
                "latitude": weather.get("latitude"),
                "longitude": weather.get("longitude"),
                "location_provider": weather.get("location_provider"),
            }
        )
        blocked = self._home_weather_location_combo.blockSignals(True)
        self._home_weather_location_combo.clear()
        if self._home_weather_selected_location is not None:
            label_parts = [
                str(self._home_weather_selected_location.get(key) or "").strip()
                for key in ("city", "admin1", "country")
            ]
            label = ", ".join(dict.fromkeys(part for part in label_parts if part))
            self._home_weather_location_combo.addItem(
                label,
                dict(self._home_weather_selected_location),
            )
            self._home_weather_location_combo.setEnabled(True)
            self._home_weather_search_status.setText(f"\u5f53\u524d\u4f4d\u7f6e\uff1a{label}")
        else:
            self._home_weather_location_combo.addItem(
                "\u8bf7\u5148\u641c\u7d22\u5e76\u9009\u62e9\u57ce\u5e02",
                None,
            )
            self._home_weather_location_combo.setEnabled(False)
            self._home_weather_search_status.setText(
                "\u641c\u7d22\u540e\u9009\u62e9\u51c6\u786e\u7684\u57ce\u5e02\u3002"
            )
        self._home_weather_location_combo.blockSignals(blocked)
        self._refresh_home_layout_preview()

    def _select_home_settings_section(self, index: int) -> None:
        if not hasattr(self, "_home_settings_section_stack"):
            return
        index = max(
            0,
            min(self._home_settings_section_stack.count() - 1, int(index)),
        )
        for button_index, button in enumerate(
            self._home_settings_section_buttons
        ):
            blocked = button.blockSignals(True)
            button.setChecked(button_index == index)
            button.blockSignals(blocked)
        self._home_settings_section_stack.setCurrentIndex(index)
        self._home_settings_section_stack.updateGeometry()

    def _refresh_home_layout_preview(self, *_args: object) -> None:
        if not hasattr(self, "_home_layout_preview"):
            return
        settings = self._home_settings_from_config(self._config)
        specs = self._home_layout_specs()
        existing_layout = normalize_home_module_layout(
            list(self._home_module_order),
            specs,
            settings,
        )
        if self._home_layout_reset_requested:
            module_layout = build_recommended_home_layout(
                list(self._home_module_order),
                specs,
            )
        else:
            module_layout = {
                module_id: dict(
                    existing_layout.get(
                        module_id,
                        {"x": 0, "y": 0, "w": 2, "h": 1},
                    )
                )
                for module_id in self._home_module_order
            }
        visible_modules: list[str] = []
        for module_id in self._home_module_order:
            controls = self._home_module_controls.get(module_id)
            if controls is None:
                continue
            toggle, width_spin, height_spin, _up_button, _down_button = controls
            if toggle.isChecked():
                visible_modules.append(module_id)
            value = module_layout.setdefault(
                module_id,
                {"x": 0, "y": 0, "w": 2, "h": 1},
            )
            value["w"] = width_spin.value()
            value["h"] = height_spin.value()
        normalized = normalize_home_module_layout(
            list(self._home_module_order),
            specs,
            {"module_layout": module_layout},
        )
        self._home_layout_preview.set_state(
            normalized,
            visible_modules,
            self._home_module_display_names,
            self._home_preview_colors(),
        )

    def _sync_home_module_tier_buttons(self, module_id: str) -> None:
        controls = self._home_module_controls.get(module_id)
        definition = self._home_module_specs.get(module_id)
        buttons = self._home_module_tier_buttons.get(module_id)
        if controls is None or definition is None or buttons is None:
            return
        _toggle, width_spin, height_spin, _up_button, _down_button = controls
        width = width_spin.value()
        height = height_spin.value()
        custom_button = self._home_module_custom_buttons.get(module_id)
        custom_row = self._home_module_custom_rows.get(module_id)
        custom_active = bool(custom_button is not None and custom_button.isChecked())
        tier = "" if custom_active else definition.tier_for_size(width, height)
        custom_selected = bool(custom_active or not tier)
        if custom_button is not None:
            blocked = custom_button.blockSignals(True)
            custom_button.setChecked(custom_selected)
            custom_button.blockSignals(blocked)
        if custom_row is not None:
            custom_row.setVisible(custom_selected)
        group = self._home_module_tier_groups.get(module_id)
        if group is not None:
            group.setExclusive(False)
        for key, button in buttons.items():
            blocked = button.blockSignals(True)
            button.setChecked(key == tier)
            button.blockSignals(blocked)
        if group is not None:
            group.setExclusive(True)
        label = self._home_module_size_labels.get(module_id)
        if label is not None:
            label.setText(f"{width}×{height}")

    def _on_home_module_tier_clicked(self, module_id: str, tier: str) -> None:
        definition = self._home_module_specs.get(module_id)
        controls = self._home_module_controls.get(module_id)
        if definition is None or controls is None:
            return
        span = definition.tier_span(tier)
        if span is None:
            return
        custom_button = self._home_module_custom_buttons.get(module_id)
        if custom_button is not None and custom_button.isChecked():
            blocked = custom_button.blockSignals(True)
            custom_button.setChecked(False)
            custom_button.blockSignals(blocked)
        _toggle, width_spin, height_spin, _up_button, _down_button = controls
        width = max(width_spin.minimum(), min(width_spin.maximum(), span[0]))
        height = max(height_spin.minimum(), min(height_spin.maximum(), span[1]))
        blocked_width = width_spin.blockSignals(True)
        blocked_height = height_spin.blockSignals(True)
        width_spin.setValue(width)
        height_spin.setValue(height)
        width_spin.blockSignals(blocked_width)
        height_spin.blockSignals(blocked_height)
        self._sync_home_module_tier_buttons(module_id)
        self._refresh_home_layout_preview()

    def _on_home_module_custom_clicked(self, module_id: str, checked: bool) -> None:
        if checked:
            group = self._home_module_tier_groups.get(module_id)
            buttons = self._home_module_tier_buttons.get(module_id, {})
            if group is not None:
                group.setExclusive(False)
                for button in buttons.values():
                    button.setChecked(False)
                group.setExclusive(True)
        self._sync_home_module_tier_buttons(module_id)
        self._refresh_home_layout_preview()

    def _move_home_settings_module(self, module_id: str, delta: int) -> None:
        if module_id not in self._home_module_order:
            return
        index = self._home_module_order.index(module_id)
        target = max(0, min(len(self._home_module_order) - 1, index + delta))
        if target == index:
            return
        self._home_module_order.pop(index)
        self._home_module_order.insert(target, module_id)
        self._sync_home_order_buttons()
        self._refresh_home_layout_preview()
        self._mark_dirty()

    def _sync_home_order_buttons(self) -> None:
        for module_id, controls in self._home_module_controls.items():
            _toggle, _width_spin, _height_spin, up_button, down_button = controls
            index = self._home_module_order.index(module_id)
            up_button.setEnabled(index > 0)
            down_button.setEnabled(index < len(self._home_module_order) - 1)

    def _reset_home_settings_layout(self) -> None:
        registry = BuiltinWidgetRegistry()
        self._home_module_order = [
            definition.id for definition in registry.home_plugin().module_definitions()
        ]
        defaults = registry.home_plugin().default_settings()
        default_visible = set(defaults.get("modules", []))
        for module_id, controls in self._home_module_controls.items():
            toggle, width_spin, height_spin, _up_button, _down_button = controls
            custom_button = self._home_module_custom_buttons.get(module_id)
            if custom_button is not None:
                blocked_custom = custom_button.blockSignals(True)
                custom_button.setChecked(False)
                custom_button.blockSignals(blocked_custom)
            default_width, default_height = self._home_default_span_value(module_id)
            toggle.setChecked(module_id in default_visible)
            blocked_width = width_spin.blockSignals(True)
            blocked_height = height_spin.blockSignals(True)
            width_spin.setValue(default_width)
            height_spin.setValue(default_height)
            width_spin.blockSignals(blocked_width)
            height_spin.blockSignals(blocked_height)
            self._sync_home_module_tier_buttons(module_id)
        self._home_layout_reset_requested = True
        self._sync_home_order_buttons()
        self._refresh_home_layout_preview()
        self._mark_dirty()

    def _build_widgets_page(self) -> QWidget:
        page = QWidget(self)
        page.setObjectName("WidgetSettingsPageContent")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "功能面板",
                "将首页能力作为独立面板添加到桌面。",
                page,
            )
        )
        registry = BuiltinWidgetRegistry()
        cards_host = QWidget(page)
        cards_host.setObjectName("WidgetCatalog")
        cards_grid = QGridLayout(cards_host)
        cards_grid.setContentsMargins(0, 0, 0, 0)
        cards_grid.setSpacing(10)
        for column in range(3):
            cards_grid.setColumnStretch(column, 1)
        self._widget_cards_grid = cards_grid
        self._widget_cards: list[QFrame] = []
        definitions = registry.available_standalone_widgets()
        for index, definition in enumerate(definitions):
            card = self._build_widget_definition_card(definition, cards_host)
            if definition.id == "clock":
                self._clock_widget_card = card
            self._widget_cards.append(card)
            cards_grid.addWidget(card, index // 3, index % 3)
        layout.addWidget(cards_host)
        layout.addStretch(1)
        return self._scrollable_settings_page(
            page,
            object_name="WidgetSettingsPageScroll",
        )

    def _build_widget_definition_card(
        self,
        definition: WidgetDefinition,
        parent: QWidget,
    ) -> QFrame:
        card = QFrame(parent)
        card.setObjectName("WidgetDefinitionCard")
        card.setMinimumWidth(0)
        card.setFixedHeight(158)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        card.setFrameShape(QFrame.Shape.NoFrame)
        card.setStyleSheet(
            "QFrame#WidgetDefinitionCard { "
            f"background: {S7_SURFACE}; border: 1px solid {S7_BORDER}; "
            "border-radius: 8px; }"
            "QFrame#WidgetDefinitionCard:hover { "
            f"border-color: {S7_ACCENT}; }}"
            f"QFrame#WidgetDefinitionCard QLabel {{ color: {S7_ON_SURFACE}; background: transparent; }}"
            "QFrame#WidgetDefinitionCard QPushButton { "
            f"background: {S7_ACCENT}; color: #ffffff; "
            "border-radius: 6px; font-weight: 700; }"
            "QFrame#WidgetDefinitionCard QPushButton:hover { "
            f"background: {S7_ACCENT_HOVER}; }}"
        )
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(10, 9, 10, 10)
        card_layout.setSpacing(8)
        header = QHBoxLayout()
        header.addWidget(QLabel(definition.display_name, card))
        header.addStretch(1)
        button = QPushButton("+", card)
        button.setObjectName(f"AddWidgetPanel-{definition.id}")
        button.setFixedSize(30, 26)
        button.setToolTip(f"创建独立{definition.display_name}")
        button.clicked.connect(
            lambda _checked=False, widget_id=definition.id: self.add_widget_panel_requested.emit(widget_id)
        )
        if definition.id == "clock":
            self._add_clock_panel_button = button
        header.addWidget(button)
        card_layout.addLayout(header)
        preview = QLabel(f"{definition.preview_title}\n{definition.preview_body}", card)
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setWordWrap(True)
        preview.setFixedHeight(88)
        preview.setStyleSheet(
            f"font-size: 13px; font-weight: 500; color: {S7_ON_SURFACE}; "
            f"background: {S7_SURFACE_ALT}; border: 1px solid {S7_BORDER}; "
            "border-radius: 6px; padding: 6px;"
        )
        if definition.id == "clock":
            self._clock_widget_preview = preview
        card_layout.addWidget(preview)
        return card

    def _build_diagnostics_page(self) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "诊断与恢复",
                "检查桌面接管与运行状态，仅在需要时展开高级信息。",
                page,
            )
        )
        self._diagnostics_summary = QPlainTextEdit(page)
        self._diagnostics_summary.setReadOnly(True)
        self._diagnostics_summary.setPlaceholderText("点击刷新诊断状态。")
        self._diagnostics_details = QPlainTextEdit(page)
        self._diagnostics_details.setReadOnly(True)
        self._diagnostics_log_view = QPlainTextEdit(page)
        self._diagnostics_log_view.setReadOnly(True)
        self._diagnostics_log_view.setPlaceholderText("最近日志会显示在这里。")
        self._diagnostics_refresh_button = QPushButton("刷新诊断", page)
        self._diagnostics_restore_icons_button = QPushButton("恢复桌面图标", page)
        self._diagnostics_refresh_takeover_button = QPushButton("刷新桌面接管", page)
        self._diagnostics_open_logs_button = QPushButton("打开日志文件夹", page)
        self._diagnostics_export_button = QPushButton("导出诊断包", page)
        self._diagnostics_refresh_button.clicked.connect(
            self.diagnostics_refresh_requested.emit
        )
        self._diagnostics_restore_icons_button.clicked.connect(
            self.diagnostics_restore_icons_requested.emit
        )
        self._diagnostics_refresh_takeover_button.clicked.connect(
            self.diagnostics_refresh_takeover_requested.emit
        )
        self._diagnostics_open_logs_button.clicked.connect(
            self.diagnostics_open_logs_requested.emit
        )
        self._diagnostics_export_button.clicked.connect(
            self.diagnostics_export_requested.emit
        )
        button_row = FlowLayout()
        button_row.addWidget(self._diagnostics_refresh_button)
        button_row.addWidget(self._diagnostics_restore_icons_button)
        button_row.addWidget(self._diagnostics_refresh_takeover_button)
        button_row.addWidget(self._diagnostics_open_logs_button)
        button_row.addWidget(self._diagnostics_export_button)
        layout.addLayout(button_row)
        layout.addWidget(QLabel("当前状态", page))
        layout.addWidget(self._diagnostics_summary, stretch=2)
        self._diagnostics_advanced_group = QGroupBox("高级详情", page)
        self._diagnostics_advanced_group.setCheckable(True)
        self._diagnostics_advanced_group.setChecked(False)
        advanced_layout = QVBoxLayout(self._diagnostics_advanced_group)
        self._diagnostics_advanced_content = QWidget(self._diagnostics_advanced_group)
        advanced_content_layout = QVBoxLayout(self._diagnostics_advanced_content)
        advanced_content_layout.addWidget(QLabel("路径与进程", self._diagnostics_advanced_content))
        advanced_content_layout.addWidget(self._diagnostics_details, stretch=2)
        advanced_content_layout.addWidget(QLabel("最近日志", self._diagnostics_advanced_content))
        advanced_content_layout.addWidget(self._diagnostics_log_view, stretch=3)
        advanced_layout.addWidget(self._diagnostics_advanced_content)
        self._diagnostics_advanced_content.setVisible(False)
        self._diagnostics_advanced_group.toggled.connect(
            self._diagnostics_advanced_content.setVisible
        )
        layout.addWidget(self._diagnostics_advanced_group, stretch=3)
        return self._scrollable_settings_page(
            page,
            object_name="DiagnosticsSettingsPageScroll",
        )

    def _build_other_page(self) -> QWidget:
        page = QWidget(self)
        self._other_page = page
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        layout.addWidget(
            SettingsPageHeader(
                "其他",
                "管理系统位置、启动行为、更新与恢复工具。",
                page,
            )
        )

        system_group = QGroupBox("系统位置", page)
        system_form = QFormLayout(system_group)
        self._desktop_path_edit = QLineEdit(self._config.desktop.path, system_group)
        browse = QPushButton("选择文件夹", system_group)
        browse.clicked.connect(self._browse_desktop_path)
        path_row = QHBoxLayout()
        path_row.addWidget(self._desktop_path_edit)
        path_row.addWidget(browse)
        system_form.addRow("桌面路径", path_row)
        screen_row = QHBoxLayout()
        self._screen_hint_label = QLabel(
            f"显示器：{self._screen_label(self.selected_screen_id())}",
            system_group,
        )
        identify = QPushButton("识别", system_group)
        identify.clicked.connect(self.identify_screens_requested.emit)
        screen_row.addWidget(self._screen_hint_label)
        screen_row.addStretch(1)
        screen_row.addWidget(identify)
        system_form.addRow("显示器", screen_row)
        layout.addWidget(system_group)

        takeover_group = QGroupBox("启动与接管", page)
        takeover_layout = QVBoxLayout(takeover_group)
        self._takeover_checkbox = QCheckBox("启用桌面接管", takeover_group)
        self._takeover_checkbox.setChecked(self._config.desktop.takeover_enabled)
        self._takeover_checkbox.toggled.connect(self._on_takeover_toggled)
        self._startup_checkbox = QCheckBox("开机启动", takeover_group)
        self._startup_checkbox.setChecked(self._config.desktop.startup_enabled)
        self._takeover_status_label = QLabel("", takeover_group)
        takeover_layout.addWidget(self._takeover_checkbox)
        takeover_layout.addWidget(self._startup_checkbox)
        takeover_layout.addWidget(self._takeover_status_label)
        layout.addWidget(takeover_group)

        group_appearance = QGroupBox("分组外观", page)
        group_form = QFormLayout(group_appearance)
        accent_row = QHBoxLayout()
        for color in _GROUP_ACCENT_SWATCHES:
            button = QPushButton("", group_appearance)
            button.setCheckable(True)
            button.setFixedSize(28, 28)
            button.setToolTip(color)
            button.clicked.connect(
                lambda _checked=False, value=color: self._select_group_accent_color(value)
            )
            accent_row.addWidget(button)
            self._group_accent_swatch_buttons[color] = button
        self._group_accent_more_button = QPushButton("更多颜色", group_appearance)
        self._group_accent_more_button.clicked.connect(self._choose_group_accent_color)
        accent_row.addWidget(self._group_accent_more_button)
        accent_row.addStretch(1)
        group_form.addRow("分组主色调", accent_row)
        layout.addWidget(group_appearance)
        self._sync_group_accent_swatch_states()

        update_group = QGroupBox("软件更新", page)
        self._update_group = update_group
        update_layout = QVBoxLayout(update_group)
        self._update_current_version_label = QLabel(
            f"当前版本：{APP_VERSION}",
            update_group,
        )
        self._update_latest_version_label = QLabel("最新版本：未检查", update_group)
        self._update_status_label = QLabel("点击检查更新。", update_group)
        self._update_check_button = QPushButton("检查更新", update_group)
        self._update_download_button = QPushButton("下载更新", update_group)
        self._update_open_folder_button = QPushButton("打开更新文件夹", update_group)
        self._update_replace_button = QPushButton("替换并重启", update_group)
        self._update_download_button.setEnabled(False)
        self._update_replace_button.setEnabled(False)
        self._update_check_button.clicked.connect(self.update_check_requested.emit)
        self._update_download_button.clicked.connect(self.update_download_requested.emit)
        self._update_open_folder_button.clicked.connect(
            self.update_open_folder_requested.emit
        )
        self._update_replace_button.clicked.connect(self.update_replace_requested.emit)
        update_button_row = QHBoxLayout()
        update_button_row.addWidget(self._update_check_button)
        update_button_row.addWidget(self._update_download_button)
        update_button_row.addWidget(self._update_open_folder_button)
        update_button_row.addWidget(self._update_replace_button)
        update_button_row.addStretch(1)
        update_layout.addWidget(self._update_current_version_label)
        update_layout.addWidget(self._update_latest_version_label)
        update_layout.addWidget(self._update_status_label)
        update_layout.addLayout(update_button_row)
        layout.addWidget(update_group)

        recovery_group = QGroupBox("恢复工具", page)
        recovery_layout = QHBoxLayout(recovery_group)
        recovery_layout.addStretch(1)
        self._reset_delete_confirmations_button = QPushButton(
            "恢复确认提示",
            recovery_group,
        )
        self._reset_delete_confirmations_button.clicked.connect(
            self._reset_delete_confirmations
        )
        self._other_restore_desktop_button = QPushButton("恢复桌面图标", recovery_group)
        self._other_restore_desktop_button.clicked.connect(
            self.restore_desktop_requested.emit
        )
        recovery_layout.addWidget(self._other_restore_desktop_button)
        recovery_layout.addWidget(self._reset_delete_confirmations_button)
        layout.addWidget(recovery_group)
        layout.addStretch(1)
        self._update_takeover_status_label()
        return self._scrollable_settings_page(
            page,
            object_name="OtherSettingsPageScroll",
        )

    def set_update_state(
        self,
        *,
        current_version: str = APP_VERSION,
        latest_version: str = "",
        message: str = "",
        update_available: bool = False,
        download_ready: bool = False,
        can_replace: bool = False,
        checking: bool = False,
        downloading: bool = False,
    ) -> None:
        if not hasattr(self, "_update_current_version_label"):
            return
        busy = checking or downloading
        self._update_current_version_label.setText(f"当前版本：{current_version}")
        self._update_latest_version_label.setText(
            f"最新版本：{latest_version or '未检查'}"
        )
        self._update_status_label.setText(message or "点击检查更新。")
        self._update_check_button.setEnabled(not busy)
        self._update_download_button.setEnabled(update_available and not busy)
        self._update_open_folder_button.setEnabled(not busy)
        self._update_replace_button.setEnabled(download_ready and can_replace and not busy)

    def set_history_snapshots(self, snapshots: list[object]) -> None:
        self._history_snapshots = list(snapshots)
        self._rebuild_history_list(self._history_snapshots)
        self._history_scroll.verticalScrollBar().setValue(0)
        self._reflow_history_grid_if_needed()

    def _rebuild_history_list(self, snapshots: list[object]) -> None:
        while self._history_list_layout.count() > 1:
            item = self._history_list_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.setParent(None)
                widget.deleteLater()
        self._history_cards = []
        if not snapshots:
            empty_label = QLabel(
                "暂无布局历史\n调整面板后保存，历史记录会显示在这里。",
                self._history_list_host,
            )
            empty_label.setObjectName("HistoryEmptyState")
            empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_label.setWordWrap(True)
            self._history_list_layout.insertWidget(0, empty_label, stretch=1)
            self._history_detail.clear_snapshot()
        for snapshot in snapshots:
            config = getattr(snapshot, "configuration", None)
            preview_tab_names = (
                shared_layout_preview_tab_names(config)
                if isinstance(config, Configuration)
                else []
            )
            card = HistoryListRow(
                snapshot,
                self._layout_preview_icon(snapshot, self._history_card_preview_size),
                self._history_card_preview_size,
                preview_tab_names,
                _history_reason_label(str(getattr(snapshot, "reason", ""))),
                self._history_list_host,
            )
            card.selected.connect(self._select_history_snapshot)
            card.restore_requested.connect(self._request_history_restore)
            self._history_list_layout.insertWidget(
                self._history_list_layout.count() - 1,
                card,
            )
            self._history_cards.append(card)
        if snapshots:
            self._select_history_snapshot(snapshots[0])

    def _reflow_history_grid_if_needed(self) -> None:
        if not hasattr(self, "_history_content_layout"):
            return
        available = min(SETTINGS_CONTENT_MAX_WIDTH, max(0, self.width() - 260))
        direction = (
            QBoxLayout.Direction.LeftToRight
            if available >= SETTINGS_COMPACT_BREAKPOINT
            else QBoxLayout.Direction.TopToBottom
        )
        self._history_content_layout.setDirection(direction)
        if direction == QBoxLayout.Direction.LeftToRight:
            self._history_scroll.setMinimumWidth(500)
            self._history_detail.setMinimumWidth(360)
            self._history_detail.setMaximumHeight(16777215)
            self._history_detail.setSizePolicy(
                QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed
            )
            self._history_content_layout.setAlignment(
                self._history_detail, Qt.AlignmentFlag.AlignTop
            )
        else:
            self._history_scroll.setMinimumWidth(0)
            self._history_detail.setMinimumWidth(0)
            self._history_detail.setMaximumHeight(360)
            self._history_detail.setSizePolicy(
                QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
            )
            self._history_content_layout.setAlignment(
                self._history_detail, Qt.AlignmentFlag.AlignTop
            )

    def history_layout_direction(self) -> str:
        if not hasattr(self, "_history_content_layout"):
            return "vertical"
        return (
            "horizontal"
            if self._history_content_layout.direction() == QBoxLayout.Direction.LeftToRight
            else "vertical"
        )

    def _select_history_snapshot(self, snapshot: object) -> None:
        snapshot_id = str(getattr(snapshot, "id", ""))
        for card in self._history_cards:
            card.set_selected(card.snapshot_id == snapshot_id)
        config = getattr(snapshot, "configuration", None)
        preview_tab_names = (
            shared_layout_preview_tab_names(config)
            if isinstance(config, Configuration)
            else []
        )
        self._history_detail.set_snapshot(
            snapshot,
            self._layout_preview_icon(snapshot, self._history_detail_preview_size),
            self._history_detail_preview_size,
            _history_reason_label(str(getattr(snapshot, "reason", ""))),
            preview_tab_names,
        )

    def _request_history_restore(self, snapshot_id: str) -> None:
        snapshot = next(
            (
                item
                for item in self._history_snapshots
                if str(getattr(item, "id", "")) == snapshot_id
            ),
            None,
        )
        if snapshot is None:
            return
        if self._history_restore_confirmation is not None:
            confirmed = bool(self._history_restore_confirmation(snapshot))
        elif self.isVisible():
            confirmed = (
                QMessageBox.question(
                    self,
                    "恢复面板布局",
                    "恢复后将覆盖当前面板与标签布局，桌面文件不会被修改。是否继续？",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                == QMessageBox.StandardButton.Yes
            )
        else:
            confirmed = True
        if confirmed:
            self.history_restore_requested.emit(snapshot_id)

    def _layout_preview_icon(self, snapshot: object, size: QSize | None = None) -> QIcon:
        size = size or getattr(self, "_history_card_preview_size", QSize(160, 90))
        pixmap = QPixmap(size)
        pixmap.fill(QColor("#13202c"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        config = getattr(snapshot, "configuration", None)
        groups = list(getattr(config, "panel_groups", []) or [])
        if not groups:
            painter.setPen(QColor("#777777"))
            painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "无布局")
            painter.end()
            return QIcon(pixmap)
        painter.end()
        screens = self._screen_infos or [ScreenInfo("primary", "主屏", QRect(0, 0, 1920, 1080))]
        return QIcon(shared_render_layout_preview_pixmap(config, screens, size))

    def set_diagnostics(self, snapshot: object, recent_logs: list[str]) -> None:
        self._diagnostics_summary.setPlainText(self._format_diagnostics(snapshot))
        self._diagnostics_details.setPlainText(self._format_diagnostics_details(snapshot))
        self._diagnostics_log_view.setPlainText("\n".join(recent_logs))

    def show_diagnostics_message(self, message: str) -> None:
        current = self._diagnostics_summary.toPlainText().strip()
        separator = "\n\n" if current else ""
        self._diagnostics_summary.setPlainText(f"{current}{separator}{message}")

    def _format_diagnostics(self, snapshot: object) -> str:
        visible = getattr(snapshot, "explorer_icons_visible", None)
        if visible is True:
            visible_text = "是"
        elif visible is False:
            visible_text = "否"
        else:
            visible_text = "未知"
        enabled = "是" if getattr(snapshot, "takeover_enabled", False) else "否"
        restore_required = "是" if getattr(snapshot, "restore_required", False) else "否"
        icons_hidden = "是" if getattr(snapshot, "explorer_icons_hidden", False) else "否"
        recent_errors = list(getattr(snapshot, "recent_errors", []) or [])
        error_text = "\n".join(f"- {entry}" for entry in recent_errors) or "无"
        if getattr(snapshot, "restore_required", False) or getattr(
            snapshot, "explorer_icons_hidden", False
        ):
            status = "桌面接管需要恢复"
        elif recent_errors:
            status = "发现最近错误"
        else:
            status = "运行状态正常"
        return "\n".join(
            [
                f"状态：{status}",
                f"接管启用：{enabled}",
                f"恢复标记：{restore_required}",
                f"Explorer 图标隐藏标记：{icons_hidden}",
                f"Explorer 图标可见：{visible_text}",
                f"面板组/标签：{getattr(snapshot, 'group_count', 0)}组 / {getattr(snapshot, 'tab_count', 0)}标签",
                "最近错误：",
                error_text,
            ]
        )

    def _format_diagnostics_details(self, snapshot: object) -> str:
        display_lines = []
        for entry in list(getattr(snapshot, "display_topology", []) or []):
            if not isinstance(entry, dict):
                continue
            geometry = entry.get("geometry", [])
            geometry_text = ",".join(str(value) for value in geometry)
            display_lines.append(
                f"显示器 {entry.get('screen_id', '')}：{geometry_text} @ "
                f"{entry.get('logical_dpi', '')} DPI"
            )
        return "\n".join(
            [
                f"桌面路径：{getattr(snapshot, 'desktop_path', '')}",
                f"配置路径：{getattr(snapshot, 'config_path', '')}",
                f"日志路径：{getattr(snapshot, 'log_path', '')}",
                f"程序路径：{getattr(snapshot, 'executable_path', '')}",
                f"面板窗口数：{getattr(snapshot, 'panel_window_count', 0)}",
                f"当前屏幕：{getattr(snapshot, 'primary_screen_id', '')}",
                f"屏幕拓扑版本：{getattr(snapshot, 'topology_revision', 0)}",
                *display_lines,
                f"进程 ID：{getattr(snapshot, 'process_id', '')}",
            ]
        )

    def _update_takeover_status_label(self) -> None:
        if not hasattr(self, "_takeover_status_label"):
            return
        requested = (
            self._takeover_checkbox.isChecked()
            if hasattr(self, "_takeover_checkbox")
            else self._config.desktop.takeover_enabled
        )
        if requested != self._config.desktop.takeover_enabled:
            text = "应用后启用桌面接管" if requested else "应用后关闭桌面接管"
        elif self._config.desktop.explorer_icons_hidden:
            text = "Explorer 图标已隐藏"
        elif self._config.desktop.takeover_enabled:
            text = "桌面接管已启用"
        else:
            text = "桌面接管未启用"
        self._takeover_status_label.setText(text)

    def _reload_rules_editor(self) -> None:
        if not hasattr(self, "_rule_list"):
            return
        rules = sorted(self._config.rules, key=lambda entry: entry.order)
        current_id = self._current_rule_id()
        self._rule_list.blockSignals(True)
        self._rule_list.clear()
        selected_row = 0
        for row, rule in enumerate(rules):
            item = QListWidgetItem(rule.name)
            item.setData(Qt.ItemDataRole.UserRole, rule.id)
            self._rule_list.addItem(item)
            if rule.id == current_id:
                selected_row = row
        self._rule_list.setCurrentRow(selected_row if rules else -1)
        self._rule_list.blockSignals(False)
        self._load_rule_detail(self._current_rule_id())

    def _select_rule_row(self, _row: int) -> None:
        new_rule_id = self._current_rule_id()
        # 切到新规则前,先把当前规则编辑器里的改动写回内存配置,
        # 否则用户编辑一条规则后切走再保存,改动会静默丢失。
        if self._active_rule_id and self._active_rule_id != new_rule_id:
            self._write_back_rule_editor(self._config, self._active_rule_id)
        self._load_rule_detail(new_rule_id)

    def _write_back_rule_editor(self, config: Configuration, rule_id: str) -> None:
        if not rule_id or not hasattr(self, "_rule_enabled_checkbox"):
            return
        target = next((entry for entry in config.rules if entry.id == rule_id), None)
        if target is None:
            return
        enabled = self._rule_enabled_checkbox.isChecked()
        extensions = self._rule_extension_editor.extensions()
        target_tab_id = str(self._rule_target_combo.currentData() or "")
        if enabled:
            tab_ids = {
                tab.id for tab in config.panel_tabs if tab.content_kind == "items"
            }
            if target_tab_id not in tab_ids:
                target_tab_id = self._suggested_target_for_rule(target, config)
        target.enabled = enabled
        target.extensions = extensions
        target.target_tab_id = target_tab_id

    def _current_rule_id(self) -> str:
        if not hasattr(self, "_rule_list"):
            return self._config.rules[0].id if self._config.rules else ""
        item = self._rule_list.currentItem()
        if item is None:
            return self._config.rules[0].id if self._config.rules else ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    def _load_rule_detail(self, rule_id: str) -> None:
        if not rule_id or not hasattr(self, "_rule_enabled_checkbox"):
            return
        rule = next((entry for entry in self._config.rules if entry.id == rule_id), None)
        if rule is None:
            return
        if hasattr(self, "_delete_custom_rule_button"):
            self._delete_custom_rule_button.setEnabled(self._is_custom_rule(rule))
        self._rule_enabled_checkbox.blockSignals(True)
        self._rule_enabled_checkbox.setChecked(rule.enabled)
        self._rule_enabled_checkbox.blockSignals(False)
        self._rule_name_label.setText(rule.name)
        self._rule_type_label.setText("文件夹" if rule.matcher_kind == "folder" else "后缀匹配" if rule.matcher_kind == "extension" else "其它")
        self._rule_extension_editor.set_extensions(list(rule.extensions))
        preset_name = self._preset_name_for_extensions(rule.extensions)
        self._rule_current_preset_label.setText(f"当前预设：{preset_name or '自定义'}")
        self._sync_rule_preset_buttons(preset_name)
        is_folder_rule = rule.matcher_kind == "folder"
        self._rule_folder_note.setVisible(is_folder_rule)
        self._rule_extension_panel.setVisible(not is_folder_rule)
        self._rule_target_combo.clear()
        self._rule_target_combo.addItem("（无）", "")
        tab_names = self._classification_target_tabs()
        for tab_id, name in sorted(tab_names.items(), key=lambda item: item[1]):
            self._rule_target_combo.addItem(name, tab_id)
        index = self._rule_target_combo.findData(
            self._suggested_target_for_rule(rule, self._config)
        )
        if index >= 0:
            self._rule_target_combo.setCurrentIndex(index)
        self._active_rule_id = rule_id

    def _is_custom_rule(self, rule) -> bool:  # type: ignore[no-untyped-def]
        return rule.id not in _DEFAULT_RULE_ROLES and rule.matcher_kind == "extension"

    def _classification_target_tabs(self) -> dict[str, str]:
        referenced_tab_ids = {
            rule.target_tab_id
            for rule in self._config.rules
            if rule.target_tab_id
        }
        return {
            tab.id: tab.name
            for tab in self._config.panel_tabs
            if tab.content_kind == "items"
            and (tab.category_role != "custom" or tab.id in referenced_tab_ids)
        }

    def _create_custom_classification_type(self) -> None:
        name = self._custom_type_name_edit.text().strip()
        if not name:
            return
        model = WorkspaceModel(self._config)
        _tab, rule = model.create_custom_classification_type(self._group_id, name)
        self._custom_type_name_edit.clear()
        self._reload_panel_management(self._config)
        self._reload_rules_editor()
        self._select_rule_by_id(rule.id)
        self.management_metadata_changed.emit()

    def _delete_current_custom_rule(self) -> None:
        rule_id = self._current_rule_id()
        rule = next((entry for entry in self._config.rules if entry.id == rule_id), None)
        if rule is None or not self._is_custom_rule(rule):
            return
        model = WorkspaceModel(self._config)
        model.delete_classification_rule(rule_id)
        self._reload_rules_editor()
        self.management_metadata_changed.emit()

    def _select_rule_by_id(self, rule_id: str) -> None:
        for row in range(self._rule_list.count()):
            item = self._rule_list.item(row)
            if str(item.data(Qt.ItemDataRole.UserRole) or "") == rule_id:
                self._rule_list.setCurrentRow(row)
                return

    def _preset_name_for_extensions(self, extensions: list[str]) -> str:
        normalized = {extension.lower() for extension in extensions}
        for name, preset_extensions in _EXTENSION_PRESETS.items():
            if normalized == {extension.lower() for extension in preset_extensions}:
                return name
        return ""

    def _apply_rule_preset(self, name: str) -> None:
        if not hasattr(self, "_rule_extension_editor"):
            return
        self._rule_extension_editor.set_extensions([])
        self._rule_extension_editor.apply_preset(name)
        self._rule_current_preset_label.setText(f"当前预设：{name}")
        self._sync_rule_preset_buttons(name)

    def _sync_rule_preset_buttons(self, selected_name: str) -> None:
        for name, button in self._rule_preset_buttons.items():
            checked = name == selected_name
            button.setChecked(checked)
            button.setStyleSheet(
                "QPushButton { padding: 4px 18px; }"
                + (
                    f"QPushButton {{ background: {S7_ACCENT}; color: #ffffff; border: 1px solid {S7_ACCENT_HOVER}; }}"
                    if checked
                    else ""
                )
            )

    def _suggested_target_for_rule(self, rule, config: Configuration) -> str:  # type: ignore[no-untyped-def]
        tab_ids = {tab.id for tab in config.panel_tabs if tab.content_kind == "items"}
        if rule.target_tab_id in tab_ids:
            return rule.target_tab_id
        role = _DEFAULT_RULE_ROLES.get(rule.id)
        if role is None and rule.matcher_kind == "folder":
            role = "folders"
        elif role is None and rule.matcher_kind == "fallback":
            role = "other"
        if role is None:
            return ""
        for tab in config.panel_tabs:
            if tab.content_kind == "items" and tab.category_role == role:
                return tab.id
        return ""

    def _browse_desktop_path(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "选择桌面文件夹",
            self._desktop_path_edit.text(),
        )
        if selected:
            self._desktop_path_edit.setText(selected)

    def _save(self) -> bool:
        try:
            self._home_schedule_editor.entries()
        except ValueError as exc:
            message = str(exc)
            self._set_error_state(message)
            self.validation_failed.emit(message)
            return False
        if not self._home_weather_selection_is_valid():
            message = "\u8bf7\u5148\u641c\u7d22\u5e76\u9009\u62e9\u51c6\u786e\u7684\u57ce\u5e02\u3002"
            self._home_weather_search_status.setText(message)
            self._set_error_state(message)
            self.validation_failed.emit(message)
            return False
        candidate = Configuration.from_dict(self._config.to_dict())
        self._apply_editor_values_to_configuration(candidate)
        try:
            validate_configuration(candidate)
        except InvalidConfiguration as exc:
            message = str(exc)
            self._set_error_state(message)
            self.validation_failed.emit(message)
            return False
        if self._requires_takeover_confirmation(candidate) and not self._confirm_takeover_enable():
            candidate.desktop.takeover_enabled = False
            self._set_takeover_checkbox_silently(False)
        self._copy_configuration_state(candidate, self._config)
        if self._ui_preferences.group_accent_color != self._pending_group_accent_color:
            self._ui_preferences.group_accent_color = self._pending_group_accent_color
            self.ui_preferences_changed.emit()
        self.config_saved.emit()
        self._capture_settings_baseline()
        self._set_clean_state("已应用")
        self._update_takeover_status_label()
        return True

    def _set_takeover_checkbox_silently(self, checked: bool) -> None:
        previous = self._suppress_takeover_signal
        self._suppress_takeover_signal = True
        blocked = self._takeover_checkbox.blockSignals(True)
        self._takeover_checkbox.setChecked(checked)
        self._takeover_checkbox.blockSignals(blocked)
        self._suppress_takeover_signal = previous

    def _on_takeover_toggled(self, checked: bool) -> None:
        if self._suppress_takeover_signal:
            return
        self._update_takeover_status_label()

    def _requires_takeover_confirmation(self, candidate: Configuration) -> bool:
        return (
            not self._config.desktop.takeover_enabled
            and candidate.desktop.takeover_enabled
        )

    def _confirm_takeover_enable(self) -> bool:
        if not self._ui_preferences.confirm_takeover:
            return True
        if self._takeover_confirmation is not None:
            return self._takeover_confirmation()
        box = QMessageBox(self)
        box.setWindowTitle("启用桌面接管")
        box.setText("启用后会隐藏 Explorer 原生桌面图标，并由 Desktop Cleaner 面板显示桌面入口。")
        box.setInformativeText("退出程序、关闭接管或异常恢复时会尝试恢复原桌面图标。")
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        box.setDefaultButton(QMessageBox.StandardButton.No)
        dont_ask = QCheckBox("以后不再提醒", box)
        box.setCheckBox(dont_ask)
        confirmed = box.exec() == QMessageBox.StandardButton.Yes
        if confirmed and dont_ask.isChecked():
            self._ui_preferences.confirm_takeover = False
            self.ui_preferences_changed.emit()
        return confirmed

    def _write_home_settings_to_configuration(self, config: Configuration) -> None:
        if not hasattr(self, "_home_module_controls"):
            return
        tab = self._home_tab_for_config(config)
        if tab is None:
            tab = WorkspaceModel(config).ensure_home_tab()
        current = self._home_settings_from_config(config)
        settings = dict(current)
        visible_modules: list[str] = []
        specs = self._home_layout_specs()
        existing_layout = normalize_home_module_layout(
            list(self._home_module_order),
            specs,
            settings,
        )
        if self._home_layout_reset_requested:
            module_layout = build_recommended_home_layout(
                list(self._home_module_order),
                specs,
            )
        else:
            module_layout = {
                module_id: dict(existing_layout.get(module_id, {"x": 0, "y": 0, "w": 2, "h": 1}))
                for module_id in self._home_module_order
            }
        for module_id in self._home_module_order:
            controls = self._home_module_controls.get(module_id)
            if controls is None:
                continue
            toggle, width_spin, height_spin, _up_button, _down_button = controls
            if toggle.isChecked():
                visible_modules.append(module_id)
            module_layout.setdefault(module_id, {"x": 0, "y": 0, "w": 2, "h": 1})
            module_layout[module_id]["w"] = width_spin.value()
            module_layout[module_id]["h"] = height_spin.value()
        settings["modules"] = visible_modules
        settings["module_layout"] = normalize_home_module_layout(
            list(self._home_module_order),
            specs,
            {"module_layout": module_layout},
        )
        settings.pop("module_spans", None)
        settings.pop("module_positions", None)
        if self._home_layout_reset_requested:
            settings["layout_locked"] = True
            settings["layout_preset_version"] = HOME_LAYOUT_PRESET_VERSION
            self._home_layout_reset_requested = False
        settings.setdefault("layout_locked", True)
        settings["reduced_motion"] = self._home_reduced_motion.isChecked()
        selected_usage_days = self._home_program_usage_window_combo.currentData()
        normalize_home_settings(settings)
        set_module_setting(
            settings,
            "recent",
            "program_usage_window_days",
            30 if selected_usage_days == 30 else 7,
        )

        module_settings = settings.get("module_settings")
        modules = dict(module_settings) if isinstance(module_settings, dict) else {}

        reminders = self._home_schedule_editor.entries()[:20]
        schedule_settings = dict(modules.get("schedule")) if isinstance(modules.get("schedule"), dict) else {}
        schedule_settings["reminders"] = reminders
        modules["schedule"] = schedule_settings
        bookmarks = self._home_bookmarks_editor.bookmarks()
        bookmarks_settings = (
            dict(modules.get("bookmarks")) if isinstance(modules.get("bookmarks"), dict) else {}
        )
        bookmarks_settings["bookmarks"] = bookmarks[:50]
        modules["bookmarks"] = bookmarks_settings

        city = " ".join(self._home_weather_city_input.text().split())
        selected_location = self._home_weather_selected_location
        saved_weather = dict(self._home_weather_saved_payload)
        if not city:
            weather_payload: dict[str, object] = {}
        elif isinstance(selected_location, dict):
            same_location = (
                str(saved_weather.get("city") or "").casefold() == city.casefold()
                and saved_weather.get("latitude") == selected_location.get("latitude")
                and saved_weather.get("longitude") == selected_location.get("longitude")
            )
            weather_payload = dict(saved_weather) if same_location else {}
            weather_payload.update(selected_location)
            weather_payload["city"] = city
            weather_payload.pop("error", None)
            if not same_location:
                for stale_key in (
                    "summary",
                    "provider",
                    "fetched_at",
                    "temperature_c",
                    "condition",
                ):
                    weather_payload.pop(stale_key, None)
        else:
            weather_payload = (
                dict(saved_weather)
                if str(saved_weather.get("city") or "").casefold() == city.casefold()
                else {"city": city}
            )
        weather_settings = dict(modules.get("weather")) if isinstance(modules.get("weather"), dict) else {}
        weather_settings["weather"] = weather_payload
        modules["weather"] = weather_settings

        settings["module_settings"] = modules
        normalize_home_settings(settings)
        self._write_home_schema_fields(settings)
        self._write_home_appearance_controls(settings)
        tab.widget_settings = settings

    def _apply_editor_values_to_configuration(self, config: Configuration) -> None:
        config.desktop.path = self._desktop_path_edit.text().strip()
        config.desktop.takeover_enabled = self._takeover_checkbox.isChecked()
        config.desktop.startup_enabled = self._startup_checkbox.isChecked()
        config.desktop.primary_screen_id = self.selected_screen_id()
        valid_item_tab_ids = {tab.id for tab in config.panel_tabs if tab.content_kind == "items"}
        for rule in config.rules:
            if rule.enabled and rule.target_tab_id not in valid_item_tab_ids:
                rule.target_tab_id = self._suggested_target_for_rule(rule, config)
        self._write_back_rule_editor(config, self._current_rule_id())
        self._write_home_settings_to_configuration(config)
        group = self._target_group(config)
        group.screen_id = self.selected_screen_id()
        # 颜色/透明度是全局外观,统一写入默认值和所有面板组。
        color = self.panel_background_color()
        opacity = self.panel_background_opacity()
        config.appearance_defaults.background_color = color
        config.appearance_defaults.background_opacity = opacity
        for entry in config.panel_groups:
            entry.appearance.background_color = color
            entry.appearance.background_opacity = opacity
        config.new_item_placement = self.new_item_placement_value()

    def _copy_configuration_state(
        self, source: Configuration, target: Configuration
    ) -> None:
        target.desktop.path = source.desktop.path
        target.desktop.takeover_enabled = source.desktop.takeover_enabled
        target.desktop.startup_enabled = source.desktop.startup_enabled
        target.desktop.primary_screen_id = source.desktop.primary_screen_id
        target.new_item_placement = source.new_item_placement
        source_rules = {rule.id: rule for rule in source.rules}
        for rule in target.rules:
            updated = source_rules[rule.id]
            rule.enabled = updated.enabled
            rule.extensions = list(updated.extensions)
            rule.target_tab_id = updated.target_tab_id
        target_group = self._target_group(target)
        source_group = self._target_group(source)
        target_group.screen_id = source_group.screen_id
        # 颜色/透明度是全局外观:从 source 默认值统一同步到 target 所有面板组,
        # 而 item_icon_size 仍然按面板组独立保留。
        global_color = source.appearance_defaults.background_color
        global_opacity = source.appearance_defaults.background_opacity
        target.appearance_defaults.background_color = global_color
        target.appearance_defaults.background_opacity = global_opacity
        for entry in target.panel_groups:
            entry.appearance.background_color = global_color
            entry.appearance.background_opacity = global_opacity
        for source_panel_group in source.panel_groups:
            matching = next(
                (entry for entry in target.panel_groups if entry.id == source_panel_group.id),
                None,
            )
            if matching is None:
                continue
            matching.appearance.item_icon_size = source_panel_group.appearance.item_icon_size
        source_tabs = {tab.id: tab for tab in source.panel_tabs}
        for target_tab in target.panel_tabs:
            source_tab = source_tabs.get(target_tab.id)
            if source_tab is None:
                continue
            target_tab.widget_settings = dict(source_tab.widget_settings)
            target_tab.widget_type = source_tab.widget_type
            target_tab.content_kind = source_tab.content_kind

    def _select_color(self, color: str) -> None:
        self._selected_color = color
        self._sync_color_swatch_states()
        self._emit_appearance_live_changed()

    def _sync_color_swatch_states(self) -> None:
        for color, button in self._color_swatch_buttons.items():
            checked = color.lower() == self._selected_color.lower()
            button.setChecked(checked)
            border = S7_ACCENT if checked else "#3b4e64"
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 2px solid {border}; "
                "border-radius: 6px; }"
            )

    def _choose_custom_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._selected_color), self, "选择背景颜色")
        if color.isValid():
            self._select_color(color.name().upper())

    def _select_group_accent_color(self, color: str) -> None:
        self._pending_group_accent_color = color.upper()
        self._sync_group_accent_swatch_states()
        self._mark_dirty()

    def _sync_group_accent_swatch_states(self) -> None:
        if not hasattr(self, "_group_accent_swatch_buttons"):
            return
        selected = self._pending_group_accent_color.upper()
        for color, button in self._group_accent_swatch_buttons.items():
            checked = color.upper() == selected
            button.setChecked(checked)
            border = S7_ACCENT if checked else "#3b4e64"
            button.setStyleSheet(
                f"QPushButton {{ background: {color}; border: 2px solid {border}; "
                "border-radius: 6px; }"
            )

    def _choose_group_accent_color(self) -> None:
        current = self._pending_group_accent_color
        color = QColorDialog.getColor(QColor(current), self, "选择分组主色调")
        if color.isValid():
            self._select_group_accent_color(color.name().upper())

    def _opacity_to_slider(self, opacity: float) -> int:
        return int(round(max(0.0, min(1.0, opacity)) * 100))

    def _slider_to_opacity(self, value: int) -> float:
        return round(value / 100.0, 2)

    def _sync_opacity_from_slider(self, value: int) -> None:
        if not hasattr(self, "_opacity_spinbox"):
            return
        if self._opacity_spinbox.value() != value:
            self._opacity_spinbox.blockSignals(True)
            self._opacity_spinbox.setValue(value)
            self._opacity_spinbox.blockSignals(False)
        self._emit_appearance_live_changed()

    def _sync_opacity_from_spinbox(self, value: int) -> None:
        if self._opacity_slider.value() != value:
            self._opacity_slider.blockSignals(True)
            self._opacity_slider.setValue(value)
            self._opacity_slider.blockSignals(False)
        self._emit_appearance_live_changed()

    def _emit_appearance_live_changed(self) -> None:
        if not hasattr(self, "_opacity_slider"):
            return
        group = self._target_group()
        group.appearance.background_color = self.panel_background_color()
        group.appearance.background_opacity = self.panel_background_opacity()
        self.appearance_live_changed.emit(
            self._group_id,
            self.panel_background_color(),
            self.panel_background_opacity(),
        )
        self._mark_dirty()

    def _emit_appearance_save_requested(self) -> None:
        self.appearance_live_save_requested.emit(self._group_id)

    def _request_management_add(self) -> None:
        if self._management_selection_kind == "tab":
            self.add_item_tab_requested.emit()
        else:
            self.add_item_panel_requested.emit()

    def _request_management_delete(self) -> None:
        if self._management_selection_kind == "tab":
            self._request_delete_selected_tab()
        else:
            self._request_delete_selected_panel()

    def _rename_panel_from_item(self, item: QListWidgetItem) -> None:
        group_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self._begin_panel_inline_rename_by_id(group_id)

    def _rename_tab_from_item(self, item: QListWidgetItem) -> None:
        tab_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        self._begin_tab_inline_rename_by_id(tab_id)

    def _begin_panel_inline_rename_by_id(self, group_id: str) -> None:
        for row in range(self._panel_group_list.count()):
            item = self._panel_group_list.item(row)
            if str(item.data(Qt.ItemDataRole.UserRole) or "") == group_id:
                self._panel_group_list.setCurrentRow(row)
                self._begin_inline_edit("panel", group_id, self._panel_group_list, item)
                break

    def _begin_tab_inline_rename_by_id(self, tab_id: str) -> None:
        tab = next((entry for entry in self._config.panel_tabs if entry.id == tab_id), None)
        if tab is None:
            return
        self._select_panel_from_preview(tab.group_id)
        for row in range(self._panel_tab_list.count()):
            item = self._panel_tab_list.item(row)
            if str(item.data(Qt.ItemDataRole.UserRole) or "") == tab_id:
                self._panel_tab_list.setCurrentRow(row)
                self._begin_inline_edit("tab", tab_id, self._panel_tab_list, item)
                break

    def _begin_inline_edit(
        self,
        kind: str,
        target_id: str,
        list_widget: QListWidget,
        item: QListWidgetItem,
    ) -> None:
        self._inline_edit_kind = kind
        self._inline_edit_id = target_id
        editor = self._panel_inline_editor
        editor.setParent(list_widget.viewport())
        rect = list_widget.visualItemRect(item).adjusted(8, 4, -40, -4)
        editor.setGeometry(rect)
        label = item.text()
        if label.startswith("当前 · "):
            label = label.replace("当前 · ", "", 1)
        editor.setText(label)
        editor.show()
        editor.raise_()
        editor.setFocus(Qt.FocusReason.MouseFocusReason)
        editor.selectAll()

    def _finish_inline_edit(self) -> None:
        editor = self._panel_inline_editor
        if not editor.isVisible():
            return
        kind = self._inline_edit_kind
        target_id = self._inline_edit_id
        value = editor.text()
        editor.hide()
        self._inline_edit_kind = ""
        self._inline_edit_id = ""
        if kind == "panel":
            self._commit_panel_rename(target_id, value)
        elif kind == "tab":
            self._commit_tab_rename(target_id, value)

    def _commit_panel_rename(self, group_id: str, value: str) -> None:
        group = next((entry for entry in self._config.panel_groups if entry.id == group_id), None)
        if group is None:
            return
        group.name = value.strip() or "未命名面板"
        self._reload_panel_management(self._config)
        self.management_metadata_changed.emit()

    def _commit_tab_rename(self, tab_id: str, value: str) -> None:
        tab = next((entry for entry in self._config.panel_tabs if entry.id == tab_id), None)
        if tab is None:
            return
        tab.name = value.strip() or "未命名标签"
        self._reload_panel_management(self._config)
        self.management_metadata_changed.emit()

    def _request_delete_selected_panel(self) -> None:
        if len(self._config.panel_groups) <= 1:
            return
        group = self._target_group()
        label = self._panel_label(group.id)
        if self._confirm_delete("panel", label):
            self.delete_item_panel_requested.emit(group.id)

    def _request_delete_selected_tab(self) -> None:
        group = self._target_group()
        if len(self._config.panel_tabs) <= 1 or not group.tab_ids:
            return
        current = self._panel_tab_list.currentItem() if hasattr(self, "_panel_tab_list") else None
        tab_id = (
            self._selected_tab_id
            or (str(current.data(Qt.ItemDataRole.UserRole) or "") if current is not None else "")
            or group.active_tab_id
        )
        tab = next((entry for entry in self._config.panel_tabs if entry.id == tab_id), None)
        if tab is None:
            return
        if self._confirm_delete("tab", tab.name):
            self.delete_item_tab_requested.emit(tab.id)

    def _confirm_delete(self, kind: str, label: str) -> bool:
        if kind == "panel" and not self._ui_preferences.confirm_delete_panel:
            return True
        if kind == "tab" and not self._ui_preferences.confirm_delete_tab:
            return True
        if self._delete_confirmation is not None:
            confirmed, dont_ask_again = self._delete_confirmation(kind, label)
        else:
            box = QMessageBox(self)
            box.setWindowTitle("确认删除")
            box.setText(f"确定删除“{label}”吗？")
            box.setInformativeText("只删除应用里的面板/标签，不会删除任何真实文件。")
            box.setStandardButtons(
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            box.setDefaultButton(QMessageBox.StandardButton.No)
            dont_ask = QCheckBox("以后不再询问", box)
            box.setCheckBox(dont_ask)
            confirmed = box.exec() == QMessageBox.StandardButton.Yes
            dont_ask_again = dont_ask.isChecked()
        if confirmed and dont_ask_again:
            if kind == "panel":
                self._ui_preferences.confirm_delete_panel = False
            else:
                self._ui_preferences.confirm_delete_tab = False
            self.ui_preferences_changed.emit()
        return confirmed

    def _reset_delete_confirmations(self) -> None:
        self._ui_preferences.confirm_delete_panel = True
        self._ui_preferences.confirm_delete_tab = True
        self._ui_preferences.confirm_takeover = True
        self.ui_preferences_changed.emit()

    def _panel_label(self, group_id: str) -> str:
        for index, group in enumerate(self._config.panel_groups, start=1):
            if group.id == group_id:
                return f"面板 {index}"
        return "面板"

    def _widget_text(self, widget: QWidget) -> str:
        parts: list[str] = []
        for child in widget.findChildren(QWidget):
            if isinstance(child, QLineEdit):
                parts.append(child.text())
                parts.append(child.placeholderText())
            elif isinstance(child, (QLabel, QPushButton, QCheckBox)):
                parts.append(child.text())
            elif isinstance(child, QComboBox):
                parts.append(child.currentText())
            elif isinstance(child, QPlainTextEdit):
                parts.append(child.toPlainText())
            elif isinstance(child, QListWidget):
                for row in range(child.count()):
                    parts.append(child.item(row).text())
        return "\n".join(part for part in parts if part)

    def _basic_page_text(self) -> str:
        if not hasattr(self, "_basic_page"):
            return ""
        return self._widget_text(self._basic_page)

    def _panel_management_page_text(self) -> str:
        return self._widget_text(self._panel_management_page)

    def _rules_page_text(self) -> str:
        return self._widget_text(self._rules_page)

    def _other_page_text(self) -> str:
        return self._widget_text(self._other_page)
