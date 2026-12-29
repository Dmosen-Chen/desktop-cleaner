from __future__ import annotations

import unittest
from pathlib import Path

from desktop_tidy.domain.defaults import build_default_configuration
from desktop_tidy.services.desktop_takeover import (
    DesktopRecoveryGuard,
    DesktopTakeoverService,
    TakeoverResult,
)


class FakeTakeover:
    def __init__(self, *, restore_result: bool = True) -> None:
        self.restore_result = restore_result
        self.calls: list[str] = []

    def restore_explorer_icons(self) -> bool:
        self.calls.append("restore")
        return self.restore_result

    def detach_panels(self) -> None:
        self.calls.append("detach")


class TakeoverSessionMarkerTests(unittest.TestCase):
    def test_marker_recovery_restores_and_clears(self) -> None:
        from tempfile import TemporaryDirectory

        from desktop_tidy.services.desktop_takeover import (
            TakeoverSessionMarker,
            recover_abandoned_takeover,
        )

        with TemporaryDirectory() as tmp:
            marker = TakeoverSessionMarker(Path(tmp) / "takeover-session.marker")
            marker.mark_active()
            service = FakeTakeover(restore_result=True)
            self.assertTrue(recover_abandoned_takeover(service, marker))
            self.assertEqual(service.calls, ["restore", "detach"])
            self.assertFalse(marker.is_active())


class DesktopRecoveryGuardTests(unittest.TestCase):
    def test_recover_if_needed_restores_icons_and_clears_persistent_flags(self) -> None:
        config = build_default_configuration(r"D:\Desktop")
        config.desktop.restore_required = True
        config.desktop.explorer_icons_hidden = True
        service = FakeTakeover(restore_result=True)

        changed = DesktopRecoveryGuard(service).recover_if_needed(config)

        self.assertTrue(changed)
        self.assertEqual(service.calls, ["restore", "detach"])
        self.assertFalse(config.desktop.restore_required)
        self.assertFalse(config.desktop.explorer_icons_hidden)

    def test_failed_recovery_keeps_restore_required_for_next_startup(self) -> None:
        config = build_default_configuration(r"D:\Desktop")
        config.desktop.restore_required = True
        config.desktop.explorer_icons_hidden = True
        service = FakeTakeover(restore_result=False)

        changed = DesktopRecoveryGuard(service).recover_if_needed(config)

        self.assertTrue(changed)
        self.assertEqual(service.calls, ["restore", "detach"])
        self.assertTrue(config.desktop.restore_required)
        self.assertTrue(config.desktop.explorer_icons_hidden)

    def test_no_leftover_state_does_not_call_restore(self) -> None:
        config = build_default_configuration(r"D:\Desktop")
        service = FakeTakeover()

        changed = DesktopRecoveryGuard(service).recover_if_needed(config)

        self.assertFalse(changed)
        self.assertEqual(service.calls, [])


