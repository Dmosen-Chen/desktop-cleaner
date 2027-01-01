"""Per-card appearance overrides for Home dashboard modules.

Stored under ``widget_settings.module_appearance.<module_id>``. Only explicitly
configured keys are persisted; every absent key inherits the global
``HOME_VISUAL`` tokens, so a card without overrides renders exactly as before.

Card widgets receive the resolved values as Qt dynamic properties
(``card_accent / card_opacity / card_radius / card_density``) and the dashboard
stylesheet adds attribute-selector rules for every value in use. That keeps one
stylesheet for the whole dashboard while still letting QSS pick per-card values.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Mapping

MODULE_APPEARANCE_KEY = "module_appearance"

DEFAULT_CARD_ACCENT = "#2aa8ff"
DEFAULT_CARD_RADIUS = 16
DEFAULT_CARD_DENSITY = "normal"
DEFAULT_CARD_OPACITY = 0.89
BASE_CARD_RGB = (21, 27, 38)
BASE_CARD_ALPHA = 226

MIN_OPACITY = 0.35
MAX_OPACITY = 1.0
MIN_RADIUS = 0
MAX_RADIUS = 24

DENSITIES = ("compact", "normal", "comfortable")
DENSITY_LABELS = (("紧凑", "compact"), ("标准", "normal"), ("宽松", "comfortable"))

ACCENT_PRESETS: tuple[tuple[str, str], ...] = (
    ("继承全局", ""),
    ("系统蓝", "#2aa8ff"),
    ("青", "#34d3c0"),
    ("紫", "#8b7cf6"),
    ("橙", "#ff9f43"),
    ("玫红", "#ff6b8b"),
    ("绿", "#4ade80"),
)

OPACITY_PRESETS: tuple[tuple[str, float | str], ...] = (
    ("", ""),
    ("100%", 1.0),
    ("95%", 0.95),
    ("90%", 0.9),
    ("85%", 0.85),
    ("80%", 0.8),
)

RADIUS_PRESETS: tuple[tuple[str, int | str], ...] = (
    ("", ""),
    ("14 px", 14),
    ("10 px", 10),
    ("6 px", 6),
    ("0 px", 0),
)

_DENSITY_ALIASES = {
    "compact": "compact",
    "normal": "normal",
    "comfortable": "comfortable",
}
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


@dataclass(frozen=True)
class CardAppearance:
    """Resolved appearance for one card (all values concrete)."""

    accent_color: str = DEFAULT_CARD_ACCENT
    opacity: float | None = None
    radius: int = DEFAULT_CARD_RADIUS
    density: str = DEFAULT_CARD_DENSITY


def _is_hex_color(value: object) -> bool:
    return isinstance(value, str) and bool(_HEX_COLOR_RE.match(value))


def _rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def normalize_appearance_payload(payload: object) -> dict[str, Any]:
    """Return only valid, explicitly configured override keys."""
    if not isinstance(payload, Mapping):
        return {}
    result: dict[str, Any] = {}
    accent = payload.get("accent_color")
    if _is_hex_color(accent):
        result["accent_color"] = str(accent).lower()
    if "opacity" in payload and payload.get("opacity") not in (None, ""):
        try:
            opacity = float(payload["opacity"])  # type: ignore[arg-type]
        except (TypeError, ValueError):
            opacity = -1.0
        if opacity >= 0:
            result["opacity"] = round(
                max(MIN_OPACITY, min(MAX_OPACITY, opacity)), 2
            )
    if "radius" in payload and payload.get("radius") not in (None, ""):
        try:
            radius = int(payload["radius"])  # type: ignore[arg-type]
        except (TypeError, ValueError):
            radius = -1
        if radius >= 0:
            result["radius"] = max(MIN_RADIUS, min(MAX_RADIUS, radius))
    density = payload.get("density")
    if isinstance(density, str):
        normalized_density = _DENSITY_ALIASES.get(density.strip().lower())
        if normalized_density:
            result["density"] = normalized_density
    return result


def get_module_appearance(
    settings: Mapping[str, object],
    module_id: str,
) -> dict[str, Any]:
    """Return the normalized override payload for one module (copy)."""
    appearance = settings.get(MODULE_APPEARANCE_KEY)
    if not isinstance(appearance, Mapping):
        return {}
    return normalize_appearance_payload(appearance.get(module_id))


def set_module_appearance(
    settings: dict[str, object],
    module_id: str,
    payload: object,
) -> None:
    """Write only into ``module_appearance.<module_id>``; drop empty entries."""
    normalized = normalize_appearance_payload(payload)
    appearance = settings.get(MODULE_APPEARANCE_KEY)
    updated = dict(appearance) if isinstance(appearance, Mapping) else {}
    if normalized:
        updated[module_id] = normalized
    else:
        updated.pop(module_id, None)
    if updated:
        settings[MODULE_APPEARANCE_KEY] = updated
    else:
        settings.pop(MODULE_APPEARANCE_KEY, None)


def normalize_module_appearance(settings: dict[str, object]) -> bool:
    """Sanitize ``module_appearance`` in place; returns True when modified."""
    appearance = settings.get(MODULE_APPEARANCE_KEY)
    if appearance is None:
        return False
    if not isinstance(appearance, Mapping):
        settings.pop(MODULE_APPEARANCE_KEY, None)
        return True
    cleaned: dict[str, dict[str, Any]] = {}
    for module_id, payload in appearance.items():
        if not isinstance(module_id, str):
            continue
        normalized = normalize_appearance_payload(payload)
        if normalized:
            cleaned[module_id] = normalized
    if cleaned:
        changed = cleaned != appearance
        if changed:
            settings[MODULE_APPEARANCE_KEY] = cleaned
        return changed
    settings.pop(MODULE_APPEARANCE_KEY, None)
    return True


def resolve_module_appearance(
    settings: Mapping[str, object],
    module_id: str,
    *,
    accent_fallback: str = DEFAULT_CARD_ACCENT,
) -> CardAppearance:
    """Resolve inherited values into a concrete :class:`CardAppearance`."""
    payload = get_module_appearance(settings, module_id)
    return CardAppearance(
        accent_color=str(payload.get("accent_color") or accent_fallback),
        opacity=payload.get("opacity"),
        radius=int(payload.get("radius", DEFAULT_CARD_RADIUS)),
        density=str(payload.get("density") or DEFAULT_CARD_DENSITY),
    )


def card_property_values(payload: object) -> dict[str, str]:
    """Return the Qt dynamic properties for one card's override payload."""
    overrides = normalize_appearance_payload(payload)
    props = {
        "card_accent": "",
        "card_opacity": "",
        "card_radius": "",
        "card_density": "",
    }
    if "accent_color" in overrides:
        props["card_accent"] = overrides["accent_color"]
    if "opacity" in overrides:
        props["card_opacity"] = f"{overrides['opacity']:.2f}"
    if "radius" in overrides:
        props["card_radius"] = str(overrides["radius"])
    if "density" in overrides:
        props["card_density"] = overrides["density"]
    return props


