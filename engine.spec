# -*- mode: python -*-
# pip install -r requirements.txt pyinstaller && pyinstaller engine.spec
# Builds dist/aat-gimbal-engine (.exe on Windows): one file, no installation.
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH)
datas, binaries, hidden = collect_all("libusb_package")  # carries the native libusb
a = Analysis(
    [str(ROOT / "src" / "aat_gimbal_engine" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=datas + [(str(ROOT / name), ".") for name in ("LICENSE", "THIRD_PARTY_NOTICES.md")],
    binaries=binaries,
    hiddenimports=hidden + ["usb.backend.libusb0", "usb.backend.libusb1", "serial.tools.list_ports"],
    excludes=["tkinter"],
)
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="aat-gimbal-engine", console=True, upx=False)
