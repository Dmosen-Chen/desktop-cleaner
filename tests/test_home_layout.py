from desktop_tidy.widgets import home_layout
from desktop_tidy.widgets.home_layout import (
    HomeLayoutSpec,
    apply_module_size,
    apply_module_tier,
    build_default_module_layout,
    build_recommended_home_layout,
    normalize_home_module_layout,
    migrate_home_layout_preset,
    resize_module,
    set_module_position,
    tier_for_size,
    tier_span,
)


SPECS = {
    "recent": HomeLayoutSpec(default_w=4, default_h=1),
    "schedule": HomeLayoutSpec(default_w=2, default_h=1),
    "bookmarks": HomeLayoutSpec(default_w=2, default_h=1),
    "calendar": HomeLayoutSpec(default_w=3, default_h=2),
    "weather": HomeLayoutSpec(default_w=2, default_h=1),
}


def _assert_non_overlapping(layout):
    occupied = set()
    for item in layout.values():
        cells = {
            (row, column)
            for row in range(item["y"], item["y"] + item["h"])
            for column in range(item["x"], item["x"] + item["w"])
        }
        assert not occupied & cells
        occupied |= cells


def test_default_home_layout_is_bounded_and_non_overlapping():
    layout = build_default_module_layout(
        ["recent", "schedule", "bookmarks", "calendar", "weather"],
        SPECS,
    )

    occupied = set()
    for item in layout.values():
        assert 0 <= item["x"] <= 7
        assert 0 <= item["y"] <= 5
        assert 1 <= item["w"] <= 8
        assert 1 <= item["h"] <= 3
        assert item["x"] + item["w"] <= 8
        assert item["y"] + item["h"] <= 6
        cells = {
            (row, column)
            for row in range(item["y"], item["y"] + item["h"])
            for column in range(item["x"], item["x"] + item["w"])
        }
        assert not occupied & cells
        occupied |= cells


def test_legacy_spans_and_positions_migrate_to_module_layout():
    settings = {
        "module_spans": {
            "recent": 4,
            "calendar": {"w": 3, "h": 2},
        },
        "module_positions": {
            "recent": {"x": 4, "y": 1},
            "calendar": {"x": 0, "y": 2},
        },
    }

    layout = normalize_home_module_layout(["recent", "calendar"], SPECS, settings)

    assert layout["recent"] == {"x": 4, "y": 1, "w": 4, "h": 1}
    assert layout["calendar"] == {"x": 0, "y": 2, "w": 3, "h": 2}


def test_module_position_rejects_overlap_and_keeps_existing_layout():
    layout = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 1},
        "calendar": {"x": 4, "y": 0, "w": 3, "h": 2},
    }

    changed, next_layout = set_module_position(
        layout,
        "calendar",
        2,
        0,
        ["recent", "calendar"],
        SPECS,
    )

    assert not changed
    assert next_layout == layout


def test_module_position_moves_to_empty_grid_cell():
    layout = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 1},
        "calendar": {"x": 4, "y": 0, "w": 3, "h": 2},
    }

    changed, next_layout = set_module_position(
        layout,
        "calendar",
        0,
        1,
        ["recent", "calendar"],
        SPECS,
    )

    assert changed
    assert next_layout["calendar"] == {"x": 0, "y": 1, "w": 3, "h": 2}
    assert next_layout["recent"] == layout["recent"]


def test_resizing_one_module_does_not_change_other_module_size():
    layout = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 1},
        "calendar": {"x": 4, "y": 1, "w": 3, "h": 2},
    }

    changed, next_layout = resize_module(
        layout,
        "recent",
        2,
        3,
        ["recent", "calendar"],
        SPECS,
    )

    assert changed
    assert next_layout["recent"] == {"x": 0, "y": 0, "w": 2, "h": 3}
    assert next_layout["calendar"] == layout["calendar"]


