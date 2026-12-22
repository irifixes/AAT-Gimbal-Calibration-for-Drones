# SPDX-License-Identifier: GPL-3.0-or-later
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("stamp_build", ROOT / "scripts" / "stamp_build.py")
stamp_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stamp_build)
SOURCE = '__version__ = "1.0.0"\nGITHUB_REPOSITORY = "OWNER/app"\n'


def test_stamp():
    assert stamp_build.stamp(SOURCE, "aat/app", "v1.2.0") == \
        '__version__ = "1.2.0"\nGITHUB_REPOSITORY = "aat/app"\n'
    assert '__version__ = "1.0.0"' in stamp_build.stamp(SOURCE, "aat/app")


@pytest.mark.parametrize("repository,tag", [("aat/app", "vnext"), ('a"b', ""), ("aat/app", "main")])
def test_stamp_refuses_bad_values(repository, tag):
    with pytest.raises(SystemExit):
        stamp_build.stamp(SOURCE, repository, tag)
