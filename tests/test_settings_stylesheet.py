from desktop_tidy.ui.settings_window import (
    SETTINGS_CONTROL_MIN_HEIGHT,
    _SETTINGS_WINDOW_STYLE,
)


def test_settings_controls_share_a_readable_minimum_height() -> None:
    assert SETTINGS_CONTROL_MIN_HEIGHT == 24
    assert f"min-height: {SETTINGS_CONTROL_MIN_HEIGHT}px;" in _SETTINGS_WINDOW_STYLE
