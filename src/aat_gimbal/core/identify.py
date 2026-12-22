# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Asks a newly connected drone what it is. Read-only: nothing is changed.

The question is the version inquiry that DJI Assistant sends. On a Mini 3 it
also keeps the serial port from disappearing after start-up.
"""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any, Callable

from . import duml
from .calibration import (KEEP_SERIAL_REOPEN, KEEP_SERIAL_SEQ, KEEP_SERIAL_WINDOW,
                          OPEN_RETRY_WINDOW, Clock)
from .duml import Packet, PacketParser
from .errors import CalibrationError
from .models import BY_CODE, DroneModel
from .transport import SerialTransport, Transport

DEV_FLIGHT_CONTROLLER = 3
# Code the drone reports -> code it is calibrated with
_REPORTED_AS = {"WM161": "WM160"}


@dataclass(frozen=True)
class Identity:
    model: DroneModel | None = None
    reported: str = ""      # for example "WM163"; empty if the drone did not say
    error: str = ""         # an entry in diagnostics.ISSUES


def product_code(payload: bytes) -> str:
    match = re.search(rb"W[MA]\d{3}", payload)
    return match.group().decode() if match else ""


def identify(port: str, open_transport: Callable[[str], Transport] | None = None,
             clock: Any = None) -> Identity:
    clock = clock or Clock(threading.Event())
    if open_transport is None:
        def open_transport(name: str) -> Transport:
            return SerialTransport(name, assistant_line_states=True)
    start = clock.now()
    while True:
        try:
            transport = open_transport(port)
            break
        except CalibrationError as exc:
            # A port that has only just appeared can refuse the first attempts
            if clock.now() - start > OPEN_RETRY_WINDOW:
                return Identity(error=exc.code)
            clock.wait(0.1)
    try:
        return _ask(transport, clock)
    except CalibrationError as exc:
        return Identity(error=exc.code)
    finally:
        transport.close()


def _ask(transport: Transport, clock: Any) -> Identity:
    start = clock.now()
    seq = KEEP_SERIAL_SEQ
    reported = ""
    reopened = False
    while clock.now() - start < KEEP_SERIAL_WINDOW:
        for device, index, timeout in ((duml.DEV_MAIN_MODULE, 1, 0.5),
                                       (DEV_FLIGHT_CONTROLLER, 0, 0.25), (duml.DEV_GIMBAL, 0, 0.25)):
            reply = _version(transport, clock, device, index, seq, timeout)
            seq += 1
            if reply is None:
                continue
            reported = product_code(reply.payload) or reported
            # Mini 3 stays in serial mode only once its main module has answered
            if reported and (device == duml.DEV_MAIN_MODULE or reported != "WM163"):
                return Identity(BY_CODE.get(_REPORTED_AS.get(reported, reported)), reported)
        if not reopened and clock.now() - start > KEEP_SERIAL_REOPEN:
            transport.close()
            clock.wait(0.1)
            transport.reopen()
            reopened = True
    return Identity(BY_CODE.get(_REPORTED_AS.get(reported, reported)), reported)


def _version(transport: Transport, clock: Any, device: int, index: int, seq: int,
             timeout: float) -> Packet | None:
    request = Packet(duml.DEV_PC, index, device, 0, seq, duml.SET_GENERAL,
                     duml.CMD_VERSION_INQUIRY, ack_type=duml.ACK_AFTER_EXEC)
    transport.flush_input()
    transport.write(request.encode())
    parser = PacketParser()
    deadline = clock.now() + timeout
    while clock.now() < deadline:
        for packet in parser.feed(transport.read()):
            if packet.answers(request):
                return packet
    return None
