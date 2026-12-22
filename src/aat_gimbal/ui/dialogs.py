# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""The guided, step-by-step dialogs."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from ..core.calibration import Outcome, Step, plan_for, steps_for
from ..core.diagnostics import ISSUES
from ..core.identify import Identity
from ..core.models import DroneModel, Method
from ..core.updates import UpdateResult
from .theme import STATUS
from .widgets import Card, ModelPicker, label
from .workers import UpdateWorker

STEP_TITLES = {Step.JOINT_COARSE: "Step 1: Joint Coarse", Step.LINEAR_HALL: "Step 2: Linear Hall"}
STEP_SHORT = {
    Step.JOINT_COARSE: "Finds the gimbal's end stops and its straight-ahead center.",
    Step.LINEAR_HALL: "Teaches the position sensors. Always run it after Step 1.",
}


def describe(step: Step, model: DroneModel | None) -> str:
    """What a step does and what the technician will see."""
    if model is not None and model.method is Method.LEGACY:
        return ("The gimbal holds still for a moment, then swings its yaw arm to both ends and tilts a "
                "little. Two beeps mark the end. It takes about 15 seconds.")
    if step is Step.JOINT_COARSE:
        return ("The gimbal swings to the end of its travel, then finds its center. Use it after fitting or "
                "repairing a gimbal, or when the camera sits crooked. It takes about 15 seconds.")
    seconds = plan_for(model, step).expected if model and model.has_linear_hall else 30
    return ("The gimbal moves slowly through every position, several times, so its Hall sensors know "
            f"exactly where the camera points. Run it after every Step 1. It takes about {seconds:.0f} seconds.")


def _headline(text: str, kind: str):
    title = label(text, "phase", wrap=True)
    title.setStyleSheet(f"color: {STATUS[kind][0]};")
    return title


def _step_card(step: Step, model: DroneModel | None) -> Card:
    card = Card(STEP_TITLES[step])
    card.body.addWidget(label(describe(step, model), wrap=True))
    return card


class _Dialog(QDialog):
    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(540)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(24, 22, 24, 20)
        self.body.setSpacing(12)

    def buttons(self, *widgets: QPushButton) -> None:
        row = QHBoxLayout()
        row.addStretch()
        for widget in widgets:
            row.addWidget(widget)
        self.body.addSpacing(4)
        self.body.addLayout(row)
        widgets[-1].setDefault(True)
        widgets[-1].setFocus()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self.fit()

    def fit(self) -> None:
        """Make room for wrapped text, which Qt does not do by itself."""
        self.body.activate()
        height = self.body.totalHeightForWidth(self.width())
        self.setMinimumHeight(height)
        self.resize(self.width(), height)


