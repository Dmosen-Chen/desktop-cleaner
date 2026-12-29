"""Shared pytest hooks for desktop_tidy."""

from __future__ import annotations

import sys

import pytest

from desktop_tidy.services.startup import DISABLE_STARTUP_REGISTRATION_ENV


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "allow_startup_registration: allow this test to exercise startup registration",
    )


@pytest.fixture(autouse=True)
def _isolate_startup_registration(
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    if request.node.get_closest_marker("allow_startup_registration") is not None:
        monkeypatch.delenv(DISABLE_STARTUP_REGISTRATION_ENV, raising=False)
        return
    monkeypatch.setenv(DISABLE_STARTUP_REGISTRATION_ENV, "1")


@pytest.fixture(autouse=True)
def _reset_active_desktop_applications() -> None:
    yield
    application_module = sys.modules.get("desktop_tidy.application")
    if application_module is None:
        return
    active_desktop_apps = application_module._active_desktop_apps

    for application in list(active_desktop_apps):
        application._shutdown(persist=False)
    active_desktop_apps.clear()
