from __future__ import annotations

import os

from desktop_tidy.services.startup import DISABLE_STARTUP_REGISTRATION_ENV


def test_pytest_disables_real_startup_registration_by_default() -> None:
    assert os.environ.get(DISABLE_STARTUP_REGISTRATION_ENV) == "1"
