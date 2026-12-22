# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import io
import os
import subprocess
import sys
import threading

import pytest

from aat_gimbal.core import updater, updates
from aat_gimbal.core.errors import Cancelled

DATA = os.urandom(700_000)
SHA = hashlib.sha256(DATA).hexdigest()
REPO = "aat/app"
BASE = f"https://github.com/{REPO}/releases/download/v2.0/"


def fetch(data=DATA, size=len(DATA), sha=SHA, tmp=None, cancel=None):
    seen = []
    updater.download("https://x", size, sha, tmp / "f", lambda a, b: seen.append((a, b)),
                     cancel or threading.Event(), lambda url: io.BytesIO(data))
    return seen


def test_download(tmp_path):
    assert fetch(tmp=tmp_path)[-1] == (len(DATA), len(DATA))
    assert (tmp_path / "f").read_bytes() == DATA


@pytest.mark.parametrize("data", [DATA[:-1], DATA + b"x", DATA[:-1] + bytes([DATA[-1] ^ 1]), b""])
def test_damaged_download_is_never_kept(tmp_path, data):
    with pytest.raises(updater.UpdateError):
        fetch(data, tmp=tmp_path)
    assert not (tmp_path / "f").exists()


def test_cancelled_download(tmp_path):
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(Cancelled):
        fetch(tmp=tmp_path, cancel=cancel)
    assert not (tmp_path / "f").exists()


def test_install_exe_keeps_the_old_one_until_cleaned(tmp_path):
    app, package = tmp_path / "App.exe", tmp_path / "package"
    app.write_bytes(b"old")
    package.write_bytes(b"new")
    updater.install(package, app)
    assert app.read_bytes() == b"new" and (tmp_path / "App.exe.old").read_bytes() == b"old"
    updater.remove_old(app)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["App.exe", "package"]


def test_failed_swap_restores_the_old_app(tmp_path):
    app = tmp_path / "App.exe"
    app.write_bytes(b"old")
    with pytest.raises(updater.UpdateError):
        updater._swap(tmp_path / "missing", app)
    assert app.read_bytes() == b"old"


@pytest.mark.skipif(sys.platform != "darwin", reason="needs macOS")
def test_install_refuses_an_image_without_the_app(tmp_path):
    (tmp_path / "content").mkdir()
    (tmp_path / "content" / "file").write_text("x")
    subprocess.run(["hdiutil", "create", "-srcfolder", tmp_path / "content", tmp_path / "x.dmg"], check=True)
    app = tmp_path / "Folder" / "App.app"
    app.mkdir(parents=True)
    with pytest.raises(updater.UpdateError):
        updater.install(tmp_path / "x.dmg", app)
    assert [p.name for p in app.parent.iterdir()] == ["App.app"]


def test_obstacles(tmp_path):
    from pathlib import PurePosixPath
    assert updater.obstacle(None)
    assert "Applications" in updater.obstacle(PurePosixPath("/private/var/AppTranslocation/1/d/App.app"))
    assert "Applications" in updater.obstacle(PurePosixPath("/Volumes/AAT/App.app"))
    assert updater.obstacle(tmp_path / "App.exe") == ""
    assert updater.obstacle(tmp_path / "missing" / "App.exe")


def test_asset_names():
    assert updater.asset_name("win32", "AMD64").endswith("Windows.exe")
    assert updater.asset_name("darwin", "arm64").endswith("macOS.dmg")
    assert updater.asset_name("darwin", "x86_64").endswith("macOS-Intel.dmg")
    assert updater.asset_name("linux", "x86_64") == ""


def release(**changes):
    asset = {"name": "app.exe", "size": 5, "digest": "sha256:" + SHA, "browser_download_url": BASE + "app.exe", **changes}
    return {"tag_name": "v2.0", "html_url": f"https://github.com/{REPO}/releases/tag/v2.0", "assets": [asset]}


def test_update_offers_the_right_file():
    result = updates.check_for_update("1.0", REPO, lambda url: release(), "app.exe")
    assert (result.status, result.asset_url, result.asset_size, result.asset_sha256) == ("newer", BASE + "app.exe", 5, SHA)


@pytest.mark.parametrize("changes", [
    {"browser_download_url": "https://github.com/evil/app/releases/download/v2.0/app.exe"},
    {"browser_download_url": "http://github.com/aat/app/releases/download/v2.0/app.exe"},
    {"digest": None}, {"digest": "sha256:abc"}, {"size": 0}])
def test_unverifiable_files_are_not_installed(changes):
    result = updates.check_for_update("1.0", REPO, lambda url: release(**changes), "app.exe")
    assert result.status == "newer" and not result.asset_url


def test_release_without_its_files_is_not_announced_yet():
    result = updates.check_for_update("1.0", REPO, lambda url: release(name="other"), "app.exe")
    assert result.status == "preparing"
