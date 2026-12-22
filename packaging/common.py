# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings shared by both PyInstaller spec files."""
import re
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.search(r'__version__ = "([^"]+)"',
                    (ROOT / "src/aat_gimbal/version.py").read_text(encoding="utf-8")).group(1)

# libusb_package carries the native libusb that USB bulk mode needs
_datas, _binaries, _hidden = collect_all("libusb_package")

ANALYSIS = dict(
    pathex=[str(ROOT / "src")],
    binaries=_binaries,
    datas=_datas + [(str(ROOT / "assets" / name), "assets") for name in ("icon.png", "icon-small.png", "check.png", "chevron.png")]
    + [(str(ROOT / name), ".") for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")]
    + [(str(ROOT / "assets" / "splash"), "assets/splash")],
    hiddenimports=_hidden + ["usb.backend.libusb0", "usb.backend.libusb1", "serial.tools.list_ports"],
    excludes=["tkinter", "PIL", "pytest", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick"],
)
