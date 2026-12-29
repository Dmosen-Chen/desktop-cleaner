"""Pure presentation-mode decisions for resizable Home modules."""

from __future__ import annotations

from typing import Literal

HomePresentationMode = Literal["strip", "compact", "regular", "expanded"]


def home_module_presentation(
    module_id: str,
    width_units: int,
    height_units: int,
) -> HomePresentationMode:
    """Choose content density without depending on Qt geometry."""

    width = max(1, min(8, int(width_units)))
    height = max(1, min(3, int(height_units)))
    if height == 1:
        return "strip"

    if module_id == "schedule":
        if width >= 6:
            return "expanded"
        if width >= 4:
            return "regular"
        return "compact"

    if module_id in {"recent", "calendar"}:
        if width >= 4:
            return "expanded"
        if width >= 3:
            return "regular"
        return "compact"

    if width >= 4:
        return "regular"
    return "compact"
