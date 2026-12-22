# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
#
# The command sequence, timings and Mini 3 boot handling are derived from
# dji-firmware-tools (comm_og_service_tool.py):
# Copyright (C) 2018 Mefistotelis <mefistotelis@gmail.com>
# Copyright (C) 2018 Original Gangsters <https://dji-rev.slack.com/>
# https://github.com/o-gs/dji-firmware-tools  (GPL-3.0-or-later)
"""Runs calibration steps over a transport and reports progress as events.

The engine never says a calibration passed unless the gimbal sent its
concluding report. Everything else ends as UNCONFIRMED.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable

from . import duml
from .duml import Packet, PacketParser, to_hex
from .errors import CalibrationError, Cancelled
from .models import DroneModel, Method
from .transport import Transport

REPLY_TIMEOUT = 0.5
RETRIES = 3
PAUSE_BETWEEN_STEPS = 5.0
BOOT_WAIT_TIMEOUT = 120.0
OPEN_RETRY_WINDOW = 3.0
STARTUP_SETTLE = 15.0

# Mini 3 leaves serial mode about 9.5 s after it appears on USB, unless its
# main module answers a version inquiry sent from PC index 1. On some cold
# starts it only answers after the port has been closed and opened again.
KEEP_SERIAL_SEQ = 0x2710
KEEP_SERIAL_WINDOW = 8.5
KEEP_SERIAL_REOPEN = 3.5


class Step(Enum):
    JOINT_COARSE = "JointCoarse"
    LINEAR_HALL = "LinearHall"


class Outcome(Enum):
    CONFIRMED = "confirmed"      # the gimbal reported completion
    UNCONFIRMED = "unconfirmed"  # it ran its course without saying so


@dataclass(frozen=True)
class StepPlan:
    command: int
    expected: float
    limit: float
    quiet: float  # reports have stopped after this long without one
    done: tuple[int, int] | None  # concluding (status1, status2) on command 0x08


def plan_for(model: DroneModel, step: Step) -> StepPlan:
    if not model.can_calibrate:
        raise CalibrationError("UNSUPPORTED", f"{model.name} has no gimbal calibration command.")
    if step is Step.JOINT_COARSE:
        if model.method is Method.LEGACY:
            return StepPlan(0, 15.0, 15.0, 15.0, None)
        return StepPlan(1, 15.0, 22.5, 3.75, (16, 1))
    if not model.has_linear_hall:
        raise CalibrationError("UNSUPPORTED", f"{model.name} has no Hall sensors to calibrate; "
                                              "Step 1 is the whole procedure.")
    if model.method is Method.NEWER:
        return StepPlan(2, 55.0, 120.0, 13.75, (40, 1))
    return StepPlan(2, 30.0, 45.0, 7.5, (40, 1))


def steps_for(model: DroneModel) -> tuple[Step, ...]:
    if not model.can_calibrate:
        return ()
    return (Step.JOINT_COARSE, Step.LINEAR_HALL) if model.has_linear_hall else (Step.JOINT_COARSE,)


@dataclass(frozen=True)
class Event:
    """kind: log, issue, phase, progress or step_done."""
    kind: str
    data: dict[str, Any] = field(default_factory=dict)


class Clock:
    """Real time, with waits that end at once when the run is cancelled."""

    def __init__(self, cancel: threading.Event) -> None:
        self._cancel = cancel

    def now(self) -> float:
        return time.monotonic()

    def wait(self, seconds: float) -> None:
        self._cancel.wait(seconds)


class CalibrationEngine:
    def __init__(self, model: DroneModel, open_transport: Callable[[], Transport],
                 emit: Callable[[Event], None], cancel: threading.Event | None = None,
                 clock: Any = None, *, seq: int | None = None,
                 wait_for_device: Callable[["CalibrationEngine"], bool] | None = None,
                 settle: float = 0.0) -> None:
        """``settle`` is how long a drone that has just started still needs.

        ``wait_for_device`` blocks until the drone appears on USB, and
        returns whether it had to wait (so whether the drone has just booted).
        """
        self.model = model
        self._open_transport = open_transport
        self._emit = emit
        self.cancel = cancel or threading.Event()
        self.clock = clock or Clock(self.cancel)
        self._seq = (int(time.time() * 100) if seq is None else seq) & 0xFFFF
        self._wait_for_device = wait_for_device
        self._settle = settle
        self._transport: Transport | None = None
        self._parser = PacketParser()
        self._pending: list[Packet] = []

    # -- reporting ---------------------------------------------------------

    def log(self, text: str, level: str = "info") -> None:
        self._emit(Event("log", {"text": text, "level": level}))

    def issue(self, code: str) -> None:
        self._emit(Event("issue", {"code": code}))

    def phase(self, text: str, *, step: Step | None = None) -> None:
        self._emit(Event("phase", {"text": text, "step": step}))

    def progress(self, elapsed: float | None, total: float = 0.0) -> None:
        """``elapsed`` is None while there is nothing to count towards."""
        self._emit(Event("progress", {"elapsed": elapsed, "total": total}))

    def check_cancelled(self) -> None:
        if self.cancel.is_set():
            raise Cancelled()

    def countdown(self, seconds: float, text: str) -> None:
        self.phase(text)
        start = self.clock.now()
        while (elapsed := self.clock.now() - start) < seconds:
            self.check_cancelled()
            self.progress(elapsed, seconds)
            self.clock.wait(min(0.2, seconds - elapsed))
        self.check_cancelled()

    # -- running -----------------------------------------------------------

    def run(self, steps: tuple[Step, ...]) -> dict[Step, Outcome]:
        """Run steps in order. A step that gets no answer stops the sequence."""
        for step in steps:
            plan_for(self.model, step)  # refuse before touching the drone
        results: dict[Step, Outcome] = {}
        try:
            self._connect()
            for index, step in enumerate(steps):
                if index:
                    self.countdown(PAUSE_BETWEEN_STEPS, "Letting the gimbal settle before the next step")
                results[step] = self._run_step(step)
                self._emit(Event("step_done", {"step": step, "outcome": results[step]}))
        finally:
            if self._transport is not None:
                self._transport.close()
                self._transport = None
                self.log("Connection closed.")
        return results

    def _connect(self) -> None:
        waited = False
        if self._wait_for_device is not None:
            self.phase("Waiting for the drone: connect USB and power it on now")
            self.progress(None)
            waited = self._wait_for_device(self)
        self.check_cancelled()
        self.phase("Opening the connection")
        # A port that has only just appeared can refuse the first attempts
        deadline = self.clock.now() + (OPEN_RETRY_WINDOW if waited else 0)
        while True:
            try:
                self._transport = self._open_transport()
                break
            except CalibrationError:
                if self.clock.now() >= deadline:
                    raise
                self.clock.wait(0.05)
                self.check_cancelled()
        opened = self.clock.now()
        self.log(f"Connected on {self._transport.name}.", "ok")
        if self.model.boot_window:
            self._keep_serial_mode()
        left = (STARTUP_SETTLE if waited else self._settle) - (self.clock.now() - opened)
        if left > 0:
            self.log(f"Waiting {left:.0f} s for the drone to finish starting up.")
            self.countdown(left, "Waiting for the drone to finish starting up")

    def _run_step(self, step: Step) -> Outcome:
        plan = plan_for(self.model, step)
        self.phase(f"Running {step.value}", step=step)
        self.progress(0.0, plan.expected)
        self.log(f"GimbalCalib {step.value} on {self.model.name} ({self.model.code}); "
                 f"about {plan.expected:.0f} s. Keep hands clear of the gimbal.")
        request = self._request(duml.DEV_GIMBAL, duml.ACK_BEFORE_EXEC, duml.SET_GIMBAL,
                                duml.CMD_GIMBAL_CALIB, bytes([plan.command]))

        if self.model.method is Method.LEGACY:
            return self._run_legacy(request, plan)

        started = self.clock.now()
        reply = None
        for attempt in range(1, RETRIES + 1):
            started = self.clock.now()
            self._send(request)
            reply = self._receive(request, REPLY_TIMEOUT)
            if reply is not None:
                break
            self.log(f"No reply (attempt {attempt} of {RETRIES}).", "warn")
        if reply is None:
            raise CalibrationError("NO_RESPONSE", f"The gimbal did not answer the {step.value} command.")
        return self._monitor(request, reply, plan, started, step)

    def _run_legacy(self, request: Packet, plan: StepPlan) -> Outcome:
        self._send(request)
        self.issue("LEGACY_NO_REPLY")
        self.log("This model answers only to the mobile app, so no reply is expected here.")
        start = self.clock.now()
        while (elapsed := self.clock.now() - start) < plan.expected:
            self.check_cancelled()
            self.progress(elapsed, plan.expected)
            self._read_packets()  # keeps the log useful and notices a pulled cable
            self.clock.wait(0.05)
        self.log("Calibration time is over; two beeps from the gimbal mark the end.", "warn")
        return Outcome.UNCONFIRMED

    def _monitor(self, request: Packet, reply: Packet, plan: StepPlan,
                 started: float, step: Step) -> Outcome:
        reports = 0
        last_report = self.clock.now()
        packet: Packet | None = reply
        first = True
        while True:
            now = self.clock.now()
            if packet is not None:
                last_report = now
                size = len(packet.payload)
                if packet.cmd_id == duml.CMD_GIMBAL_CALIB and size == 1 and first:
                    self.log("Command accepted; the gimbal is calibrating.", "ok")
                elif size < 2:
                    self.issue("UNRECOGNIZED_RESPONSE")
                    self.log(f"Unrecognized response to calibration command {step.value}; "
                             "still monitoring.", "warn")
                else:
                    if first:
                        self.log("Calibration started.", "ok")
                    reports += 1
                    if self._is_done(packet, plan):
                        self.progress(plan.expected, plan.expected)
                        self.log(f"{step.value}: concluding report received after {now - started:.1f} s "
                                 f"({reports} reports).", "ok")
                        return Outcome.CONFIRMED
                first = False
            elapsed = now - started
            # Some gimbals go quiet, or never report, while still moving. Give
            # them the whole expected time before letting anything else happen.
            quiet = now - last_report > plan.quiet
            if elapsed >= plan.limit or (quiet and elapsed >= plan.expected):
                self.log(f"{step.value}: no concluding report after {elapsed:.0f} s "
                         f"({reports} reports). Completion is unconfirmed.", "warn")
                return Outcome.UNCONFIRMED
            self.progress(min(elapsed, plan.expected * 0.98), plan.expected)
            packet = self._receive(request, 0.25, check_seq=False,
                                   extra=(duml.CMD_GIMBAL_CALIB_PROGRESS,))

    @staticmethod
    def _is_done(packet: Packet, plan: StepPlan) -> bool:
        status = tuple(packet.payload[:2])
        if packet.cmd_id == duml.CMD_GIMBAL_CALIB_PROGRESS:
            return status == (0x64, 0x00)
        return status == plan.done

    def _keep_serial_mode(self) -> None:
        self.phase("Asking the drone to stay in serial mode")
        start = self.clock.now()
        reopened = False
        seq = KEEP_SERIAL_SEQ
        while True:
            request = Packet(duml.DEV_PC, 1, duml.DEV_MAIN_MODULE, 0, seq, duml.SET_GENERAL,
                             duml.CMD_VERSION_INQUIRY, ack_type=duml.ACK_AFTER_EXEC)
            self._send(request)
            if self._receive(request, REPLY_TIMEOUT) is not None:
                self.log("The drone answered and will stay in serial mode.", "ok")
                return
            seq += 1
            elapsed = self.clock.now() - start
            if elapsed > KEEP_SERIAL_WINDOW:
                raise CalibrationError("BOOT_WINDOW_MISSED", "The drone's main module did not answer in "
                                       "time, so it is about to switch to storage mode.")
            if not reopened and elapsed > KEEP_SERIAL_REOPEN:
                self.log("No answer yet; reopening the port.", "warn")
                assert self._transport is not None
                self._transport.close()
                self.clock.wait(0.1)
                self._transport.reopen()
                reopened = True

    # -- packets -----------------------------------------------------------

    def _request(self, receiver: int, ack: int, cmd_set: int, cmd_id: int, payload: bytes) -> Packet:
        packet = Packet(duml.DEV_PC, 0, receiver, 0, self._seq, cmd_set, cmd_id, payload, ack_type=ack)
        self._seq = (self._seq + 1) & 0xFFFF
        return packet

    def _send(self, request: Packet) -> None:
        self.check_cancelled()
        assert self._transport is not None
        # Flush first: flushing after the write could discard an instant reply
        self._transport.flush_input()
        self._parser = PacketParser()
        self._pending.clear()
        frame = request.encode()
        self.log(to_hex(frame), "tx")
        self._transport.write(frame)

    def _read_packets(self) -> list[Packet]:
        assert self._transport is not None
        data = self._transport.read()
        packets = self._parser.feed(data) if data else []
        for packet in packets:
            if packet.cmd_set == duml.SET_GIMBAL or packet.sender_type == duml.DEV_MAIN_MODULE:
                self.log(to_hex(packet.encode()), "rx")
        return packets

    def _receive(self, request: Packet, timeout: float, *, check_seq: bool | None = None,
                 extra: tuple[int, ...] = ()) -> Packet | None:
        """Next reply to ``request``. Packets after it are kept for the next call."""
        if check_seq is None:
            # Gimbals number calibration replies themselves
            check_seq = request.cmd_set != duml.SET_GIMBAL
        deadline = self.clock.now() + timeout
        while True:
            while self._pending:
                packet = self._pending.pop(0)
                if packet.answers(request, check_seq=check_seq, extra_cmd_ids=extra):
                    return packet
            self.check_cancelled()
            if self.clock.now() >= deadline:
                return None
            self._pending.extend(self._read_packets())
