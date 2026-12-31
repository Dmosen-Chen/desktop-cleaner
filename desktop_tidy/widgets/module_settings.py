"""Single-source accessors for Home module data stored under ``module_settings``."""

from __future__ import annotations

from typing import Any

MODULE_SETTINGS_KEY = "module_settings"

# Top-level keys from schema v5 and earlier, mapped to their owning module.
# Reads still fall back to these keys for legacy callers; writes never recreate them.
LEGACY_TOPLEVEL_MODULE_KEYS: dict[str, str] = {
    "program_usage_items": "recent",
    "program_usage_status": "recent",
    "program_usage_window_days": "recent",
    "program_usage_pinned_paths": "recent",
    "program_usage_excluded_paths": "recent",
    "reminders": "schedule",
    "bookmarks": "bookmarks",
    "selected_date": "calendar",
    "weather": "weather",
}

# Removed before the program-usage ranking replaced it; kept only for migration cleanup.
_RETIRED_TOPLEVEL_KEYS = ("recent_items",)


def get_module_payload(
    settings: dict[str, object],
    module_id: str,
) -> dict[str, Any]:
    """Return a copy of one module's settings, including legacy top-level values."""
    modules = settings.get(MODULE_SETTINGS_KEY)
    payload = modules.get(module_id) if isinstance(modules, dict) else None
    result = dict(payload) if isinstance(payload, dict) else {}
    for key, owner in LEGACY_TOPLEVEL_MODULE_KEYS.items():
        if owner == module_id and key in settings and key not in result:
            result[key] = settings[key]
    return result


def get_module_setting(
    settings: dict[str, object],
    module_id: str,
    key: str,
    *,
    default: Any = None,
) -> Any:
    """Read a module value from ``module_settings``, tolerating legacy top-level keys."""
    modules = settings.get(MODULE_SETTINGS_KEY)
    if isinstance(modules, dict):
        payload = modules.get(module_id)
        if isinstance(payload, dict) and key in payload:
            return payload[key]
    if LEGACY_TOPLEVEL_MODULE_KEYS.get(key) == module_id:
        return settings.get(key, default)
    return default


def has_module_setting(
    settings: dict[str, object],
    module_id: str,
    key: str,
) -> bool:
    modules = settings.get(MODULE_SETTINGS_KEY)
    if isinstance(modules, dict):
        payload = modules.get(module_id)
        if isinstance(payload, dict) and key in payload:
            return True
    return LEGACY_TOPLEVEL_MODULE_KEYS.get(key) == module_id and key in settings


def set_module_setting(
    settings: dict[str, object],
    module_id: str,
    key: str,
    value: object,
) -> None:
    """Write only into ``module_settings.<module_id>`` and drop any legacy duplicate."""
    modules = settings.get(MODULE_SETTINGS_KEY)
    updated = dict(modules) if isinstance(modules, dict) else {}
    payload = dict(updated.get(module_id)) if isinstance(updated.get(module_id), dict) else {}
    payload[key] = value
    updated[module_id] = payload
    settings[MODULE_SETTINGS_KEY] = updated
    if LEGACY_TOPLEVEL_MODULE_KEYS.get(key) == module_id:
        settings.pop(key, None)


def normalize_home_settings(settings: dict[str, object]) -> bool:
    """Move legacy top-level module data into ``module_settings`` in place."""
    changed = False
    modules = settings.get(MODULE_SETTINGS_KEY)
    updated = dict(modules) if isinstance(modules, dict) else {}
    for key, module_id in LEGACY_TOPLEVEL_MODULE_KEYS.items():
        if key not in settings:
            continue
        payload = dict(updated.get(module_id)) if isinstance(updated.get(module_id), dict) else {}
        if key not in payload:
            payload[key] = settings[key]
            updated[module_id] = payload
        settings.pop(key)
        changed = True
    for retired in _RETIRED_TOPLEVEL_KEYS:
        if retired in settings:
            settings.pop(retired)
            changed = True
    if changed and (updated or not isinstance(modules, dict)):
        settings[MODULE_SETTINGS_KEY] = updated
    return changed
