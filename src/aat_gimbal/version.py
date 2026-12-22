# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Version and release source.

The release workflow rewrites both values through ``scripts/stamp_build.py``,
using the pushed tag and the repository it runs in.
"""

__version__ = "1.2.0"

# "<owner>/<repo>" that the in-app update check looks at.
GITHUB_REPOSITORY = "irifixes/AAT-Gimbal-Calibration-for-Drones"
