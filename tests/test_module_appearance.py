from __future__ import annotations

from desktop_tidy.widgets.module_appearance import (
    appearance_stylesheet,
    card_property_values,
    get_module_appearance,
    normalize_appearance_payload,
    normalize_module_appearance,
    resolve_module_appearance,
    set_module_appearance,
)


def test_normalize_payload_keeps_only_valid_overrides():
    assert normalize_appearance_payload("bad") == {}
    assert normalize_appearance_payload(
        {
            "accent_color": "#FF9F43",
            "opacity": 0.9,
            "radius": 6,
            "density": "compact",
        }
    ) == {
        "accent_color": "#ff9f43",
        "opacity": 0.9,
        "radius": 6,
        "density": "compact",
    }
    assert normalize_appearance_payload({"accent_color": "orange"}) == {}
    assert normalize_appearance_payload({"opacity": 5}) == {"opacity": 1.0}
    assert normalize_appearance_payload({"opacity": 0.01}) == {"opacity": 0.35}
    assert normalize_appearance_payload({"radius": 99}) == {"radius": 24}
    assert normalize_appearance_payload({"radius": -3}) == {}
    assert normalize_appearance_payload({"density": "huge"}) == {}


def test_set_and_get_round_trip_under_module_appearance():
    settings: dict[str, object] = {}
    set_module_appearance(settings, "recent", {"accent_color": "#34d3c0"})
    assert settings["module_appearance"] == {"recent": {"accent_color": "#34d3c0"}}
    assert get_module_appearance(settings, "recent") == {"accent_color": "#34d3c0"}
    assert get_module_appearance(settings, "schedule") == {}

    set_module_appearance(settings, "recent", {})
    assert "module_appearance" not in settings


def test_normalize_module_appearance_drops_invalid_entries():
    settings: dict[str, object] = {
        "module_appearance": {
            "recent": {"accent_color": "bad", "radius": 8},
            "broken": "nope",
        }
    }
    assert normalize_module_appearance(settings) is True
    assert settings["module_appearance"] == {"recent": {"radius": 8}}

    settings["module_appearance"] = {"broken": "nope"}
    assert normalize_module_appearance(settings) is True
    assert "module_appearance" not in settings
    assert normalize_module_appearance(settings) is False


def test_resolve_inherits_global_defaults():
    resolved = resolve_module_appearance(
        {"module_appearance": {"ai_usage": {"opacity": 0.85}}},
        "ai_usage",
        accent_fallback="#123456",
    )
    assert resolved.accent_color == "#123456"
    assert resolved.opacity == 0.85
    assert resolved.radius == 16
    assert resolved.density == "normal"

    defaulted = resolve_module_appearance({}, "weather")
    assert defaulted.opacity is None
    assert defaulted.density == "normal"


def test_card_properties_and_stylesheet_cover_only_overridden_values():
    assert card_property_values({}) == {
        "card_accent": "",
        "card_opacity": "",
        "card_radius": "",
        "card_density": "",
    }
    assert card_property_values(
        {"accent_color": "#ff6b8b", "opacity": 0.9, "radius": 6, "density": "compact"}
    ) == {
        "card_accent": "#ff6b8b",
        "card_opacity": "0.90",
        "card_radius": "6",
        "card_density": "compact",
    }

    qss = appearance_stylesheet(
        {
            "recent": {"accent_color": "#ff6b8b", "opacity": 0.9},
            "weather": {"radius": 6, "density": "compact"},
        }
    )
    assert 'QFrame.HomeModuleCard[card_accent="#ff6b8b"]' in qss
    assert 'QFrame.HomeModuleCard[card_accent="#ff6b8b"]:hover' in qss
    assert 'QFrame.HomeModuleCard[card_opacity="0.90"]' in qss
    assert "rgba(21, 27, 38, 230)" in qss
    assert 'QFrame.HomeModuleCard[card_radius="6"]' in qss
    assert 'QFrame.HomeModuleCard[card_density="compact"] QLabel.HomeModuleTitle' in qss
    assert "card_density=\"compact\"] QLabel.HomeModuleTitle" in qss
    assert appearance_stylesheet({}) == ""