class ConnectDialog(_Dialog):
    """Pops up when a drone is connected. Start begins Step 1."""
    start = Signal(object)
    retry = Signal()

    def __init__(self, parent: QWidget, *, port: str, demo: bool, bulk: bool, waiting: bool,
                 model: DroneModel | None, identifying: bool) -> None:
        super().__init__(parent, "Demo" if demo else "Drone connection")
        self.port, self._bulk, self._demo, self._busy = port, bulk, demo, identifying
        if demo:
            head, kind = "Demo: no drone needed", "info"
        elif waiting:
            head, kind = "Get ready to power the drone on", "info"
        else:
            head, kind = "DJI drone connected", "ok"
        self.body.addWidget(_headline(head, kind))
        self.status = label("", "muted", wrap=True)
        self.body.addWidget(self.status)
        self.picker = ModelPicker()
        self.picker.setAccessibleName("Drone model")
        self.body.addWidget(self.picker)
        self._cards = QVBoxLayout()
        self._cards.setSpacing(10)
        self.body.addLayout(self._cards)
        checks = ["Propellers and gimbal cover are off.", "The drone is level and the gimbal can turn freely.",
                  "Nobody touches the gimbal or the cable while it moves."]
        if waiting:
            checks.append("The drone is off now. Power it on after you press Start.")
        if not demo:
            self.body.addWidget(label("Before you start", "cardTitle"))
            self.body.addWidget(label("\n".join(f"•  {c}" for c in checks), wrap=True))
            self.body.addWidget(label("This is live: it changes the calibration stored in the drone.", wrap=True))
        self.retry_button = QPushButton("Try Again")
        self.retry_button.clicked.connect(self.retry)
        later = QPushButton("Not Now")
        later.clicked.connect(self.reject)
        self.start_button = QPushButton("Start Step 1")
        self.start_button.setObjectName("primary")
        self.start_button.clicked.connect(self._start)
        self.buttons(self.retry_button, later, self.start_button)

        self.picker.model_changed.connect(self._refresh)
        if model is not None:
            self._select(model)
        where = "USB bulk" if bulk else port
        if demo:
            self._text = "This plays the whole calibration on a pretend drone. Choose any model."
        elif identifying:
            self._text = f"Connected on {where}. Asking the drone which model it is…"
        elif waiting:
            self._text = "Check the model. The app catches the drone as soon as it starts up."
        elif bulk:
            self._text = ("A DJI device is on USB without a serial port. Air 3 always works this way, and "
                          "Mavic 3 can. Choose the model.")
        else:
            self._text = f"Connected on {where}. Check the model before you start."
        self.retry_button.hide()
        self._refresh()

    def _select(self, model: DroneModel) -> None:
        self.picker.select(model)

    def set_busy(self) -> None:
        self._busy = True
        self._text = f"Connected on {self.port}. Asking the drone which model it is…"
        self.retry_button.hide()
        self._refresh()

    def set_identity(self, identity: Identity) -> None:
        self._busy = False
        self.retry_button.setVisible(bool(identity.error))
        if identity.error:
            issue = ISSUES[identity.error]
            self._text = f"{issue.title}. {issue.steps[0]}"
        elif identity.model is not None:
            self._select(identity.model)
            self._text = f"The drone reports {identity.reported}, so the model is filled in for you."
        elif identity.reported:
            self.picker.setCurrentIndex(-1)
            self._text = (f"The drone reports {identity.reported}, which is not in the supported list. "
                          "Calibrating it with another model's code is at your own risk.")
        else:
            self._text = "Connected, but the drone did not say which model it is. Choose it from the list."
        self._refresh()

    def _refresh(self, *_: object) -> None:
        model = self.picker.selected()
        text = self._text
        possible = model is not None and model.can_calibrate
        if model is not None and not model.can_calibrate:
            text = model.note
        elif possible and self._bulk and not self._demo and not model.bulk_option:
            possible = False
            text = (f"{model.name} needs a serial port, and none is there. Power the drone off and on. On "
                    "Windows, also check the USB driver.")
        self.status.setText(text)
        self.start_button.setEnabled(possible and not self._busy)
        while self._cards.count():
            widget = self._cards.takeAt(0).widget()
            widget.hide()
            widget.deleteLater()
        for step in steps_for(model) if model else tuple(Step):
            self._cards.addWidget(_step_card(step, model))
        if self.isVisible():
            self.setMinimumHeight(0)
            QTimer.singleShot(0, self, self.fit)

    def _start(self) -> None:
        self.picker.settle()
        model = self.picker.selected()
        if model is not None and self.start_button.isEnabled():
            self.start.emit(model)
            self.accept()


class NextStepDialog(_Dialog):
    """Shown between Step 1 and Step 2."""
    again = Signal()
    proceed = Signal()

    def __init__(self, parent: QWidget, model: DroneModel, confirmed: bool) -> None:
        super().__init__(parent, "Step 1 finished")
        self.body.addWidget(_headline("Step 1 is done" if confirmed else "Did the gimbal move?",
                                      "ok" if confirmed else "warning"))
        self.body.addWidget(label(
            "The gimbal confirmed that it finished. Leave the drone connected." if confirmed else
            "Step 1 has ended, but the gimbal did not send its “finished” report. That is common. If it swung "
            "through its range, continue. If it stayed still, power the drone off and on, then repeat Step 1.",
            wrap=True))
        self.body.addWidget(_step_card(Step.LINEAR_HALL, model))
        stop = QPushButton("Stop Here")
        stop.clicked.connect(self.reject)
        repeat = QPushButton("Repeat Step 1")
        repeat.clicked.connect(lambda: (self.accept(), self.again.emit()))
        self.next_button = QPushButton("Start Step 2" if confirmed else "It Moved, Start Step 2")
        self.next_button.setObjectName("primary")
        self.next_button.clicked.connect(lambda: (self.accept(), self.proceed.emit()))
        self.buttons(stop, repeat, self.next_button)