def _card_selector(attr: str, value: str, suffix: str = "") -> str:
    return f'QFrame.HomeModuleCard[{attr}="{value}"]{suffix}'


def appearance_stylesheet(appearance: Mapping[str, object]) -> str:
    """Build QSS attribute-selector rules for all overridden card values."""
    if not isinstance(appearance, Mapping) or not appearance:
        return ""
    accents: set[str] = set()
    opacities: set[str] = set()
    radii: set[str] = set()
    densities: set[str] = set()
    for payload in appearance.values():
        overrides = normalize_appearance_payload(payload)
        if "accent_color" in overrides:
            accents.add(overrides["accent_color"])
        if "opacity" in overrides:
            opacities.add(f"{overrides['opacity']:.2f}")
        if "radius" in overrides:
            radii.add(str(overrides["radius"]))
        if "density" in overrides:
            densities.add(overrides["density"])
    rules: list[str] = []
    base_r, base_g, base_b = BASE_CARD_RGB
    for accent in sorted(accents):
        red, green, blue = _rgb(accent)
        rules.append(
            f"{_card_selector('card_accent', accent)} {{\n"
            f"    border: 1px solid rgba({red}, {green}, {blue}, 86);\n"
            "}"
        )
        rules.append(
            f"{_card_selector('card_accent', accent, ':hover')} {{\n"
            f"    border: 1px solid rgba({red}, {green}, {blue}, 200);\n"
            "}"
        )
    for value in sorted(opacities, key=float, reverse=True):
        alpha = round(float(value) * 255)
        rules.append(
            f"{_card_selector('card_opacity', value)} {{\n"
            f"    background: rgba({base_r}, {base_g}, {base_b}, {alpha});\n"
            "}"
        )
    for value in sorted(radii, key=int):
        rules.append(
            f"QFrame.HomeModuleCard[card_radius=\"{value}\"] {{\n"
            f"    border-radius: {value}px;\n"
            "}"
        )
    density_title_sizes = {"compact": 14, "comfortable": 17}
    for value in sorted(densities):
        font_size = density_title_sizes.get(value)
        if font_size is None:
            continue
        rules.append(
            f'{_card_selector("card_density", value)} QLabel.HomeModuleTitle {{\n'
            f"    font-size: {font_size}px;\n"
            "}"
        )
    return "\n".join(rules)
