# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""A pretend drone, so the whole app can be tried with nothing plugged in.

It speaks real DUML frames, so a simulation goes through the same engine code
as a real run. Sample report values come from captures in dji-firmware-tools.
"""
from __future__ import annotations

import time
from typing import Callable

from . import duml
from .duml import Packet, PacketParser
from .errors import CalibrationError
from .models import DroneModel, Method

SCENARIOS = {
    "normal": "Everything works",
    "unrecognized": "Unrecognized responses",
    "no_reply": "Gimbal does not answer",
    "port_busy": "Port in use (access denied)",
    "unplugged": "Cable pulled mid-calibration",
}

MINI3_VERSION = bytes.fromhex(
    "00 12 57 4d 31 36 33 20 55 41 56 20 56 65 72 2e 41 00 03 02 01 00 00 00 05 04 00 00 00 c0")


class SimulatedTransport:
    name = "simulated drone"

    def __init__(self, model: DroneModel, scenario: str = "normal",
                 now: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        if scenario == "port_busy":
            raise CalibrationError("PORT_BUSY", "Access denied: the simulated port is in use.")
        self.model, self.scenario = model, scenario
        self._now, self._sleep = now, sleep
        self._parser = PacketParser()
        self._queue: list[tuple[float, bytes]] = []
        self._unplug_at: float | None = None
        self.sent: list[Packet] = []

    def _later(self, delay: float, request: Packet, cmd_id: int, payload: bytes,
               response: bool = False) -> None:
        packet = Packet(request.receiver_type, request.receiver_index, request.sender_type,
                        request.sender_index, request.seq, request.cmd_set, cmd_id, payload,
                        is_response=response)
        self._queue.append((self._now() + delay, packet.encode()))
        self._queue.sort(key=lambda item: item[0])

    def write(self, data: bytes) -> None:
        for request in self._parser.feed(data):
            self.sent.append(request)
            if request.cmd_set == duml.SET_GENERAL:
                self._later(0.1, request, request.cmd_id, MINI3_VERSION, True)
            elif request.cmd_id == duml.CMD_GIMBAL_CALIB:
                self._calibrate(request)

    def _calibrate(self, request: Packet) -> None:
        if self.scenario == "unplugged":
            self._unplug_at = self._now() + 4
        if self.model.method is Method.LEGACY or self.scenario == "no_reply":
            return
        if self.scenario == "unrecognized":
            self._later(0.1, request, duml.CMD_GIMBAL_CALIB, b"", True)
            return
        coarse = request.payload == b"\x01"
        duration = 6.0 if coarse else 12.0  # shorter than a real gimbal
        if self.model.method is Method.NEWER:
            cmd, tick, end = duml.CMD_GIMBAL_CALIB_PROGRESS, b"\x51\x01" if coarse else b"\x16\x01", b"\x64\x00"
            self._later(0.1, request, duml.CMD_GIMBAL_CALIB, b"\x01", True)
        else:
            cmd, tick, end = duml.CMD_GIMBAL_CALIB, b"\x10\x07" if coarse else b"\x19\x0c", b"\x10\x01" if coarse else b"\x28\x01"
            self._later(0.1, request, cmd, b"\x01\x11")
        for i in range(1, int(duration)):
            self._later(float(i), request, cmd, tick)
        self._later(duration, request, cmd, end)

    def read(self) -> bytes:
        if self._unplug_at is not None and self._now() >= self._unplug_at:
            raise CalibrationError("DISCONNECTED", "Lost the connection to the simulated drone.")
        if self._queue and self._queue[0][0] <= self._now():
            return self._queue.pop(0)[1]
        self._sleep(0.05)
        return b""

    def flush_input(self) -> None:
        self._queue = [item for item in self._queue if item[0] > self._now()]

    def reopen(self) -> None:
        pass

    def close(self) -> None:
        pass


def simulated_boot_wait(delay: float = 3.0):
    """Stands in for the drone appearing on USB after ``delay`` seconds."""
    def wait(engine) -> bool:
        start = engine.clock.now()
        while engine.clock.now() - start < delay:
            engine.check_cancelled()
            engine.clock.wait(0.1)
        engine.log("Simulated drone appeared on USB.", "ok")
        return True
    return wait
