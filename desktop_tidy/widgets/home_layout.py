"""Pure grid layout helpers for the Home dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

HOME_GRID_UNITS = 8
HOME_GRID_MAX_ROWS = 6
HOME_MODULE_MAX_HEIGHT_UNITS = 3

HomeModuleLayout = dict[str, dict[str, int]]
HOME_LAYOUT_PRESET_VERSION = 3
LEGACY_HOME_LAYOUT_V1: HomeModuleLayout = {
    "recent": {"x": 0, "y": 0, "w": 4, "h": 1},
    "schedule": {"x": 4, "y": 0, "w": 2, "h": 1},
    "bookmarks": {"x": 6, "y": 0, "w": 2, "h": 1},
    "calendar": {"x": 0, "y": 1, "w": 3, "h": 2},
    "weather": {"x": 3, "y": 1, "w": 2, "h": 1},
}
RECOMMENDED_HOME_LAYOUT_V3: HomeModuleLayout = {
    "schedule": {"x": 0, "y": 0, "w": 8, "h": 2},
    "recent": {"x": 0, "y": 2, "w": 4, "h": 2},
    "calendar": {"x": 4, "y": 2, "w": 4, "h": 2},
    "bookmarks": {"x": 0, "y": 4, "w": 2, "h": 1},
    "weather": {"x": 2, "y": 4, "w": 2, "h": 1},
    "world_time": {"x": 0, "y": 5, "w": 4, "h": 2},
    "ai_usage": {"x": 4, "y": 5, "w": 4, "h": 2},
    "module_manager": {"x": 4, "y": 4, "w": 2, "h": 1},
}


@dataclass(frozen=True)
class HomeLayoutSpec:
    default_w: int
    default_h: int = 1
    min_w: int = 1
    max_w: int = HOME_GRID_UNITS
    min_h: int = 1
    max_h: int = HOME_MODULE_MAX_HEIGHT_UNITS


def layout_specs_from_widgets(specs: Any) -> dict[str, HomeLayoutSpec]:
    """Derive layout bounds for every module directly from its widget spec."""
    return {
        entry.id: HomeLayoutSpec(
            default_w=entry.layout_default_w,
            default_h=entry.layout_default_h,
            min_w=entry.layout_min_w,
            max_w=entry.layout_max_w,
            min_h=entry.layout_min_h,
            max_h=entry.layout_max_h,
        )
        for entry in specs
    }


def _int_value(value: object, fallback: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


def _clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


def _spec_for(module_id: str, specs: Mapping[str, HomeLayoutSpec]) -> HomeLayoutSpec:
    return specs.get(module_id, HomeLayoutSpec(default_w=2, default_h=1))


def _normalize_size(
    module_id: str,
    specs: Mapping[str, HomeLayoutSpec],
    *,
    width: object | None = None,
    height: object | None = None,
) -> tuple[int, int]:
    spec = _spec_for(module_id, specs)
    raw_width = _int_value(width, spec.default_w)
    raw_height = _int_value(height, spec.default_h)
    max_width = _clamp(spec.max_w, spec.min_w, HOME_GRID_UNITS)
    max_height = _clamp(spec.max_h, spec.min_h, HOME_MODULE_MAX_HEIGHT_UNITS)
    return (
        _clamp(raw_width, spec.min_w, max_width),
        _clamp(raw_height, spec.min_h, max_height),
    )


def _normalize_item(
    module_id: str,
    specs: Mapping[str, HomeLayoutSpec],
    value: Mapping[str, object] | None,
) -> dict[str, int]:
    item = dict(value or {})
    width, height = _normalize_size(
        module_id,
        specs,
        width=item.get("w", item.get("width")),
        height=item.get("h", item.get("height")),
    )
    x = _clamp(_int_value(item.get("x", item.get("column")), 0), 0, HOME_GRID_UNITS - width)
    y = max(0, _int_value(item.get("y", item.get("row")), 0))
    return {"x": x, "y": y, "w": width, "h": height}


def occupied_cells_for(item: Mapping[str, int]) -> set[tuple[int, int]]:
    return {
        (row, column)
        for row in range(int(item["y"]), int(item["y"]) + int(item["h"]))
        for column in range(int(item["x"]), int(item["x"]) + int(item["w"]))
    }


def _is_free(
    item: Mapping[str, int],
    layout: Mapping[str, Mapping[str, int]],
    *,
    exclude_module_id: str = "",
) -> bool:
    cells = occupied_cells_for(item)
    for module_id, existing in layout.items():
        if module_id == exclude_module_id:
            continue
        if cells & occupied_cells_for(existing):
            return False
    return True


def _first_free_item(
    module_id: str,
    specs: Mapping[str, HomeLayoutSpec],
    layout: Mapping[str, Mapping[str, int]],
    *,
    preferred: Mapping[str, int] | None = None,
) -> dict[str, int]:
    base = _normalize_item(module_id, specs, preferred)
    if _is_free(base, layout, exclude_module_id=module_id):
        return base
    current_row_end = max(
        (int(item["y"]) + int(item["h"]) for item in layout.values()),
        default=0,
    )
    search_rows = max(HOME_GRID_MAX_ROWS, current_row_end + base["h"])
    for row in range(0, search_rows - base["h"] + 1):
        for column in range(0, HOME_GRID_UNITS - base["w"] + 1):
            candidate = dict(base)
            candidate["x"] = column
            candidate["y"] = row
            if _is_free(candidate, layout, exclude_module_id=module_id):
                return candidate
    return base


def _legacy_span(
    module_id: str,
    specs: Mapping[str, HomeLayoutSpec],
    spans: Mapping[str, object],
) -> dict[str, int]:
    value = spans.get(module_id)
    if isinstance(value, Mapping):
        width = value.get("w", value.get("width"))
        height = value.get("h", value.get("height"))
    else:
        width = value
        height = None
    w, h = _normalize_size(module_id, specs, width=width, height=height)
    return {"x": 0, "y": 0, "w": w, "h": h}


def _legacy_position(positions: Mapping[str, object], module_id: str) -> dict[str, int]:
    value = positions.get(module_id)
    if not isinstance(value, Mapping):
        return {"x": 0, "y": 0}
    return {
        "x": _int_value(value.get("x", value.get("column")), 0),
        "y": _int_value(value.get("y", value.get("row")), 0),
    }


def build_default_module_layout(
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
) -> HomeModuleLayout:
    layout: HomeModuleLayout = {}
    for module_id in modules:
        layout[module_id] = _first_free_item(module_id, specs, layout)
    return layout


def build_recommended_home_layout(
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
) -> HomeModuleLayout:
    layout: HomeModuleLayout = {}
    for module_id in modules:
        preferred = RECOMMENDED_HOME_LAYOUT_V3.get(module_id)
        layout[module_id] = _first_free_item(
            module_id,
            specs,
            layout,
            preferred=preferred,
        )
    leading_rows = min((item["y"] for item in layout.values()), default=0)
    if leading_rows:
        for item in layout.values():
            item["y"] -= leading_rows
    return layout


def migrate_home_layout_preset(
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
    settings: Mapping[str, object],
) -> tuple[HomeModuleLayout, bool]:
    """Use the current preset only when no saved layout information exists."""

    current = normalize_home_module_layout(modules, specs, settings)
    if any(
        isinstance(settings.get(key), Mapping) and bool(settings.get(key))
        for key in ("module_layout", "module_spans", "module_positions")
    ):
        return current, False
    return build_recommended_home_layout(modules, specs), True

def normalize_home_module_layout(
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
    settings: Mapping[str, object],
) -> HomeModuleLayout:
    configured = settings.get("module_layout")
    spans = settings.get("module_spans")
    positions = settings.get("module_positions")
    configured_layout = configured if isinstance(configured, Mapping) else {}
    legacy_spans = spans if isinstance(spans, Mapping) else {}
    legacy_positions = positions if isinstance(positions, Mapping) else {}
    layout: HomeModuleLayout = {}
    for module_id in modules:
        if module_id in configured_layout and isinstance(configured_layout[module_id], Mapping):
            preferred = _normalize_item(module_id, specs, configured_layout[module_id])  # type: ignore[arg-type]
        else:
            preferred = _legacy_span(module_id, specs, legacy_spans)
            preferred.update(_legacy_position(legacy_positions, module_id))
        layout[module_id] = _first_free_item(
            module_id,
            specs,
            layout,
            preferred=preferred,
        )
    return layout


def project_home_module_layout(
    layout: Mapping[str, Mapping[str, int]],
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
    *,
    columns: int,
) -> HomeModuleLayout:
    """Project the canonical eight-column layout into a collision-free viewport grid."""

    column_count = _clamp(_int_value(columns, HOME_GRID_UNITS), 1, HOME_GRID_UNITS)
    preferred_items: list[tuple[str, dict[str, int]]] = []
    for module_id in modules:
        source = layout.get(module_id)
        source_item = source if isinstance(source, Mapping) else {}
        width, height = _normalize_size(
            module_id,
            specs,
            width=source_item.get("w"),
            height=source_item.get("h"),
        )
        width = min(column_count, width)
        preferred_items.append(
            (
                module_id,
                {
                    "x": _clamp(
                        _int_value(source_item.get("x"), 0),
                        0,
                        column_count - width,
                    ),
                    "y": max(0, _int_value(source_item.get("y"), 0)),
                    "w": width,
                    "h": height,
                },
            )
        )

    projected: HomeModuleLayout = {}
    search_rows = max(
        HOME_GRID_MAX_ROWS,
        sum(item["h"] for _module_id, item in preferred_items),
    )
    for module_id, preferred in preferred_items:
        if _is_free(preferred, projected):
            projected[module_id] = preferred
            continue
        for row in range(0, search_rows - preferred["h"] + 1):
            for column in range(0, column_count - preferred["w"] + 1):
                candidate = {**preferred, "x": column, "y": row}
                if _is_free(candidate, projected):
                    projected[module_id] = candidate
                    break
            if module_id in projected:
                break
    return projected


def set_module_position(
    layout: Mapping[str, Mapping[str, int]],
    module_id: str,
    x: int,
    y: int,
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
) -> tuple[bool, HomeModuleLayout]:
    if module_id not in modules or module_id not in layout:
        return False, {key: dict(value) for key, value in layout.items()}
    next_layout = {key: dict(value) for key, value in layout.items()}
    current = next_layout[module_id]
    candidate = _normalize_item(
        module_id,
        specs,
        {"x": x, "y": y, "w": current["w"], "h": current["h"]},
    )
    if candidate == current or not _is_free(candidate, next_layout, exclude_module_id=module_id):
        return False, next_layout
    next_layout[module_id] = candidate
    return True, next_layout


def tier_span(
    tiers: Mapping[str, object] | None,
    tier: str,
) -> tuple[int, int] | None:
    """Return the ``(w, h)`` declared for a size tier, if any."""
    if not isinstance(tiers, Mapping):
        return None
    raw = tiers.get(tier)
    if isinstance(raw, Mapping):
        raw = (raw.get("w"), raw.get("h"))
    if not isinstance(raw, (tuple, list)) or len(raw) != 2:
        return None
    try:
        return (int(raw[0]), int(raw[1]))
    except (TypeError, ValueError):
        return None


def tier_for_size(
    tiers: Mapping[str, object] | None,
    width: int,
    height: int,
) -> str:
    """Return the tier id whose span equals ``(width, height)``, else ``""``."""
    if not isinstance(tiers, Mapping):
        return ""
    for tier in tiers:
        span = tier_span(tiers, str(tier))
        if span == (int(width), int(height)):
            return str(tier)
    return ""


def _layout_order(
    modules: list[str],
    layout: Mapping[str, Mapping[str, int]],
) -> list[str]:
    known = [module_id for module_id in modules if module_id in layout]
    extras = [module_id for module_id in layout if module_id not in modules]
    return known + extras


def apply_module_size(
    layout: Mapping[str, Mapping[str, int]],
    module_id: str,
    width: int,
    height: int,
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
) -> tuple[bool, HomeModuleLayout]:
    """Resize one module and reflow neighbours so nothing overlaps or overflows.

    The resized module keeps its grid anchor (clamped into bounds) and is
    placed first; every other module keeps its preferred position when still
    free, otherwise it yields to the next free cell.
    """
    ordered = _layout_order(modules, layout)
    normalized: HomeModuleLayout = {
        mid: _normalize_item(mid, specs, layout[mid]) for mid in ordered
    }
    if module_id not in normalized:
        return False, normalized
    width, height = _normalize_size(module_id, specs, width=width, height=height)
    current = normalized[module_id]
    if current["w"] == width and current["h"] == height:
        return False, normalized
    preferred: HomeModuleLayout = {mid: dict(item) for mid, item in normalized.items()}
    preferred[module_id] = {
        "x": _clamp(current["x"], 0, HOME_GRID_UNITS - width),
        "y": max(0, current["y"]),
        "w": width,
        "h": height,
    }
    index_of = {mid: index for index, mid in enumerate(normalized)}
    order = [module_id] + sorted(
        (mid for mid in normalized if mid != module_id),
        key=lambda mid: (normalized[mid]["y"], normalized[mid]["x"], index_of[mid]),
    )
    rebuilt: HomeModuleLayout = {}
    for mid in order:
        rebuilt[mid] = _first_free_item(
            mid,
            specs,
            rebuilt,
            preferred=preferred[mid],
        )
    if rebuilt == normalized:
        return False, normalized
    return True, rebuilt


def apply_module_tier(
    layout: Mapping[str, Mapping[str, int]],
    module_id: str,
    tier: str,
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
    tiers: Mapping[str, object] | None,
) -> tuple[bool, HomeModuleLayout]:
    """Switch a module to a named size tier and reflow the grid."""
    span = tier_span(tiers, tier)
    if span is None:
        normalized = {
            mid: dict(layout[mid])
            for mid in _layout_order(modules, layout)
        }
        return False, normalized
    return apply_module_size(
        layout,
        module_id,
        span[0],
        span[1],
        modules,
        specs,
    )


def resize_module(
    layout: Mapping[str, Mapping[str, int]],
    module_id: str,
    width: int,
    height: int,
    modules: list[str],
    specs: Mapping[str, HomeLayoutSpec],
) -> tuple[bool, HomeModuleLayout]:
    if module_id not in modules or module_id not in layout:
        return False, {key: dict(value) for key, value in layout.items()}
    next_layout = {key: dict(value) for key, value in layout.items()}
    current = next_layout[module_id]
    candidate = _normalize_item(
        module_id,
        specs,
        {"x": current["x"], "y": current["y"], "w": width, "h": height},
    )
    if candidate["x"] + candidate["w"] > HOME_GRID_UNITS:
        candidate["x"] = max(0, HOME_GRID_UNITS - candidate["w"])
    if candidate == current:
        return False, next_layout
    if not _is_free(candidate, next_layout, exclude_module_id=module_id):
        return False, next_layout
    next_layout[module_id] = candidate
    return True, next_layout