class DoneDialog(_Dialog):
    def __init__(self, parent: QWidget, outcomes: list[Outcome], demo: bool) -> None:
        super().__init__(parent, "Calibration finished")
        confirmed = all(o is Outcome.CONFIRMED for o in outcomes)
        if demo:
            head = "Demo finished"
        else:
            head = "Calibration complete" if confirmed else "Finished, not confirmed by the gimbal"
        self.body.addWidget(_headline(head, "ok" if confirmed else "warning"))
        if demo:
            self.body.addWidget(label("No drone was changed. Switch to Live to calibrate a real one.", wrap=True))
        else:
            if not confirmed:
                self.body.addWidget(label("The gimbal did not report the end of every step. If it moved, carry on "
                                          "below. If it did not, power-cycle the drone and start again.", wrap=True))
            self.body.addWidget(label("Finish in the DJI app", "cardTitle"))
            self.body.addWidget(label(
                "1.  Unplug the USB cable and restart the drone on a level surface.\n"
                "2.  Open DJI Fly or DJI GO 4 and connect.\n"
                "3.  Run Auto Calibration for the gimbal in the settings.\n"
                "4.  Check that the camera sits level and tilts smoothly.", wrap=True))
        close = QPushButton("Done")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        self.buttons(close)


class UpdateDialog(_Dialog):
    """Offers a new version, installs it and asks for a restart."""
    restart = Signal()

    def __init__(self, parent: QWidget, update: UpdateResult, app: Path | None, obstacle: str) -> None:
        super().__init__(parent, "Update available")
        self._update, self._app, self._worker = update, app, None
        self.head = _headline(f"Version {update.version.lstrip('v')} is available", "ok")
        self.body.addWidget(self.head)
        self.automatic = bool(update.asset_url) and not obstacle
        self.text = label(
            f"{update.message} The app downloads it, installs it and opens again. It takes about a minute."
            if self.automatic else f"{update.message} {obstacle}".strip(), wrap=True)
        self.body.addWidget(self.text)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        self.body.addWidget(self.bar)
        self.page = QPushButton("Open Download Page")
        self.page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(update.url)))
        self.page.setVisible(not self.automatic)
        self.later = QPushButton("Later")
        self.later.clicked.connect(self.reject)
        self.go = QPushButton("Update Now")
        self.go.setObjectName("primary")
        self.go.clicked.connect(self._begin)
        self.go.setVisible(self.automatic)
        self.buttons(self.page, self.later, self.go)

    def _begin(self) -> None:
        self.head.setText("Downloading the update")
        self.text.setText("Keep the app open.")
        self.go.hide()
        self.page.hide()
        self.later.setText("Cancel")
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.show()
        self._worker = UpdateWorker(self._update, self._app, self)
        self._worker.progress.connect(self._progress)
        self._worker.installing.connect(self._installing)
        self._worker.installed.connect(self._installed)
        self._worker.failed.connect(self._failed)
        self._worker.start()

    def _progress(self, done: int, total: int) -> None:
        self.bar.setValue(int(1000 * done / total))
        self.text.setText(f"{done / 1e6:.0f} of {total / 1e6:.0f} MB")

    def _installing(self) -> None:
        self.head.setText("Installing")
        self.text.setText("Almost done. The app opens again by itself.")
        self.bar.setRange(0, 0)
        self.later.setEnabled(False)

    def _installed(self) -> None:
        self._worker.wait()
        self._worker = None
        self.restart.emit()

    def _failed(self, message: str) -> None:
        self._worker.wait()
        self._worker = None
        if not message:
            super().reject()
            return
        self.head.setText("The update was not installed")
        self.head.setStyleSheet(f"color: {STATUS['error'][0]};")
        self.text.setText(f"{message} Your current version still works.")
        self.bar.hide()
        self.page.show()
        self.go.setText("Try Again")
        self.go.show()
        self.later.setText("Later")
        self.later.setEnabled(True)
        QTimer.singleShot(0, self, self.fit)

    def reject(self) -> None:
        """Later, Esc or the close button: cancels a download, but never an installation."""
        if self._worker is None:
            super().reject()
        elif self.later.isEnabled():
            self._worker.cancel.set()
            self.later.setEnabled(False)
