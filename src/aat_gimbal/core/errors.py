# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Errors carry a code that matches an entry in ``diagnostics.ISSUES``."""


class CalibrationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Cancelled(Exception):
    """The user pressed Stop."""
