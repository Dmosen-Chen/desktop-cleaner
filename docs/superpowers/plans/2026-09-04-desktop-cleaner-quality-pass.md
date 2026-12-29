# Desktop Cleaner Quality Pass Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve the current Desktop Cleaner settings, Home modules, display stability, scheduling, program ranking, visual consistency, and maintainability without changing user data or the global configuration schema.

**Architecture:** Preserve `PanelTab.widget_settings` and the existing eight-column Home geometry contract. Add small presentation/policy helpers around the existing implementations, keep Home geometry independent from content, and make settings pages responsive through a reusable centered scroll host and sticky action footer.

**Tech Stack:** Python 3.13, PySide6, pytest, Windows APIs, PyInstaller.

---

### Task 1: Responsive settings shell

**Files:**
- Modify: `desktop_tidy/ui/settings_window.py`
- Test: `tests/test_qt_settings.py`

- [x] Add failing Qt tests for narrow and wide settings sizes, a horizontally bounded content page, vertical scrolling, and an always-visible save footer.
- [x] Run the focused tests and confirm they fail for the missing responsive contract.
- [x] Add a reusable centered scroll host and move Save outside the scrolling page.
- [x] Make Home section navigation fit without increasing minimum window width.
- [x] Run `python -m pytest tests/test_qt_settings.py -q`.

### Task 2: Home module content-capacity policy

**Files:**
- Create: `desktop_tidy/widgets/home_capacity.py`
- Modify: `desktop_tidy/widgets/home.py`
- Test: `tests/test_home_presentation.py`
- Test: `tests/test_home_program_usage.py`

- [x] Add failing pure tests for icon and schedule capacities at representative `w/h` spans.
- [x] Implement capacity calculations independent of QWidget geometry.
- [x] Limit rendered rows to module capacity, keep module geometry unchanged, and expose hidden counts through a compact status or tooltip.
- [x] Verify long names elide visually while full names remain available in tooltips.
- [x] Run the two focused test files.

### Task 3: Display topology and DPI resilience

**Files:**
- Modify: `desktop_tidy/services/display_geometry.py`
- Modify: `desktop_tidy/ui/panel_group.py`
- Modify: `desktop_tidy/services/diagnostics.py`
- Test: `tests/test_display_geometry.py`
- Test: `tests/test_qt_panel_group.py`

- [x] Add failing tests for removed monitors, negative coordinates, and 125/150 percent logical DPI transitions.
- [x] Keep the existing application debounce, map orphaned panels to the nearest valid screen, and clamp frames once per stable topology revision.
- [x] Include screen ID, logical DPI, panel rectangle, and topology revision in diagnostics without personal file paths.
- [x] Run the focused display and panel tests.

### Task 4: Schedule timeline presentation

**Files:**
- Modify: `desktop_tidy/widgets/home_schedule.py`
- Create: `desktop_tidy/widgets/schedule_presenter.py`
- Modify: `desktop_tidy/widgets/home.py`
- Test: `tests/test_home_schedule.py`
- Test: `tests/test_widget_plugins.py`

- [x] Add failing tests for all-day, current, upcoming, completed, and overdue presentation states.
- [x] Build normalized timeline rows in the presenter and render those rows in Home.
- [x] Keep quick add on Home and full editing in settings.
- [x] Ensure calendar selection changes only the selected schedule date, not the real current date.
- [x] Run the focused schedule and Home plugin tests.

### Task 5: Program ranking controls and noise filtering

**Files:**
- Modify: `desktop_tidy/services/program_usage.py`
- Modify: `desktop_tidy/services/windows_program_usage.py`
- Modify: `desktop_tidy/widgets/home.py`
- Modify: `desktop_tidy/ui/settings_window.py`
- Test: `tests/test_program_usage.py`
- Test: `tests/test_program_usage_windows.py`
- Test: `tests/test_home_program_usage.py`

- [x] Add failing tests for 7/30-day windows, executable alias merging, and updater/uninstaller noise exclusion.
- [x] Persist the selected ranking window inside Home widget settings.
- [x] Add a compact segmented 7-day/30-day control and contextual Open, Pin, and Exclude actions.
- [x] Keep collection asynchronous and do not include documents or URLs.
- [x] Run the focused usage tests.

### Task 6: Visual tokens and responsibility extraction

**Files:**
- Create: `desktop_tidy/widgets/home_cards.py`
- Modify: `desktop_tidy/widgets/home_presentation.py`
- Modify: `desktop_tidy/widgets/home.py`
- Modify: `desktop_tidy/ui/settings_window.py`
- Test: `tests/test_home_presentation.py`
- Test: `tests/test_settings_stylesheet.py`

- [x] Add failing tests for shared card spacing, title hierarchy, button height, and locked-state edit affordances.
- [x] Move reusable Home card header/body primitives out of `home.py`.
- [x] Centralize Home and settings visual constants and remove per-widget conflicting size rules.
- [x] Keep wallpapers untouched and preserve card alpha contrast.
- [x] Run focused presentation and stylesheet tests.

### Task 7: Release hygiene and acceptance

**Files:**
- Modify: `.gitignore`
- Modify: `scripts/prepare_build.py`
- Modify: `scripts/smoke_exe.py`
- Test: `tests/test_prepare_build.py`
- Test: `tests/test_smoke_exe.py`

- [x] Add failing checks that reject tracked or candidate `.orig`, transient `.tmp`, and stale visible Qt probe windows.
- [x] Ignore only generated local artifacts; do not delete unknown user files automatically.
- [x] Run all directly affected tests, then the full suite after all batches are green.
- [x] Build a replacement release candidate, run isolated EXE smoke, verify SHA256, and confirm real configuration remains unchanged.
- [x] Manually verify Home, settings at narrow/wide sizes, two panel windows, schedule add, ranking switch, weather, and lock/unlock geometry.
