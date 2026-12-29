"""Content-capacity policies for fixed-size Home modules."""

from __future__ import annotations

from dataclasses import dataclass

from desktop_tidy.widgets.home_presentation import HomePresentationMode


@dataclass(frozen=True)
class ProgramUsageCapacity:
    columns: int
    rows: int
    visible_items: int
    hidden_items: int


def program_usage_capacity(
    width_units: int,
    height_units: int,
    presentation: HomePresentationMode,
    *,
    total_count: int,
) -> ProgramUsageCapacity:
    columns = max(1, min(4, int(width_units)))
    rows = 1 if presentation == "strip" else max(1, min(3, int(height_units)))
    total = max(0, int(total_count))
    visible_items = min(total, 8, columns * rows)
    return ProgramUsageCapacity(
        columns=columns,
        rows=rows,
        visible_items=visible_items,
        hidden_items=max(0, total - visible_items),
    )


def schedule_entry_capacity(presentation: HomePresentationMode) -> int:
    return {
        "strip": 1,
        "compact": 2,
        "regular": 3,
        "expanded": 4,
    }[presentation]
