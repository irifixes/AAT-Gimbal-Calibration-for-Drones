# SPDX-License-Identifier: GPL-3.0-or-later
"""Entry point for running from source and for PyInstaller."""
import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from aat_gimbal.app import main

if __name__ == "__main__":
    sys.exit(main())
