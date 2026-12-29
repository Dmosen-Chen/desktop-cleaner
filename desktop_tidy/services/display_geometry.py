"""Debounced-friendly Qt display topology and DPI change notifications."""

from __future__ import annotations

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtGui import QScreen
from PySide6.QtWidgets import QApplication


class DisplayGeometryMonitor(QObject):
    """Collapse Qt's per-screen geometry signals into one application signal."""

    changed = Signal()

    def __init__(self, application: QApplication) -> None:
        super().__init__(application)
        self._revision = 0
        self._observed_screen_ids: set[int] = set()
        application.screenAdded.connect(self._on_screen_added)
        application.screenRemoved.connect(self._on_screen_removed)
        application.primaryScreenChanged.connect(self._on_primary_screen_changed)
        for screen in application.screens():
            self._observe_screen(screen)

    def _observe_screen(self, screen: QScreen) -> None:
        marker = id(screen)
        if marker in self._observed_screen_ids:
            return
        self._observed_screen_ids.add(marker)
        screen.geometryChanged.connect(self._emit_changed)
        screen.logicalDotsPerInchChanged.connect(self._emit_changed)
        screen.physicalDotsPerInchChanged.connect(self._emit_changed)
        screen.destroyed.connect(
            lambda _object=None, screen_id=marker: self._observed_screen_ids.discard(
                screen_id
            )
        )

    def _on_screen_added(self, screen: QScreen) -> None:
        self._observe_screen(screen)
        self._emit_changed()

    def _on_screen_removed(self, _screen: QScreen) -> None:
        self._emit_changed()

    def _on_primary_screen_changed(self, screen: QScreen | None) -> None:
        if screen is not None:
            self._observe_screen(screen)
        self._emit_changed()

    def _emit_changed(self, *_args: object) -> None:
        self._revision += 1
        self.changed.emit()

    @property
    def revision(self) -> int:
        return self._revision


def current_display_topology(
    application: QApplication | None = None,
) -> list[dict[str, object]]:
    """Return serializable display geometry and DPI without device-specific paths."""

    app = application or QApplication.instance()
    if app is None:
        return []
    primary = app.primaryScreen()
    topology: list[dict[str, object]] = []
    for index, screen in enumerate(app.screens()):
        geometry = QRect(screen.geometry())
        screen_id = "primary" if screen is primary else f"screen-{index}"
        topology.append(
            {
                "screen_id": screen_id,
                "geometry": list(geometry.getRect()),
                "logical_dpi": round(float(screen.logicalDotsPerInch()), 2),
            }
        )
    return topology
