# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Colours and the application style sheet."""
from __future__ import annotations

import sys

BG = "#101418"
PANEL = "#181e24"
FIELD = "#0c1013"
LINE = "#2b343d"
TEXT = "#e8edf1"
MUTED = "#9aa7b3"
ACCENT = "#3d7eff"

STATUS = {  # foreground, background
    "idle": ("#b3bec8", "#242c34"),
    "info": ("#86b7ff", "#15273f"),
    "busy": ("#86b7ff", "#15273f"),
    "ok": ("#5fd693", "#12301f"),
    "warning": ("#f3bd4f", "#352810"),
    "error": ("#ff8b80", "#3b1917"),
}

LOG_COLOURS = {"info": TEXT, "ok": "#5fd693", "warn": "#f3bd4f", "error": "#ff8b80",
               "tx": "#86b7ff", "rx": "#b9a4ff", "note": MUTED}

MONO = {"win32": "Consolas", "darwin": "Menlo"}.get(sys.platform, "DejaVu Sans Mono")

def border(colour: str) -> str:
    """A faint version of a status colour, for outlines."""
    red, green, blue = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({red}, {green}, {blue}, 80)"


STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-size: 13px; }}
QLabel, QCheckBox {{ background: transparent; }}
QFrame#card {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; }}
QLabel#title {{ font-size: 18px; font-weight: 600; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#phase {{ font-size: 20px; font-weight: 600; }}
QLabel#timer {{ font-size: 30px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}

QComboBox, QLineEdit {{ background: {FIELD}; border: 1px solid {LINE}; border-radius: 6px;
    padding: 7px 10px; min-height: 18px; selection-background-color: {ACCENT}; }}
QComboBox:focus, QLineEdit:focus {{ border-color: {ACCENT}; }}
QComboBox:disabled, QLineEdit:disabled {{ color: #66727d; }}
QComboBox::drop-down {{ border: none; width: 30px; }}
QComboBox::down-arrow {{ image: url(@ASSETS@/chevron.png); width: 12px; height: 12px; }}
QAbstractItemView {{ background: {PANEL}; border: 1px solid {LINE}; outline: none;
    selection-background-color: {ACCENT}; selection-color: white; }}

QPushButton {{ background: #232c35; border: 1px solid #35414c; border-radius: 6px; padding: 8px 14px; }}
QPushButton:hover {{ background: #2c3742; }}
QPushButton:pressed {{ background: #1d252d; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #66727d; background: #1a2027; border-color: #252d35; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white;
    font-size: 14px; font-weight: 600; padding: 12px; }}
QPushButton#primary:hover {{ background: #5a92ff; }}
QPushButton#primary:focus {{ border-color: white; }}
QPushButton#primary:disabled {{ background: #1f2b40; border-color: #1f2b40; color: #7486a5; }}
QPushButton#mode {{ padding: 9px; font-weight: 600; color: {MUTED}; }}
QPushButton#mode:checked {{ background: #12301f; border-color: #2f7a4f; color: #5fd693; }}
QPushButton#modeDemo {{ padding: 9px; font-weight: 600; color: {MUTED}; }}
QPushButton#modeDemo:checked {{ background: #15273f; border-color: #2f5c9c; color: #86b7ff; }}
QPushButton#stop {{ background: #3b1917; border-color: #7a332d; color: #ffb1a9; font-weight: 600; }}
QPushButton#stop:hover {{ background: #4c211e; }}
QPushButton#stop:disabled {{ background: #1a2027; border-color: #252d35; color: #66727d; }}

QCheckBox {{ spacing: 9px; }}
QCheckBox:disabled {{ color: #66727d; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid #566472; border-radius: 4px; background: {FIELD}; }}
QCheckBox::indicator:hover, QCheckBox::indicator:focus {{ border-color: {ACCENT}; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; image: url(@ASSETS@/check.png); }}
QCheckBox::indicator:disabled {{ border-color: #333d46; }}
QCheckBox::indicator:checked:disabled {{ background: #2d4470; border-color: #2d4470; }}

QProgressBar {{ background: {FIELD}; border: none; border-radius: 5px; min-height: 10px; max-height: 10px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 5px; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {LINE}; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 9px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom-color: {ACCENT}; }}
QTabBar::tab:hover {{ color: {TEXT}; }}
QPlainTextEdit, QTextBrowser {{ background: {FIELD}; border: 1px solid {LINE}; border-radius: 6px; padding: 8px; }}
QScrollArea {{ border: none; }}
QScrollBar:vertical {{ background: transparent; width: 11px; }}
QScrollBar::handle:vertical {{ background: #38444f; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QToolTip {{ background: {PANEL}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px; }}
"""
