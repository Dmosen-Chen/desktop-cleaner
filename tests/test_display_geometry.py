from __future__ import annotations

import unittest

from PySide6.QtCore import QObject, QRect, Signal
from PySide6.QtTest import QSignalSpy

from desktop_tidy.services.display_geometry import DisplayGeometryMonitor


class _FakeScreen(QObject):
    geometryChanged = Signal(QRect)
    availableGeometryChanged = Signal(QRect)
    logicalDotsPerInchChanged = Signal(float)
    physicalDotsPerInchChanged = Signal(float)


class _FakeApplication(QObject):
    screenAdded = Signal(object)
    screenRemoved = Signal(object)
    primaryScreenChanged = Signal(object)

    def __init__(self, screens: list[_FakeScreen]) -> None:
        super().__init__()
        self._screens = screens

    def screens(self) -> list[_FakeScreen]:
        return list(self._screens)


class DisplayGeometryMonitorTests(unittest.TestCase):
    def test_forwards_existing_screen_geometry_and_dpi_changes(self) -> None:
        screen = _FakeScreen()
        application = _FakeApplication([screen])
        monitor = DisplayGeometryMonitor(application)  # type: ignore[arg-type]
        changed = QSignalSpy(monitor.changed)

        screen.geometryChanged.emit(QRect(0, 0, 1280, 720))
        screen.logicalDotsPerInchChanged.emit(144.0)

        self.assertEqual(changed.count(), 2)
        self.assertEqual(monitor.revision, 2)

    def test_ignores_transient_available_work_area_changes(self) -> None:
        screen = _FakeScreen()
        application = _FakeApplication([screen])
        monitor = DisplayGeometryMonitor(application)  # type: ignore[arg-type]
        changed = QSignalSpy(monitor.changed)

        screen.availableGeometryChanged.emit(QRect(0, 0, 1280, 680))

        self.assertEqual(changed.count(), 0)

    def test_observes_new_screens_and_forwards_topology_changes(self) -> None:
        application = _FakeApplication([])
        monitor = DisplayGeometryMonitor(application)  # type: ignore[arg-type]
        changed = QSignalSpy(monitor.changed)
        screen = _FakeScreen()

        application.screenAdded.emit(screen)
        screen.geometryChanged.emit(QRect(-1080, 0, 1080, 1920))
        application.primaryScreenChanged.emit(screen)
        application.screenRemoved.emit(screen)

        self.assertEqual(changed.count(), 4)
        self.assertEqual(monitor.revision, 4)


if __name__ == "__main__":
    unittest.main()
