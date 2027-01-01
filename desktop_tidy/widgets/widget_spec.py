"""Declarative widget specification: the single source of truth for Home modules.

A :class:`WidgetSpec` declares identity, layout bounds, appearance overrides,
data settings and interaction flags for one Home dashboard module. Runtime
widgets, the settings window and persistence all read from this spec, so a new
module only needs one spec entry plus a factory.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Mapping

from desktop_tidy.widgets.home_layout import (
    HomeLayoutSpec,
    layout_specs_from_widgets,
)

DashboardModuleSize = Literal["hero", "wide", "normal", "compact"]
DashboardModuleRenderMode = Literal["hero", "wide", "normal", "compact"]
DashboardModuleEmptyPolicy = Literal["normal", "compact", "hidden"]
DashboardModuleFactory = Callable[
    [dict[str, object], "WidgetSpec", bool, DashboardModuleRenderMode],
    Any,
]

SettingKind = Literal["bool", "int", "choice", "text", "list", "dict"]

# Editor ids understood by the settings window. An empty editor renders a
# generic control from ``SettingField.kind``; ``runtime`` renders nothing.
SETTING_EDITOR_RUNTIME = "runtime"


@dataclass(frozen=True)
class SettingField:
    """One persisted data field owned by a module (stored under module_settings)."""

    key: str
    label: str
    kind: SettingKind = "text"
    default: Any = None
    choices: tuple[tuple[str, Any], ...] = ()
    minimum: int = 0
    maximum: int = 9999
    editor: str = ""
    section: str = "content"
    group_title: str = ""
    help_text: str = ""
    max_items: int = 0

    def coerce(self, value: Any) -> Any:
        """Return a value normalized to this field's declared kind."""
        if self.kind == "bool":
            return bool(value)
        if self.kind == "int":
            try:
                number = int(value)
            except (TypeError, ValueError):
                number = int(self.default or 0)
            return max(self.minimum, min(self.maximum, number))
        if self.kind == "choice":
            allowed = [option for _label, option in self.choices]
            return value if value in allowed else self.default
        if self.kind == "text":
            return "" if value is None else str(value)
        if self.kind == "list":
            items = list(value) if isinstance(value, list) else []
            if self.max_items > 0:
                items = items[: self.max_items]
            return items
        if self.kind == "dict":
            return dict(value) if isinstance(value, dict) else {}
        return value


@dataclass(frozen=True)
class WidgetSpec:
    """Complete declarative description of one Home dashboard module."""

    # Identity
    id: str
    display_name: str
    size: DashboardModuleSize
    empty_state: str
    version: int = 1
    category: str = "general"

    # Layout / rendering
    priority: int = 50
    preferred_span: int = 1
    render_mode: DashboardModuleRenderMode = "normal"
    empty_policy: DashboardModuleEmptyPolicy = "normal"
    default_visible: bool = True
    refresh_interval_seconds: int = 0
    layout_default_w: int = 2
    layout_default_h: int = 1
    layout_min_w: int = 1
    layout_max_w: int = 8
    layout_min_h: int = 1
    layout_max_h: int = 3
    size_tiers: Mapping[str, tuple[int, int]] = field(default_factory=dict)
    default_tier: str = ""

    # Data
    settings_schema: tuple[SettingField, ...] = ()

    # Appearance overrides (unset keys inherit the global HOME_VISUAL tokens)
    visual_overrides: Mapping[str, Any] = field(default_factory=dict)

    # Interaction
    draggable: bool = True
    resizable: bool = True
    closable: bool = False
    collapsible: bool = False

    # Integration
    standalone_enabled: bool = True
    settings_section: str = ""
    permissions: tuple[str, ...] = ()

    factory: DashboardModuleFactory | None = field(default=None, repr=False, compare=False)

    # -- derived layout ---------------------------------------------------
    def layout_spec(self) -> HomeLayoutSpec:
        return HomeLayoutSpec(
            default_w=self.layout_default_w,
            default_h=self.layout_default_h,
            min_w=self.layout_min_w,
            max_w=self.layout_max_w,
            min_h=self.layout_min_h,
            max_h=self.layout_max_h,
        )

    # -- size tiers -------------------------------------------------------
    def tier_span(self, tier: str) -> tuple[int, int] | None:
        from desktop_tidy.widgets.home_layout import tier_span

        return tier_span(self.size_tiers, tier)

    def tier_for_size(self, width: int, height: int) -> str:
        from desktop_tidy.widgets.home_layout import tier_for_size

        return tier_for_size(self.size_tiers, width, height)

    def tier_choices(self) -> tuple[tuple[str, str], ...]:
        """Ordered ``(label, tier_id)`` pairs, S/M/L first."""
        labels = {"S": "S 紧凑", "M": "M 标准", "L": "L 宽屏"}
        preferred = [tier for tier in ("S", "M", "L") if tier in self.size_tiers]
        remainder = [tier for tier in self.size_tiers if tier not in preferred]
        return tuple(
            (labels.get(str(tier), str(tier)), str(tier))
            for tier in [*preferred, *remainder]
        )

    # -- data schema ------------------------------------------------------
    def setting(self, key: str) -> SettingField | None:
        for entry in self.settings_schema:
            if entry.key == key:
                return entry
        return None

    def default_module_settings(self) -> dict[str, Any]:
        return {
            entry.key: entry.coerce(entry.default)
            for entry in self.settings_schema
            if entry.editor != SETTING_EDITOR_RUNTIME
        }

    # -- rendering --------------------------------------------------------
    def create_widget(
        self,
        settings: dict[str, object],
        *,
        compact: bool = False,
        render_mode: DashboardModuleRenderMode | None = None,
    ) -> Any:
        mode = "compact" if compact else (render_mode or self.render_mode)
        try:
            if self.factory is not None:
                return self.factory(settings, self, compact, mode)
        except Exception as exc:
            from desktop_tidy.widgets.dashboard_modules import _module_card

            return _module_card(
                self,
                [f"模块加载失败：{exc}"],
                compact=compact,
                render_mode=mode,
                muted=True,
            )
        from desktop_tidy.widgets.dashboard_modules import _module_card

        return _module_card(
            self,
            [self.empty_state],
            compact=compact,
            render_mode=mode,
            muted=True,
        )


def spec_schema_fields(
    specs: Any,
    *,
    section: str | None = None,
) -> list[tuple[str, SettingField]]:
    """Return ``(module_id, field)`` pairs, optionally filtered by UI section."""
    pairs: list[tuple[str, SettingField]] = []
    for spec in specs:
        for entry in spec.settings_schema:
            if section is not None and entry.section != section:
                continue
            pairs.append((spec.id, entry))
    return pairs
