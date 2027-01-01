from desktop_tidy.widgets.home_presentation import home_module_presentation
from desktop_tidy.widgets.home_capacity import (
    program_usage_capacity,
    schedule_entry_capacity,
)
from desktop_tidy.widgets.home_cards import (
    HOME_CARD_TITLE_FONT_SIZE,
    HOME_INLINE_BUTTON_HEIGHT,
    HOME_MUTED_FONT_SIZE,
    home_card_metrics,
)


def test_shared_card_tokens_define_consistent_hierarchy_and_spacing() -> None:
    regular = home_card_metrics(compact_empty=False, compact_card=False)
    compact = home_card_metrics(compact_empty=False, compact_card=True)
    empty = home_card_metrics(compact_empty=True, compact_card=False)

    assert regular.margins == (18, 15, 18, 15)
    assert regular.spacing == 10
    assert compact.spacing == 8
    assert empty.maximum_height == 132
    assert HOME_CARD_TITLE_FONT_SIZE > HOME_MUTED_FONT_SIZE
    assert HOME_INLINE_BUTTON_HEIGHT == 32


def test_schedule_presentation_promotes_full_width_card() -> None:
    assert home_module_presentation("schedule", 8, 2) == "expanded"
    assert home_module_presentation("schedule", 5, 2) == "regular"
    assert home_module_presentation("schedule", 3, 2) == "compact"
    assert home_module_presentation("schedule", 8, 1) == "strip"


def test_recent_presentation_uses_height_and_width_without_stretching_icons() -> None:
    assert home_module_presentation("recent", 4, 2) == "expanded"
    assert home_module_presentation("recent", 3, 2) == "regular"
    assert home_module_presentation("recent", 2, 2) == "compact"
    assert home_module_presentation("recent", 4, 1) == "strip"


def test_calendar_presentation_switches_from_month_to_week() -> None:
    assert home_module_presentation("calendar", 4, 2) == "expanded"
    assert home_module_presentation("calendar", 3, 2) == "regular"
    assert home_module_presentation("calendar", 2, 2) == "compact"
    assert home_module_presentation("calendar", 4, 1) == "strip"


def test_other_modules_use_conservative_presentation_modes() -> None:
    assert home_module_presentation("weather", 2, 1) == "strip"
    assert home_module_presentation("bookmarks", 2, 2) == "compact"
    assert home_module_presentation("custom", 4, 2) == "regular"


def test_program_usage_capacity_respects_exact_module_units() -> None:
    narrow = program_usage_capacity(1, 1, "strip", total_count=8)
    regular = program_usage_capacity(3, 2, "regular", total_count=8)

    assert (narrow.columns, narrow.rows, narrow.visible_items, narrow.hidden_items) == (
        1,
        1,
        1,
        7,
    )
    assert (regular.columns, regular.rows, regular.visible_items, regular.hidden_items) == (
        3,
        2,
        6,
        2,
    )


def test_schedule_capacity_is_bounded_by_presentation_density() -> None:
    assert schedule_entry_capacity("strip") == 1
    assert schedule_entry_capacity("compact") == 2
    assert schedule_entry_capacity("regular") == 3
    assert schedule_entry_capacity("expanded") == 4
