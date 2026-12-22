# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Small reusable widgets."""
from __future__ import annotations

from PySide6.QtCore import QModelIndex, QSignalBlocker, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QComboBox, QCompleter, QFrame, QLabel, QPushButton, QVBoxLayout

from ..core.diagnostics import Issue
from ..core.models import MODELS, DroneModel
from .theme import STATUS, border

SEARCH_ROLE = Qt.ItemDataRole.UserRole + 1


def label(text: str = "", name: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


class Card(QFrame):
    def __init__(self, title: str) -> None:
        super().__init__()
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(9)
        self.body.addWidget(label(title, "cardTitle"))


class Badge(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.set("idle", "Not connected")

    def set(self, kind: str, text: str) -> None:
        colour, background = STATUS[kind]
        self.setText(f"●  {text}")
        self.setStyleSheet(f"color: {colour}; background: {background}; border-radius: 13px;"
                           "padding: 5px 13px; font-weight: 600;")


class IssueCard(QFrame):
    """An explanation with numbered fixes and, sometimes, a download link."""

    def __init__(self, issue: Issue) -> None:
        super().__init__()
        self.issue = issue
        colour, background = STATUS[issue.severity]
        self.setObjectName("issue")
        self.setStyleSheet(f"QFrame#issue {{ background: {background}; border: 1px solid {border(colour)};"
                           "border-radius: 8px; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)
        title = label(issue.title, wrap=True)
        title.setStyleSheet(f"color: {colour}; font-weight: 600; font-size: 14px;")
        layout.addWidget(title)
        layout.addWidget(label(issue.explanation, wrap=True))
        for number, step in enumerate(issue.steps, 1):
            text = f"{number}.  {step}" if len(issue.steps) > 1 else step
            layout.addWidget(label(text, wrap=True))
        if issue.link:
            text, url = issue.link
            button = QPushButton(text)
            button.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
            layout.addSpacing(2)
            layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)


class _AliasCompleter(QCompleter):
    """Matches on aliases too, but fills in the visible name."""

    def pathFromIndex(self, index: QModelIndex) -> str:
        return index.data(Qt.ItemDataRole.DisplayRole)


class ModelPicker(QComboBox):
    """Searchable drone list. Starts empty, so a model is always a choice."""
    model_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(14)
        items = QStandardItemModel(self)
        for model in MODELS:
            item = QStandardItem(model.label)
            item.setData(model, Qt.ItemDataRole.UserRole)
            item.setData(model.search_text, SEARCH_ROLE)
            items.appendRow(item)
        self.setModel(items)
        completer = _AliasCompleter(items, self)
        completer.setCompletionRole(SEARCH_ROLE)
        completer.setFilterMode(Qt.MatchFlag.MatchContains)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        completer.setMaxVisibleItems(12)
        self.setCompleter(completer)
        completer.activated[str].connect(self._pick_text)
        self.setCurrentIndex(-1)
        self.lineEdit().setPlaceholderText("Search by name or code, e.g. Mini 2 or WM160")
        self.lineEdit().editingFinished.connect(self.settle)
        self.currentIndexChanged.connect(lambda _: self.model_changed.emit(self.selected()))

    def selected(self) -> DroneModel | None:
        return self.itemData(self.currentIndex()) if self.currentIndex() >= 0 else None

    def select(self, model: DroneModel) -> None:
        self.setCurrentIndex(MODELS.index(model))

    def _pick_text(self, text: str) -> None:
        index = self.findText(text)
        if index >= 0:
            self.setCurrentIndex(index)

    def settle(self) -> None:
        """Half-typed text must never look like a selection."""
        text = self.currentText().strip().lower()
        exact = [i for i, m in enumerate(MODELS)
                 if text in (m.label.lower(), m.code.lower(), m.name.lower(), *(a.lower() for a in m.aliases))]
        if exact:
            self.setCurrentIndex(exact[0])
        with QSignalBlocker(self):
            selected = self.selected()
            self.setEditText(selected.label if selected else "")

