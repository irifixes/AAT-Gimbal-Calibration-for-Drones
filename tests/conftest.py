# SPDX-License-Identifier: GPL-3.0-or-later
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="session")
def app():
    from aat_gimbal.app import create_app
    return create_app([])
