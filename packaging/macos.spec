# -*- mode: python -*-
# Builds "dist/AAT Gimbal Calibration.app" for the Mac's own processor type.
import sys
sys.path.insert(0, SPECPATH)
from common import ANALYSIS, ROOT, VERSION

NAME = "AAT Gimbal Calibration"
a = Analysis([str(ROOT / "run_app.py")], **ANALYSIS)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=NAME, console=False, upx=False)
app = BUNDLE(
    COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False),
    name=f"{NAME}.app",
    icon=str(ROOT / "assets" / "icon.icns"),
    bundle_identifier="com.aatallabouttech.gimbal-calibration",
    version=VERSION,
    info_plist={
        "CFBundleShortVersionString": VERSION,
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
        "NSHumanReadableCopyright": "Copyright 2026 AAT All About Tech. GPL-3.0-or-later.",
    },
)
