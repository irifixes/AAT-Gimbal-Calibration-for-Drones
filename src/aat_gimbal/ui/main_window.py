# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""The main window."""
from __future__ import annotations

import platform
import sys
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QHBoxLayout, QLineEdit, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QTabWidget, QTextBrowser,
    QVBoxLayout, QWidget)

from .. import version
from ..core import ports, updates
from ..core.identify import Identity, identify
from ..core.calibration import (
    PAUSE_BETWEEN_STEPS, STARTUP_SETTLE, CalibrationEngine, Event, Outcome, Step, plan_for, steps_for)
from ..core.diagnostics import DJI_ASSISTANT_URL, ISSUES, lookup
from ..core.models import DroneModel, Method
from ..core.simulator import SCENARIOS, SimulatedTransport, simulated_boot_wait
from ..core.transport import BulkTransport, SerialTransport, find_dji_usb_devices
from .dialogs import STEP_SHORT, ConnectDialog, DoneDialog, NextStepDialog
from .guide import GUIDE_HTML
from .theme import LOG_COLOURS, MONO, STATUS, border
from .widgets import Badge, Card, IssueCard, ModelPicker, label
from .workers import CalibrationWorker, Task

SCAN_INTERVAL_MS = 2500
DRIVER_CHECK_EVERY = 15.0
STEP_NAMES = {Step.JOINT_COARSE: "Step 1: Joint Coarse", Step.LINEAR_HALL: "Step 2: Linear Hall"}
LOG_MARKS = {"tx": "→", "rx": "←", "ok": "✓", "warn": "!", "error": "✕"}


