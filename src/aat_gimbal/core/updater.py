# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Installs an update over the running app.

The download must match the size and SHA-256 that GitHub publishes for it.
The old app is moved aside, not deleted, until the new one is in place, so a
failure at any point leaves a working app.
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable

from .errors import Cancelled

OLD_SUFFIX = ".old"
CHUNK = 256 * 1024


class UpdateError(Exception):
    """The message is shown to the user."""


def asset_name(system: str = sys.platform, machine: str | None = None) -> str:
    """The release file that fits this computer, or an empty string."""
    machine = (machine or platform.machine()).lower()
    if system == "win32":
        return "AAT-Gimbal-Calibration-Windows.exe"
    if system == "darwin":
        return f"AAT-Gimbal-Calibration-macOS{'' if machine == 'arm64' else '-Intel'}.dmg"
    return ""


def installed_app() -> Path | None:
    """The .exe or .app to replace. None when running from source."""
    if not getattr(sys, "frozen", False):
        return None
    program = Path(sys.executable).resolve()
    if sys.platform == "win32":
        return program
    if sys.platform == "darwin":
        return next((p for p in program.parents if p.suffix == ".app"), None)
    return None


def obstacle(app: Path | None) -> str:
    """Why this copy cannot replace itself, or an empty string."""
    if app is None:
        return "This copy cannot update itself."
    if "/AppTranslocation/" in str(app) or str(app).startswith("/Volumes/"):
        return "Move the app to the Applications folder first, then open it from there."
    try:
        with tempfile.TemporaryFile(dir=app.parent):
            return ""
    except OSError:
        return "This copy is in a protected folder, so it cannot replace itself."


def _open(url: str):
    import certifi
    request = urllib.request.Request(url, headers={"User-Agent": "AAT-Gimbal-Calibration"})
    return urllib.request.urlopen(request, timeout=30, context=ssl.create_default_context(cafile=certifi.where()))


def download(url: str, size: int, sha256: str, target: Path, progress: Callable[[int, int], None],
             cancel: threading.Event, open_url: Callable = _open) -> None:
    """Fetch ``url`` into ``target``. Leaves no file behind unless it is genuine."""
    digest, received = hashlib.sha256(), 0
    try:
        with open_url(url) as source, open(target, "wb") as out:
            while chunk := source.read(CHUNK):
                if cancel.is_set():
                    raise Cancelled()
                received += len(chunk)
                if received > size:
                    break
                digest.update(chunk)
                out.write(chunk)
                progress(received, size)
        if received != size or digest.hexdigest() != sha256:
            raise UpdateError("The download did not arrive intact, so it was not installed. Try again.")
    except OSError as exc:
        target.unlink(missing_ok=True)
        raise UpdateError("The download was interrupted. Check the internet connection and try again.") from exc
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _swap(new: Path, app: Path) -> None:
    """Put ``new`` where ``app`` is, or leave everything as it was."""
    old = app.with_name(app.name + OLD_SUFFIX)
    remove_old(app)
    if old.exists():  # still held open by a copy that is running
        old = app.with_name(f"{app.name}.{int(time.time())}{OLD_SUFFIX}")
    try:
        os.rename(app, old)  # allowed on Windows even while it runs
    except OSError as exc:
        raise UpdateError(f"The system did not allow the app to be replaced. ({exc})") from exc
    try:
        os.rename(new, app)
    except OSError as exc:
        os.rename(old, app)
        raise UpdateError(f"The new version could not be put in place. ({exc})") from exc


def _run(*command: str) -> None:
    result = subprocess.run(command, capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise UpdateError(f"{Path(command[0]).name} failed: {result.stderr.strip()[-300:]}")


def install(package: Path, app: Path) -> None:
    """Replace ``app`` with the one in ``package`` (an .exe or a .dmg)."""
    try:
        if app.suffix != ".app":
            staged = app.with_name(f".{app.name}.new")
            shutil.copyfile(package, staged)
            try:
                _swap(staged, app)
            finally:
                staged.unlink(missing_ok=True)
            return
        with tempfile.TemporaryDirectory(prefix="aat-update-") as folder:
            mount = Path(folder) / "image"
            mount.mkdir()
            staged = Path(tempfile.mkdtemp(prefix=".aat-update-", dir=app.parent))
            _run("/usr/bin/hdiutil", "attach", str(package), "-nobrowse", "-readonly", "-noautoopen",
                 "-mountpoint", str(mount))
            try:
                found = [p for p in mount.glob("*.app") if p.is_dir()]
                if len(found) != 1:
                    raise UpdateError("The download does not contain the app.")
                _run("/usr/bin/ditto", str(found[0]), str(staged / app.name))
                _run("/usr/bin/codesign", "--verify", "--deep", str(staged / app.name))
                _swap(staged / app.name, app)
            finally:
                subprocess.run(["/usr/bin/hdiutil", "detach", str(mount), "-force"], capture_output=True)
                shutil.rmtree(staged, ignore_errors=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdateError(f"The update could not be installed. ({exc})") from exc


def relaunch(app: Path, *arguments: str) -> None:
    """Start the new copy. The caller quits right after."""
    if app.suffix == ".app":
        subprocess.Popen(["/usr/bin/open", "-n", str(app), *(("--args", *arguments) if arguments else ())])
        return
    # Without this, the new one-file program would reuse this one's unpacked files
    environment = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    subprocess.Popen([str(app), *arguments], env=environment, cwd=app.parent, creationflags=flags, close_fds=True)


def remove_old(app: Path | None, attempts: int = 1) -> None:
    """Delete what an earlier update left. It may still be shutting down."""
    if app is None:
        return
    for attempt in range(attempts):
        left = [p for p in app.parent.glob(f"{app.name}*{OLD_SUFFIX}")]
        if not left:
            return
        if attempt:
            time.sleep(2)
        for path in left:
            if path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
            else:
                try:
                    path.unlink()
                except OSError:
                    pass