def test_module_size_is_clamped_without_moving_its_grid_anchor():
    layout = {"weather": {"x": 7, "y": 5, "w": 2, "h": 1}}

    normalized = normalize_home_module_layout(["weather"], SPECS, {"module_layout": layout})

    assert normalized["weather"] == {"x": 6, "y": 5, "w": 2, "h": 1}

    changed, resized = resize_module(
        normalized,
        "weather",
        10,
        5,
        ["weather"],
        SPECS,
    )

    assert changed
    assert resized["weather"] == {"x": 0, "y": 5, "w": 8, "h": 3}


def test_tier_helpers_read_spans_from_spec_tiers():
    tiers = {"S": (2, 1), "M": (4, 2), "L": (8, 3)}

    assert tier_span(tiers, "M") == (4, 2)
    assert tier_span(tiers, "X") is None
    assert tier_span(None, "M") is None
    assert tier_for_size(tiers, 8, 3) == "L"
    assert tier_for_size(tiers, 4, 1) == ""


def test_apply_module_size_reflows_neighbours_without_overlap():
    modules = ["recent", "calendar", "weather"]
    specs = {
        "recent": HomeLayoutSpec(default_w=4, default_h=2, max_w=8, max_h=3),
        "calendar": HomeLayoutSpec(default_w=4, default_h=2, max_w=4, max_h=3),
        "weather": HomeLayoutSpec(default_w=2, default_h=1, max_w=4, max_h=3),
    }
    layout = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 2},
        "calendar": {"x": 4, "y": 0, "w": 4, "h": 2},
        "weather": {"x": 0, "y": 2, "w": 2, "h": 1},
    }

    changed, resized = apply_module_size(layout, "recent", 8, 3, modules, specs)

    assert changed
    assert resized["recent"] == {"x": 0, "y": 0, "w": 8, "h": 3}
    _assert_non_overlapping(resized)
    for item in resized.values():
        assert item["x"] + item["w"] <= 8
    assert resized["calendar"]["y"] >= 3
    assert resized["weather"]["y"] >= 3


def test_apply_module_size_keeps_other_modules_when_space_is_free():
    modules = ["recent", "weather"]
    specs = {
        "recent": HomeLayoutSpec(default_w=4, default_h=2, max_w=8, max_h=3),
        "weather": HomeLayoutSpec(default_w=2, default_h=1, max_w=4, max_h=3),
    }
    layout = {
        "recent": {"x": 0, "y": 0, "w": 8, "h": 3},
        "weather": {"x": 4, "y": 4, "w": 2, "h": 1},
    }

    changed, resized = apply_module_size(layout, "recent", 2, 1, modules, specs)

    assert changed
    assert resized["recent"] == {"x": 0, "y": 0, "w": 2, "h": 1}
    assert resized["weather"] == {"x": 4, "y": 4, "w": 2, "h": 1}
    _assert_non_overlapping(resized)


def test_apply_module_tier_uses_spec_tier_spans():
    modules = ["recent", "weather"]
    specs = {
        "recent": HomeLayoutSpec(default_w=4, default_h=2, max_w=8, max_h=3),
        "weather": HomeLayoutSpec(default_w=2, default_h=1, max_w=4, max_h=3),
    }
    tiers = {"S": (2, 1), "M": (4, 2), "L": (8, 3)}
    layout = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 2},
        "weather": {"x": 6, "y": 0, "w": 2, "h": 1},
    }

    changed, switched = apply_module_tier(layout, "recent", "L", modules, specs, tiers)
    assert changed
    assert switched["recent"] == {"x": 0, "y": 0, "w": 8, "h": 3}
    _assert_non_overlapping(switched)

    same, unchanged = apply_module_tier(switched, "recent", "X", modules, specs, tiers)
    assert not same
    assert unchanged == switched


def test_projected_layout_reflows_four_columns_without_overlap():
    projector = getattr(home_layout, "project_home_module_layout", None)
    assert callable(projector)
    modules = ["recent", "schedule", "bookmarks", "calendar", "weather"]
    canonical = build_default_module_layout(modules, SPECS)

    projected = projector(canonical, modules, SPECS, columns=4)

    _assert_non_overlapping(projected)
    assert projected["recent"] == {"x": 0, "y": 0, "w": 4, "h": 1}
    assert projected["schedule"]["y"] >= 1
    assert projected["calendar"]["h"] == 2