class DesktopTakeoverServiceTests(unittest.TestCase):
    def test_non_windows_service_degrades_without_side_effects(self) -> None:
        service = DesktopTakeoverService(platform_name="linux")

        result = service.attach_panels([123])

        self.assertEqual(result, TakeoverResult(False, "unsupported-platform"))
        self.assertFalse(service.hide_explorer_icons())
        self.assertFalse(service.restore_explorer_icons())

    def test_windows_service_attaches_panels_and_toggles_desktop_list_view(self) -> None:
        class FakeUser32:
            def __init__(self) -> None:
                self.parents: list[tuple[int, int]] = []
                self.positions: list[tuple[int, int, int, int, int]] = []
                self.insert_after: list[int] = []
                self.flags: list[int] = []
                self.show_calls: list[tuple[int, int]] = []
                self.visible = True

            def FindWindowW(self, class_name, _title):
                return 10 if class_name == "Progman" else 0

            def SendMessageTimeoutW(self, *_args):
                return 1

            def EnumWindows(self, callback, lparam):
                callback(10, lparam)
                return 1

            def FindWindowExW(self, parent, after, class_name, title):
                if class_name == "SHELLDLL_DefView" and int(parent) == 10:
                    return 20
                if class_name == "WorkerW" and int(parent) == 0 and int(after) == 10:
                    return 40
                if (
                    class_name == "SysListView32"
                    and int(parent) == 20
                    and title == "FolderView"
                ):
                    return 30
                return 0

            def SetParent(self, hwnd, parent):
                self.parents.append((int(hwnd), int(parent)))
                return 1

            def GetWindowRect(self, hwnd, rect):
                rects = {
                    40: (-7680, 0, 0, 2160),
                    123: (-2880, 0, -1818, 1548),
                }
                left, top, right, bottom = rects[int(hwnd)]
                rect.contents.left = left
                rect.contents.top = top
                rect.contents.right = right
                rect.contents.bottom = bottom
                return 1

            def SetWindowPos(self, hwnd, _after, x, y, width, height, _flags):
                self.positions.append((int(hwnd), int(x), int(y), int(width), int(height)))
                self.insert_after.append(int(_after))
                self.flags.append(int(_flags))
                return 1

            def ShowWindow(self, hwnd, command):
                self.show_calls.append((int(hwnd), int(command)))
                self.visible = command != 0
                return 0

            def IsWindowVisible(self, hwnd):
                return self.visible

        user32 = FakeUser32()
        service = DesktopTakeoverService(platform_name="win32", user32=user32)

        self.assertEqual(service.attach_panels([123]), TakeoverResult(True, ""))
        self.assertTrue(service.hide_explorer_icons())
        self.assertFalse(service.explorer_icons_visible())
        self.assertTrue(service.restore_explorer_icons())
        self.assertTrue(service.explorer_icons_visible())
        service.detach_panels()

        self.assertEqual(user32.parents, [(123, 0)])
        self.assertEqual(
            user32.positions,
            [
                (123, -2880, 0, 1062, 1548),
                (123, -2880, 0, 1062, 1548),
            ],
        )
        self.assertEqual(user32.insert_after[0], 0)
        self.assertTrue(user32.flags[0] & 0x0004)
        self.assertEqual(user32.show_calls, [(30, 0), (30, 5)])

    def test_attach_fails_and_restores_when_panel_lands_offscreen(self) -> None:
        class FakeUser32:
            def __init__(self) -> None:
                self.parents: list[tuple[int, int]] = []
                self.positions: list[tuple[int, int, int, int, int]] = []
                self._panel_rect = (-2628, 0, -1920, 1032)

            def FindWindowW(self, class_name, _title):
                return 10 if class_name == "Progman" else 0

            def SendMessageTimeoutW(self, *_args):
                return 1

            def EnumWindows(self, callback, lparam):
                callback(10, lparam)
                return 1

            def FindWindowExW(self, parent, after, class_name, _title):
                if class_name == "SHELLDLL_DefView" and int(parent) == 10:
                    return 20
                if class_name == "WorkerW" and int(parent) == 0 and int(after) == 10:
                    return 40
                return 0

            def GetSystemMetrics(self, metric):
                values = {76: -1920, 77: 0, 78: 3627, 79: 1032}
                return values[metric]

            def SetParent(self, hwnd, parent):
                self.parents.append((int(hwnd), int(parent)))
                return 1

            def GetWindowRect(self, hwnd, rect):
                rects = {
                    40: (-1920, 0, 2560, 1600),
                    123: self._panel_rect,
                }
                left, top, right, bottom = rects[int(hwnd)]
                rect.contents.left = left
                rect.contents.top = top
                rect.contents.right = right
                rect.contents.bottom = bottom
                return 1

            def SetWindowPos(self, hwnd, _after, x, y, width, height, _flags):
                self.positions.append((int(hwnd), int(x), int(y), int(width), int(height)))
                self._panel_rect = (int(x), int(y), int(x) + int(width), int(y) + int(height))
                return 1

        user32 = FakeUser32()
        service = DesktopTakeoverService(platform_name="win32", user32=user32)

        result = service.attach_panels([123])

        self.assertEqual(result, TakeoverResult(False, "attached-panel-offscreen"))
        self.assertEqual(user32.parents, [(123, 0)])
        self.assertEqual(
            user32.positions,
            [
                (123, -2628, 0, 708, 1032),
                (123, -2628, 0, 708, 1032),
            ],
        )

    def test_restore_icons_returns_false_when_listview_stays_hidden(self) -> None:
        class FakeUser32:
            def __init__(self) -> None:
                self.visible = False

            def FindWindowW(self, class_name, _title):
                return 10 if class_name == "Progman" else 0

            def SendMessageTimeoutW(self, *_args):
                return 1

            def EnumWindows(self, callback, lparam):
                callback(10, lparam)
                return 1

            def FindWindowExW(self, parent, after, class_name, title):
                if class_name == "SHELLDLL_DefView" and int(parent) == 10:
                    return 20
                if (
                    class_name == "SysListView32"
                    and int(parent) == 20
                    and title == "FolderView"
                ):
                    return 30
                return 0

            def ShowWindow(self, _hwnd, _command):
                # 模拟 Explorer 未就绪:ShowWindow 调用无效,图标保持隐藏。
                return 0

            def IsWindowVisible(self, _hwnd):
                return self.visible

        service = DesktopTakeoverService(platform_name="win32", user32=FakeUser32())

        self.assertFalse(service.restore_explorer_icons())

    def test_reassert_panel_order_groups_panels_directly_above_desktop(self) -> None:
        class FakeUser32:
            def __init__(self) -> None:
                self.order = [900, 123, 800, 124, 10]
                self.positions: list[tuple[int, int, int]] = []

            def FindWindowW(self, class_name, _title):
                return 10 if class_name == "Progman" else 0

            def FindWindowExW(self, parent, _after, class_name, _title):
                if class_name == "SHELLDLL_DefView" and int(parent) == 10:
                    return 20
                return 0

            def EnumWindows(self, callback, lparam):
                for hwnd in list(self.order):
                    if not callback(hwnd, lparam):
                        break
                return 1

            def GetWindow(self, hwnd, command):
                if command != 3:
                    raise AssertionError(f"unexpected GetWindow command: {command}")
                index = self.order.index(int(hwnd))
                return self.order[index - 1] if index else 0

            def SetWindowPos(self, hwnd, after, _x, _y, _width, _height, flags):
                hwnd_value = int(hwnd)
                after_value = int(after)
                self.positions.append((hwnd_value, after_value, int(flags)))
                self.order.remove(hwnd_value)
                self.order.insert(self.order.index(after_value) + 1, hwnd_value)
                return 1

        user32 = FakeUser32()
        service = DesktopTakeoverService(platform_name="win32", user32=user32)
        service._attached_hwnds = [123, 124]

        self.assertTrue(service.reassert_panel_order())

        self.assertEqual(user32.order[-3:], [123, 124, 10])
        self.assertEqual(
            [(hwnd, after) for hwnd, after, _flags in user32.positions],
            [(123, 800), (124, 123)],
        )
        for _hwnd, _after, flags in user32.positions:
            self.assertTrue(flags & 0x0001)
            self.assertTrue(flags & 0x0002)
            self.assertTrue(flags & 0x0010)

    def test_restore_icons_returns_false_when_desktop_window_is_missing(self) -> None:
        class FakeUser32:
            def FindWindowW(self, _class_name, _title):
                return None

            def EnumWindows(self, _callback, _lparam):
                return 1

            def FindWindowExW(self, _parent, _after, _class_name, _title):
                return None

        service = DesktopTakeoverService(platform_name="win32", user32=FakeUser32())

        self.assertFalse(service.restore_explorer_icons())


if __name__ == "__main__":
    unittest.main()
