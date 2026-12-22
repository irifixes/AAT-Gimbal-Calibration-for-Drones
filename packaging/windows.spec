# -*- mode: python -*-
# Builds dist/AAT-Gimbal-Calibration-Windows.exe (one file, no console).
import sys
sys.path.insert(0, SPECPATH)
from common import ANALYSIS, ROOT

a = Analysis([str(ROOT / "run_app.py")], **ANALYSIS)
exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas,
    name="AAT-Gimbal-Calibration-Windows",
    icon=str(ROOT / "assets" / "icon.ico"),
    console=False,
    upx=False,
)