def test_projected_layout_stacks_one_column_using_module_heights():
    projector = getattr(home_layout, "project_home_module_layout", None)
    assert callable(projector)
    modules = ["recent", "schedule", "bookmarks", "calendar", "weather"]
    canonical = build_default_module_layout(modules, SPECS)

    projected = projector(canonical, modules, SPECS, columns=1)

    _assert_non_overlapping(projected)
    assert all(item["x"] == 0 and item["w"] == 1 for item in projected.values())
    assert projected["calendar"]["h"] == 2
    assert projected["weather"]["y"] >= projected["calendar"]["y"] + 2

def test_canonical_layout_extends_rows_when_initial_capacity_is_full():
    modules = [f"module-{index}" for index in range(50)]
    specs = {
        module_id: HomeLayoutSpec(default_w=1, default_h=1)
        for module_id in modules
    }

    layout = build_default_module_layout(modules, specs)

    assert len(layout) == len(modules)
    _assert_non_overlapping(layout)
    assert max(item["y"] for item in layout.values()) >= 6

    normalized = normalize_home_module_layout(
        modules, specs, {"module_layout": layout}
    )
    assert normalized == layout


def test_recommended_layout_prioritizes_full_width_schedule():
    modules = ["recent", "schedule", "bookmarks", "calendar", "weather"]
    specs = {
        **SPECS,
        "recent": HomeLayoutSpec(default_w=4, default_h=2),
        "schedule": HomeLayoutSpec(default_w=8, default_h=2),
        "calendar": HomeLayoutSpec(default_w=4, default_h=2),
    }

    layout = build_recommended_home_layout(modules, specs)

    assert layout["schedule"] == {"x": 0, "y": 0, "w": 8, "h": 2}
    assert layout["recent"] == {"x": 0, "y": 2, "w": 4, "h": 2}
    assert layout["calendar"] == {"x": 4, "y": 2, "w": 4, "h": 2}
    assert layout["bookmarks"] == {"x": 0, "y": 4, "w": 2, "h": 1}
    assert layout["weather"] == {"x": 2, "y": 4, "w": 2, "h": 1}
    _assert_non_overlapping(layout)


def test_recommended_layout_removes_leading_rows_when_schedule_is_hidden():
    modules = ["recent", "calendar"]
    specs = {
        "recent": HomeLayoutSpec(default_w=4, default_h=2),
        "calendar": HomeLayoutSpec(default_w=4, default_h=2),
    }

    layout = build_recommended_home_layout(modules, specs)

    assert layout["recent"] == {"x": 0, "y": 0, "w": 4, "h": 2}
    assert layout["calendar"] == {"x": 4, "y": 0, "w": 4, "h": 2}


def test_existing_v1_default_layout_is_not_replaced_by_new_preset():
    modules = ["recent", "schedule", "bookmarks", "calendar", "weather"]
    legacy = {
        "recent": {"x": 0, "y": 0, "w": 4, "h": 1},
        "schedule": {"x": 4, "y": 0, "w": 2, "h": 1},
        "bookmarks": {"x": 6, "y": 0, "w": 2, "h": 1},
        "calendar": {"x": 0, "y": 1, "w": 3, "h": 2},
        "weather": {"x": 3, "y": 1, "w": 2, "h": 1},
    }

    layout, changed = migrate_home_layout_preset(
        modules,
        SPECS,
        {"module_layout": legacy, "layout_preset_version": 1},
    )

    assert not changed
    assert layout == legacy


def test_v1_custom_layout_is_not_replaced_by_recommended_preset():
    modules = ["recent", "schedule", "calendar"]
    custom = {
        "recent": {"x": 1, "y": 2, "w": 3, "h": 2},
        "schedule": {"x": 4, "y": 2, "w": 2, "h": 1},
        "calendar": {"x": 0, "y": 4, "w": 3, "h": 2},
    }

    layout, changed = migrate_home_layout_preset(
        modules,
        SPECS,
        {"module_layout": custom, "layout_preset_version": 1},
    )

    assert not changed
    assert layout == custom