class MainWindow(QMainWindow):
    drone_connected = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"AAT Gimbal Calibration for Drones {version.__version__}")
        self.resize(1220, 820)
        self.setMinimumSize(960, 640)

        self._worker: CalibrationWorker | None = None
        self._steps: tuple[Step, ...] = ()
        self._base = 0.0
        self._total = 1.0
        self._in_step = False
        self._result_shown = False
        self._ports: list[ports.PortInfo] = []
        self._bulk_present = False
        self._env_issues: list[str] = []
        self._run_issues: list[str] = []
        self._last_driver_check = -DRIVER_CHECK_EVERY
        self._driver_missing = False
        self._scanned_once = False
        self._quiet_scan = False              # do not announce ports found by the next scan
        self._announced_bulk = False
        self._appeared: dict[str, float] = {}  # when each port was plugged in
        self._identifying = ""                 # the port being asked for its model
        self._dialog = None
        self._guided = False
        self._outcomes: dict[Step, Outcome] = {}

        root = QWidget()
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 18)
        outer.setSpacing(14)
        outer.addLayout(self._build_header())
        columns = QHBoxLayout()
        columns.setSpacing(16)
        columns.addWidget(self._build_controls())
        columns.addLayout(self._build_output(), 1)
        outer.addLayout(columns, 1)

        self._scan_task = Task(self._scan, self._scanned, self)
        self._update_task = Task(
            lambda: updates.check_for_update(version.__version__, version.GITHUB_REPOSITORY),
            self._update_checked, self)
        self._startup_update_task = Task(
            lambda: updates.check_for_update(version.__version__, version.GITHUB_REPOSITORY),
            self._announce_update, self)
        self._identify_task = Task(lambda: identify(self._identifying), self._identified, self)
        self._timer = QTimer(self)
        self._timer.setInterval(SCAN_INTERVAL_MS)
        self._timer.timeout.connect(self._scan_task.start)

        self._model_changed(None)
        self._render_issues()
        self._log("Ready. Connect a DJI drone by USB and power it on.", "note")
        self.picker.setFocus()

    def start_scanning(self) -> None:
        self._scan_task.start()
        self._timer.start()
        self._startup_update_task.start()

    # -- layout ------------------------------------------------------------

    def _build_header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(label("AAT Gimbal Calibration for Drones", "title"))
        row.addWidget(label(f"v{version.__version__}", "muted"))
        row.addStretch()
        self.badge = Badge()
        row.addWidget(self.badge)
        guide = QPushButton("Quick Guide")
        guide.clicked.connect(lambda: self.tabs.setCurrentWidget(self.guide))
        row.addWidget(guide)
        self.update_button = QPushButton("Check for Updates")
        self.update_button.clicked.connect(self._check_updates)
        row.addWidget(self.update_button)
        return row

    def _build_controls(self) -> QWidget:
        inner = QWidget()
        column = QVBoxLayout(inner)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)

        mode = Card("Mode")
        row = QHBoxLayout()
        self.live = QPushButton("Live")
        self.live.setObjectName("mode")
        self.simulate = QPushButton("Demo")
        self.simulate.setObjectName("modeDemo")
        group = QButtonGroup(self)
        for button in (self.live, self.simulate):
            button.setCheckable(True)
            group.addButton(button)
            row.addWidget(button)
        self.live.setChecked(True)
        self.simulate.toggled.connect(self._connection_changed)
        mode.body.addLayout(row)
        self.mode_note = label("", "muted", wrap=True)
        mode.body.addWidget(self.mode_note)
        self.scenario = QComboBox()
        self.scenario.setAccessibleName("What to simulate")
        for key, text in SCENARIOS.items():
            self.scenario.addItem(text, key)
        mode.body.addWidget(self.scenario)
        column.addWidget(mode)

        drone = Card("Drone")
        self.picker = ModelPicker()
        self.picker.setAccessibleName("Drone model")
        self.picker.model_changed.connect(self._model_changed)
        self.model_note = label("", "muted", wrap=True)
        drone.body.addWidget(self.picker)
        drone.body.addWidget(self.model_note)
        column.addWidget(drone)

        connection = Card("Connection")
        self.link_type = QComboBox()
        self.link_type.setAccessibleName("Connection type")
        self.link_type.addItem("USB serial (COM port)", False)
        self.link_type.addItem("USB bulk (no COM port)", True)
        self.link_type.currentIndexChanged.connect(self._connection_changed)
        connection.body.addWidget(self.link_type)
        row = QHBoxLayout()
        self.port_box = QComboBox()
        self.port_box.setAccessibleName("Serial port")
        self.port_box.setEditable(True)
        self.port_box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.port_box.setMinimumContentsLength(12)
        self.port_box.lineEdit().setPlaceholderText("No serial ports found")
        self.port_box.currentTextChanged.connect(self._connection_changed)
        self.refresh_button = QPushButton("Refresh Ports")
        self.refresh_button.clicked.connect(self._refresh)
        row.addWidget(self.port_box, 1)
        row.addWidget(self.refresh_button)
        connection.body.addLayout(row)
        self.auto_wait = QCheckBox("Auto-Wait for Boot")
        self.auto_wait.setToolTip("Start first, then power the drone on. The app catches its port as it appears.")
        self.auto_wait.toggled.connect(self._connection_changed)
        connection.body.addWidget(self.auto_wait)
        self.connection_note = label("", "muted", wrap=True)
        connection.body.addWidget(self.connection_note)
        self.driver_note = label("", "muted", wrap=True)
        connection.body.addWidget(self.driver_note)
        self.driver_button = QPushButton("Get the USB Driver")
        self.driver_button.clicked.connect(self._get_driver)
        connection.body.addWidget(self.driver_button)
        column.addWidget(connection)

        calibration = Card("Calibration")
        self.guided_button = QPushButton("Start Step by Step")
        self.guided_button.setObjectName("primary")
        self.guided_button.clicked.connect(lambda: self._open_connect_dialog())
        calibration.body.addWidget(self.guided_button)
        self.full_button = QPushButton("Run Both Steps Automatically")
        self.full_button.clicked.connect(lambda: self._start(steps_for(self.picker.selected())))
        calibration.body.addWidget(self.full_button)
        self.full_note = label("", "muted", wrap=True)
        calibration.body.addWidget(self.full_note)
        self.step_buttons = {}
        for step, text in ((Step.JOINT_COARSE, "Step 1: Run Joint Coarse Calibration"),
                           (Step.LINEAR_HALL, "Step 2: Run Linear Hall Calibration")):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, s=step: self._start((s,)))
            self.step_buttons[step] = button
            calibration.body.addWidget(button)
            calibration.body.addWidget(label(STEP_SHORT[step], "muted", wrap=True))
        column.addWidget(calibration)
        column.addStretch()

        scroll = QScrollArea()
        scroll.setWidget(inner)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedWidth(400)
        return scroll

    def _build_output(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(12)

        panel = QFrame()
        panel.setObjectName("card")
        body = QVBoxLayout(panel)
        body.setContentsMargins(20, 16, 20, 18)
        body.setSpacing(10)
        top = QHBoxLayout()
        self.phase = label("Choose a drone model", "phase", wrap=True)
        self.timer_label = label("", "timer")
        self.timer_label.setAccessibleName("Time left")
        top.addWidget(self.phase, 1)
        top.addWidget(self.timer_label)
        # Up here so that it is always in view while the gimbal moves
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("stop")
        self.stop_button.setMinimumWidth(110)
        self.stop_button.clicked.connect(self._stop)
        top.addSpacing(10)
        top.addWidget(self.stop_button)
        body.addLayout(top)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        body.addWidget(self.bar)
        bottom = QHBoxLayout()
        self.step_labels = {step: label(name) for step, name in STEP_NAMES.items()}
        for widget in self.step_labels.values():
            bottom.addWidget(widget)
            bottom.addSpacing(16)
        bottom.addStretch()
        body.addLayout(bottom)
        self.hint = QPushButton()
        self.hint.clicked.connect(lambda: self.tabs.setCurrentWidget(self.trouble))
        body.addWidget(self.hint, alignment=Qt.AlignmentFlag.AlignLeft)
        column.addWidget(panel)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_log(), "Live Log")
        self.tabs.addTab(self._build_troubleshooting(), "Troubleshooting")
        self.guide = QTextBrowser()
        self.guide.setHtml(GUIDE_HTML)
        self.tabs.addTab(self.guide, "Quick Guide")
        column.addWidget(self.tabs, 1)
        return column

    def _build_log(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 10, 0, 0)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(5000)
        self.log_view.setFont(QFont(MONO, 11))
        self.log_view.setStyleSheet(f"font-family: '{MONO}'; font-size: 12px;")
        layout.addWidget(self.log_view)
        row = QHBoxLayout()
        self.copy_button = QPushButton("Copy Logs")
        self.copy_button.clicked.connect(self._copy_log)
        export = QPushButton("Export Log")
        export.clicked.connect(self._export_log)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.log_view.clear)
        row.addWidget(self.copy_button)
        row.addWidget(export)
        row.addStretch()
        row.addWidget(clear)
        layout.addLayout(row)
        return page

    def _build_troubleshooting(self) -> QWidget:
        self.trouble = QWidget()
        layout = QVBoxLayout(self.trouble)
        layout.setContentsMargins(0, 10, 0, 0)
        self.lookup_box = QLineEdit()
        self.lookup_box.setAccessibleName("Look up an error")
        self.lookup_box.setClearButtonEnabled(True)
        self.lookup_box.setPlaceholderText("Paste an error message or a DJI Fly code, e.g. 40011")
        self.lookup_box.textChanged.connect(self._render_issues)
        layout.addWidget(self.lookup_box)
        holder = QWidget()
        self.issue_list = QVBoxLayout(holder)
        self.issue_list.setContentsMargins(0, 6, 6, 0)
        self.issue_list.setSpacing(10)
        scroll = QScrollArea()
        scroll.setWidget(holder)
        scroll.setWidgetResizable(True)
        layout.addWidget(scroll, 1)
        assistant = QPushButton("Get DJI Assistant 2 (Windows USB drivers)")
        assistant.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DJI_ASSISTANT_URL)))
        layout.addWidget(assistant, alignment=Qt.AlignmentFlag.AlignLeft)
        return self.trouble

    # -- finding the drone -------------------------------------------------

    def _use_bulk(self) -> bool:
        return bool(self.link_type.currentData())

    def _refresh(self) -> None:
        self._last_driver_check = -DRIVER_CHECK_EVERY
        self._scan_task.start()

    def _scan(self) -> dict:
        """Runs on a background thread: must not touch any widget."""
        found = ports.list_ports()
        if any(p.is_dji for p in found):
            self._driver_missing = False
        elif time.monotonic() - self._last_driver_check >= DRIVER_CHECK_EVERY:
            self._last_driver_check = time.monotonic()
            self._driver_missing = ports.driver_missing()
        bulk = False
        try:
            # Only worth asking when no DJI serial port explains the device
            bulk = (self._scan_bulk or not any(p.is_dji for p in found)) and bool(find_dji_usb_devices())
        except Exception:
            pass  # no USB library: opening the connection explains that
        return {"ports": found, "assistant": ports.assistant_running(),
                "driver": self._driver_missing, "bulk": bulk}

    _scan_bulk = False

    def _scanned(self, result: dict | None) -> None:
        if result is None or self._worker is not None:
            return
        quiet, self._quiet_scan = self._quiet_scan, False
        before = {p.device for p in self._ports}
        # Needs two scans in a row: a serial port can appear after the device
        bulk_seen_twice = result["bulk"] and self._bulk_present
        self._bulk_present = result["bulk"]
        driver_new = result["driver"] and "DRIVER_MISSING" not in self._env_issues
        issues = [code for code, on in (("ASSISTANT_RUNNING", result["assistant"]),
                                        ("DRIVER_MISSING", result["driver"])) if on]
        if issues != self._env_issues:
            self._env_issues = issues
            self._render_issues()
        if result["ports"] != self._ports:
            self._show_ports(result["ports"])
        self._refresh_state()
        self._announce(before, bulk_seen_twice, driver_new, quiet)
        self._scanned_once = True

    def _announce(self, before: set[str], bulk: bool, driver_new: bool, quiet: bool) -> None:
        """React to a drone being plugged in or pulled out."""
        now = {p.device: p for p in self._ports}
        for device in before - now.keys():
            self._appeared.pop(device, None)
            self._log(f"{device} was disconnected.", "warn")
            if isinstance(self._dialog, ConnectDialog) and self._dialog.port == device:
                self._dialog.reject()
        fresh = [p for d, p in now.items() if d not in before and p.is_dji]
        if self._scanned_once and not quiet:
            for info in fresh:
                self._appeared[info.device] = time.monotonic()
        if not self._bulk_present:
            self._announced_bulk = False
        if quiet:
            self._announced_bulk = self._bulk_present
            return
        for info in fresh:
            self._log(f"DJI drone connected on {info.device}.", "ok")
            self.drone_connected.emit()
        if self.simulate.isChecked() or self._dialog is not None:
            return
        if fresh:
            self._ask_identity(fresh[0].device)
            self._open_connect_dialog(fresh[0].device)
        elif driver_new:
            self._driver_dialog()
        elif bulk and not self._announced_bulk and not any(p.is_dji for p in self._ports):
            self._announced_bulk = True
            self._log("DJI device found on USB, without a serial port.", "ok")
            self._open_connect_dialog(bulk=True)

    def _ask_identity(self, port: str) -> None:
        if not self._identifying:
            self._identifying = port
            self._refresh_state()
            self._identify_task.start()

    def _identified(self, identity: Identity | None) -> None:
        port, self._identifying = self._identifying, ""
        identity = identity or Identity(error="UNEXPECTED")
        if identity.reported:
            self._log(f"The drone on {port} reports {identity.reported}.", "ok")
        elif identity.error:
            self._log(f"Could not ask the drone for its model: {ISSUES[identity.error].title}.", "warn")
        else:
            self._log("The drone did not say which model it is.", "note")
        if identity.model is not None and self._worker is None and not self.simulate.isChecked():
            self.picker.select(identity.model)
        if isinstance(self._dialog, ConnectDialog) and self._dialog.port == port:
            self._dialog.set_identity(identity)
        self._refresh_state()

    # -- guided calibration ------------------------------------------------

    def _show(self, dialog) -> None:
        self._dialog = dialog
        dialog.finished.connect(lambda _: self._dialog_closed(dialog))
        if self.isVisible():  # otherwise the opening animation is still playing
            dialog.open()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._dialog is not None and not self._dialog.isVisible():
            QTimer.singleShot(0, self, self._open_held_dialog)

    def _open_held_dialog(self) -> None:
        if self._dialog is not None:
            self._dialog.open()

    def _dialog_closed(self, dialog) -> None:
        if self._dialog is dialog:
            self._dialog = None
        dialog.deleteLater()

    def _open_connect_dialog(self, port: str = "", bulk: bool = False) -> None:
        if self._dialog is not None or self._worker is not None:
            return
        demo = self.simulate.isChecked()
        port, bulk = port or self._port(), bulk or self._use_bulk()
        known = any(p.device == port for p in self._ports)
        waiting = not demo and not bulk and self.auto_wait.isChecked() and not known
        dialog = ConnectDialog(self, port=port, demo=demo, bulk=bulk, waiting=waiting,
                               model=self.picker.selected(), identifying=bool(self._identifying) and not demo)
        dialog.start.connect(lambda model: self._start_guided(model, port, bulk))
        dialog.retry.connect(lambda: (dialog.set_busy(), self._ask_identity(port)))
        self._show(dialog)

    def _start_guided(self, model: DroneModel, port: str, bulk: bool) -> None:
        if self.picker.selected() is not model:
            self.picker.select(model)
        if model.bulk_option:
            self.link_type.setCurrentIndex(1 if bulk or model.bulk else 0)
        if port:
            index = self.port_box.findData(port)
            if index >= 0:
                self.port_box.setCurrentIndex(index)
        self._outcomes = {}
        self._start((Step.JOINT_COARSE,), guided=True)

    def _guided_next(self) -> None:
        """Runs once a guided step has ended and its worker is gone."""
        model = self.picker.selected()
        if Step.LINEAR_HALL not in self._outcomes and model.has_linear_hall:
            dialog = NextStepDialog(self, model, self._outcomes[Step.JOINT_COARSE] is Outcome.CONFIRMED)
            dialog.again.connect(lambda: self._start((Step.JOINT_COARSE,), guided=True))
            dialog.proceed.connect(lambda: self._start((Step.LINEAR_HALL,), guided=True))
            self._show(dialog)
        else:
            self._show(DoneDialog(self, list(self._outcomes.values()), self.simulate.isChecked()))

    # -- drivers -----------------------------------------------------------

    def _get_driver(self) -> None:
        QDesktopServices.openUrl(QUrl(DJI_ASSISTANT_URL))

    def _driver_dialog(self) -> None:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("USB driver needed")
        box.setText("Windows sees the drone, but its USB driver is missing.")
        box.setInformativeText("\n".join(
            f"{n}. {step}" for n, step in enumerate(ISSUES["DRIVER_MISSING"].steps, 1)))
        get = box.addButton("Get the USB Driver", QMessageBox.ButtonRole.AcceptRole)
        get.clicked.connect(self._get_driver)
        box.addButton(QMessageBox.StandardButton.Close)
        self._show(box)

    def _show_ports(self, found: list[ports.PortInfo]) -> None:
        before = {p.device for p in self._ports}
        current = self._port()
        self._ports = found
        self.port_box.blockSignals(True)
        self.port_box.clear()
        for info in found:
            self.port_box.addItem(info.label, info.device)
        # Prefer a DJI port that just appeared, then the previous choice, then
        # any DJI port. Never pick an unrelated port on the user's behalf.
        fresh = [p.device for p in found if p.is_dji and p.device not in before]
        devices = [p.device for p in found]
        choice = fresh[0] if fresh else current if current in devices else next(
            (p.device for p in found if p.is_dji), None)
        self.port_box.setCurrentIndex(devices.index(choice) if choice else -1)
        self.port_box.lineEdit().setPlaceholderText(
            "Choose a port" if found else "No serial ports found")
        self.port_box.lineEdit().setCursorPosition(0)
        self.port_box.blockSignals(False)

    def _port(self) -> str:
        """The chosen device name, or whatever was typed in by hand."""
        text = self.port_box.currentText().strip()
        index = self.port_box.findText(text) if text else -1
        return self.port_box.itemData(index) if index >= 0 else text

    # -- state -------------------------------------------------------------

    def _model_changed(self, model: DroneModel | None) -> None:
        self.link_type.setVisible(bool(model and model.bulk_option))
        self.link_type.setCurrentIndex(1 if model and model.bulk else 0)
        self.auto_wait.setChecked(bool(model and model.boot_window))
        if model is None:
            self.model_note.setText(f"{self.picker.count()} models. Type to filter.")
        else:
            self.model_note.setText(" ".join(filter(None, (
                f"{model.evidence.value}." if model.can_calibrate else "", model.note))))
        self._connection_changed()

    def _connection_changed(self, *_: object) -> None:
        self._scan_bulk = self._use_bulk()
        self._result_shown = False
        if self._run_issues:  # they were about the previous model or port
            self._run_issues = []
            self._render_issues()
        self._refresh_state()

    def _refresh_state(self) -> None:
        """Bring every control in line with the model, connection and run."""
        running = self._worker is not None
        model = self.picker.selected()
        simulate, bulk, wait = self.simulate.isChecked(), self._use_bulk(), self.auto_wait.isChecked()
        port = self._port()
        reachable = simulate or bulk or wait or bool(port)
        idle = not running and not self._identifying
        ready = idle and model is not None and model.can_calibrate and reachable

        for widget in (self.picker, self.link_type, self.live, self.simulate, self.scenario):
            widget.setEnabled(not running)
        for widget in (self.port_box, self.refresh_button, self.auto_wait):
            widget.setVisible(not bulk)
        self.auto_wait.setEnabled(not running)
        self.port_box.setEnabled(not running and not simulate and not wait)
        self.refresh_button.setEnabled(not running and not simulate)
        self.scenario.setVisible(simulate)
        self.mode_note.setText("Pretend drone, for training. Nothing is sent over USB." if simulate else
                               "Commands go to the connected drone and change its calibration.")
        self.guided_button.setEnabled(idle and reachable)
        self._show_driver_state(simulate or bulk and sys.platform != "win32")
        self.full_button.setEnabled(ready)
        self.step_buttons[Step.JOINT_COARSE].setEnabled(ready)
        self.step_buttons[Step.LINEAR_HALL].setEnabled(ready and model.has_linear_hall)
        self.stop_button.setVisible(running)
        self.stop_button.setEnabled(running and not self._worker.cancel.is_set())

        if model is None or not model.can_calibrate:
            self.full_note.setText("Step 1, a short wait, then Step 2.")
        elif model.has_linear_hall:
            seconds = sum(plan_for(model, s).expected for s in steps_for(model)) + PAUSE_BETWEEN_STEPS
            self.full_note.setText(f"Step 1, a short wait, then Step 2. About {seconds:.0f} seconds.")
        else:
            self.full_note.setText("This model has no Hall sensors, so Step 1 is the whole procedure.")

        dji = next((p for p in self._ports if p.device == port and p.is_dji), None)
        if simulate:
            note = "Not used in Demo."
        elif bulk:
            note = "DJI device found on USB." if self._bulk_present else "Connect the drone and power it on."
        elif wait:
            note = "Press a calibration button with the drone off, then power it on."
        elif self._identifying:
            note = "Asking the drone which model it is…"
        elif dji:
            note = "DJI drone connected."
        elif port:
            note = "This port does not identify itself as DJI. Check that it is the drone."
        else:
            note = "Connect the drone by USB and power it on. The list updates by itself."
        self.connection_note.setText(note)

        if running or self._result_shown:
            return
        if simulate:
            self.badge.set("info", "Demo")
        elif dji or (bulk and self._bulk_present):
            self.badge.set("ok", "Connected")
        elif port and not bulk and not wait:
            self.badge.set("idle", "Port selected")
        else:
            self.badge.set("idle", "Not connected")
        self.phase.setText("Choose a drone model" if model is None
                           else f"{model.name} cannot be calibrated" if not model.can_calibrate
                           else "Ready to calibrate" if reachable else "Connect the drone")
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.timer_label.clear()
        for step, widget in self.step_labels.items():
            self._mark_step(step, "idle")
            widget.setVisible(model is None or step in steps_for(model))

    def _show_driver_state(self, hide: bool) -> None:
        missing = "DRIVER_MISSING" in self._env_issues
        if sys.platform == "win32":
            text = ("USB driver: missing." if missing else
                    "USB driver: working." if any(p.is_dji for p in self._ports) or self._bulk_present else
                    "USB driver: checked when you connect the drone.")
        else:
            text = "USB driver: built in, nothing to install."
        self.driver_note.setText(text)
        self.driver_note.setVisible(not hide)
        self.driver_button.setVisible(missing and not hide)

    def _mark_step(self, step: Step, kind: str) -> None:
        mark = {"idle": "○", "busy": "◉", "ok": "✓", "warning": "!", "error": "✕"}[kind]
        self.step_labels[step].setText(f"{mark}  {STEP_NAMES[step]}")
        self.step_labels[step].setStyleSheet(f"color: {STATUS[kind][0]};")

    # -- running -----------------------------------------------------------

    def _confirm(self, model: DroneModel) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning if self._env_issues else QMessageBox.Icon.Question)
        box.setWindowTitle("Before the gimbal moves")
        box.setText(f"Calibrate the gimbal on {model.name}?")
        lines = ["• Propellers and gimbal cover are off", "• The drone is level and the gimbal can turn freely",
                 "• Nobody touches the gimbal or cable until it is done"]
        if self.auto_wait.isChecked():
            lines.append("• The drone is off now; power it on after pressing Start")
        lines += [f"\nWarning: {ISSUES[code].title}. {ISSUES[code].steps[0]}" for code in self._env_issues]
        box.setInformativeText("\n".join(lines))
        start = box.addButton("Start", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(start)
        box.exec()
        return box.clickedButton() is start

    def _start(self, steps: tuple[Step, ...], guided: bool = False) -> None:
        model = self.picker.selected()
        if model is None or not steps or self._worker is not None:
            return
        simulate = self.simulate.isChecked()
        if not simulate and not guided and not self._confirm(model):
            return
        # Everything the worker needs is read here, on the GUI thread
        port, bulk = self._port(), self._use_bulk()
        # No waiting for a drone that is already here
        wait = self.auto_wait.isChecked() and (simulate or not any(
            p.device == port and p.is_dji for p in self._ports))
        scenario = self.scenario.currentData()
        plugged_in = None if simulate or bulk else self._appeared.get(port)
        self._guided = guided
        self._timer.stop()  # nothing else should touch USB during a run

        def build(emit, cancel) -> CalibrationEngine:
            waiter = None
            settle = STARTUP_SETTLE - (time.monotonic() - plugged_in) if plugged_in else 0.0
            if simulate:
                def open_transport():
                    return SimulatedTransport(model, scenario)
                waiter = simulated_boot_wait() if wait and not bulk else None
            elif bulk:
                open_transport = BulkTransport
            else:
                if wait:
                    waiter = ports.BootWaiter()

                def open_transport():
                    return SerialTransport(waiter.port if waiter else port,
                                           assistant_line_states=model.boot_window)
            return CalibrationEngine(model, open_transport, emit, cancel, wait_for_device=waiter,
                                     settle=settle)

        self._steps = steps
        self._base, self._in_step = 0.0, False
        self._total = sum(plan_for(model, s).expected for s in steps) + PAUSE_BETWEEN_STEPS * (len(steps) - 1)
        self._run_issues = []
        self._result_shown = True
        for step, widget in self.step_labels.items():
            widget.setVisible(step in steps)
            self._mark_step(step, "idle")
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.lookup_box.clear()
        self._render_issues()
        self.tabs.setCurrentIndex(0)
        self.badge.set("busy", "Demo running" if simulate else "Calibrating")
        self._log(f"--- {'Demo' if simulate else 'Live calibration'}: {model.name} ({model.code}), "
                  f"{' then '.join(s.value for s in steps)} ---", "note")

        self._worker = CalibrationWorker(build, steps, self)
        self._worker.event.connect(self._on_event)
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.stopped.connect(self._on_stopped)
        self._worker.finished.connect(self._on_finished)
        self._worker.start()
        self._refresh_state()

    def _stop(self) -> None:
        if self._worker is not None:
            self._worker.cancel.set()
            self.phase.setText("Stopping")
            self.stop_button.setEnabled(False)

    def _on_event(self, event: Event) -> None:
        data = event.data
        if event.kind == "log":
            self._log(data["text"], data["level"])
        elif event.kind == "issue":
            self._add_issue(data["code"])
        elif event.kind == "phase":
            self._in_step = data["step"] is not None
            self.phase.setText(data["text"])
            if self._in_step:
                index = self._steps.index(data["step"])
                model = self.picker.selected()
                self._base = sum(plan_for(model, s).expected for s in self._steps[:index])
                self._base += PAUSE_BETWEEN_STEPS * index
                self._mark_step(data["step"], "busy")
        elif event.kind == "progress":
            self._show_progress(data["elapsed"], data["total"])
        elif event.kind == "step_done":
            confirmed = data["outcome"] is Outcome.CONFIRMED
            self._mark_step(data["step"], "ok" if confirmed else "warning")

    def _show_progress(self, elapsed: float | None, total: float) -> None:
        if elapsed is None:
            self.bar.setRange(0, 0)  # busy animation
            self.timer_label.clear()
            return
        self.bar.setRange(0, 1000)
        if self._in_step:
            fraction, left = (self._base + elapsed) / self._total, self._total - self._base - elapsed
        else:
            fraction, left = elapsed / total, total - elapsed
            if self._base or self.bar.value() > 0 and len(self._steps) > 1:
                # The pause between two steps continues the overall bar
                done = self._total - plan_for(self.picker.selected(), self._steps[-1]).expected - total
                fraction, left = (done + elapsed) / self._total, self._total - done - elapsed
        self.bar.setValue(int(1000 * min(fraction, 1)))
        seconds = max(0, round(left))
        self.timer_label.setText(f"{seconds // 60}:{seconds % 60:02d}")

    def _finish(self, kind: str, badge: str, phase: str) -> None:
        self.badge.set(kind, badge)
        self.phase.setText(phase)
        self.timer_label.clear()
        self.bar.setRange(0, 1000)

    def _on_success(self, results: dict) -> None:
        simulated = self.simulate.isChecked()
        prefix = "Demo: " if simulated else ""
        self.bar.setValue(1000)
        if results and all(outcome is Outcome.CONFIRMED for outcome in results.values()):
            self._finish("ok", "Success", f"{prefix}Calibration complete")
            self._log("Success: the gimbal confirmed every step.", "ok")
        else:
            model = self.picker.selected()
            self._finish("warning", "Warning", f"{prefix}Finished, not confirmed by the gimbal")
            if model.method is not Method.LEGACY:
                self._add_issue("UNCONFIRMED")
        self.bar.setValue(1000)
        self._outcomes.update(results)
        if results.keys() == {Step.JOINT_COARSE} and self.picker.selected().has_linear_hall:
            self._log("Next: run Step 2 (Linear Hall). It always follows Joint Coarse.", "note")
        else:
            self._log("Next: disconnect USB and run Auto Calibration in DJI Fly or DJI GO 4.", "note")

    def _on_failure(self, code: str, message: str) -> None:
        self._guided = False
        self._log(message, "error")
        self._finish("error", "Error", ISSUES[code].title)
        for step, widget in self.step_labels.items():
            if widget.text().startswith("◉"):
                self._mark_step(step, "error")
        self._add_issue(code, first=True)
        if code == "PORT_BUSY" and "ASSISTANT_RUNNING" not in self._run_issues and ports_assistant_open():
            self._add_issue("ASSISTANT_RUNNING")
        self.tabs.setCurrentWidget(self.trouble)

    def _on_stopped(self) -> None:
        self._guided = False
        self._finish("warning", "Stopped", "Stopped")
        for step, widget in self.step_labels.items():
            if widget.text().startswith("◉"):
                self._mark_step(step, "warning")
        self._log("Stopped. The gimbal may still finish its current movement. Power-cycle the drone "
                  "before running again.", "warn")

    def _on_finished(self) -> None:
        self._worker.deleteLater()
        self._worker = None
        self._quiet_scan = True
        if self._scanned_once:
            self._timer.start()
        self._refresh_state()
        if self._guided:
            self._guided = False
            self._guided_next()

    # -- troubleshooting ---------------------------------------------------

    def _add_issue(self, code: str, first: bool = False) -> None:
        if code not in self._run_issues:
            self._run_issues.insert(0 if first else len(self._run_issues), code)
            self._render_issues()

    def _render_issues(self, *_: object) -> None:
        while self.issue_list.count():
            item = self.issue_list.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        active = [ISSUES[c] for c in dict.fromkeys(self._run_issues + self._env_issues)]
        query = self.lookup_box.text().strip()
        shown = lookup(query) if query else active
        for issue in shown:
            self.issue_list.addWidget(IssueCard(issue))
        if not shown:
            self.issue_list.addWidget(label(
                "Nothing known matches that. Try the exact message from the log, or the code on its own."
                if query else "No problems found. If something goes wrong, the fix shows up here.",
                "muted", wrap=True))
        self.issue_list.addStretch()

        self.tabs.setTabText(1, f"Troubleshooting ({len(active)})" if active else "Troubleshooting")
        self.hint.setVisible(bool(active))
        if active:
            colour, background = STATUS[active[0].severity]
            # After a failure the title is already the headline above
            failed = self.phase.text() == active[0].title
            self.hint.setText("See how to fix this  ›" if failed else f"{active[0].title}  ›")
            self.hint.setStyleSheet(f"color: {colour}; background: {background}; text-align: left;"
                                    f"border: 1px solid {border(colour)}; padding: 7px 12px;")

    # -- log ---------------------------------------------------------------

    def _log(self, text: str, level: str = "info") -> None:
        bar = self.log_view.verticalScrollBar()
        follow = bar.value() >= bar.maximum() - 4
        cursor = QTextCursor(self.log_view.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        style = QTextCharFormat()
        for colour, part in ((LOG_COLOURS["note"], f"{datetime.now():%H:%M:%S}  "),
                             (LOG_COLOURS[level], f"{LOG_MARKS.get(level, ' ')} {text}")):
            if colour == LOG_COLOURS["note"] and part[0].isdigit() and not cursor.atStart():
                cursor.insertBlock()
            style.setForeground(QColor(colour))
            cursor.insertText(part, style)
        if follow:
            bar.setValue(bar.maximum())

    def log_text(self) -> str:
        model = self.picker.selected()
        return "\n".join((
            f"AAT Gimbal Calibration for Drones {version.__version__}",
            f"System: {platform.platform()}",
            f"Model: {model.label if model else 'none'}",
            f"Port: {'demo' if self.simulate.isChecked() else 'USB bulk' if self._use_bulk() else self._port() or 'none'}",
            "", self.log_view.toPlainText(), ""))

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.log_text())
        self.copy_button.setText("Copied")
        QTimer.singleShot(1500, lambda: self.copy_button.setText("Copy Logs"))

    def _export_log(self) -> None:
        model = self.picker.selected()
        name = f"gimbal-log-{model.code if model else 'none'}-{datetime.now():%Y%m%d-%H%M%S}.txt"
        folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        path, _ = QFileDialog.getSaveFileName(self, "Export Log", str(Path(folder) / name), "Text files (*.txt)")
        if not path:
            return
        try:
            Path(path).write_text(self.log_text(), encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Export Log", f"The log could not be saved.\n{exc}")

    # -- updates and closing -----------------------------------------------

    def _announce_update(self, result: updates.UpdateResult | None) -> None:
        """Result of the check at start-up. Only a new version is worth a word."""
        if result is None or result.status != "newer":
            return
        self._log(f"{result.message} Press the update button to get it.", "ok")
        self.update_button.setText(f"Update to {result.version}")
        self.update_button.setStyleSheet(
            f"color: {STATUS['ok'][0]}; border-color: {STATUS['ok'][0]}; font-weight: 600;")
        # Never in the way of a drone: the button stays lit instead
        if self._dialog is None and self._worker is None:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle("Update available")
            box.setText(result.message)
            box.setInformativeText("Download the new version, then close this one and open the new one.")
            get = box.addButton("Open Download Page", QMessageBox.ButtonRole.AcceptRole)
            get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(result.url)))
            box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
            self._show(box)

    def _check_updates(self) -> None:
        self.update_button.setEnabled(False)
        self.update_button.setText("Checking…")
        self._update_task.start()

    def _update_checked(self, result: updates.UpdateResult | None) -> None:
        self.update_button.setEnabled(True)
        self.update_button.setText("Check for Updates")
        if result is None:
            result = updates.UpdateResult("error", "The update check failed.")
        box = QMessageBox(self)
        box.setWindowTitle("Check for Updates")
        box.setText(result.message)
        open_page = None
        if result.status == "newer":
            open_page = box.addButton("Open Download Page", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.exec()
        if open_page is not None and box.clickedButton() is open_page:
            QDesktopServices.openUrl(QUrl(result.url))

    def closeEvent(self, event) -> None:
        if self._worker is not None:
            answer = QMessageBox.question(
                self, "Calibration is running",
                "Quit anyway? The gimbal may be left partly calibrated.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self._worker is not None:  # it may have finished meanwhile
                self._worker.cancel.set()
                self._worker.wait(5000)
        self._timer.stop()
        event.accept()


def ports_assistant_open() -> bool:
    try:
        return ports.assistant_running()
    except Exception:
        return False


def asset(name: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[3]))
    return base / "assets" / name
