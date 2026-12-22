# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""The ``serve`` command: JSON requests on stdin, JSON answers on stdout.

One object per line. Every request has an ``id`` that its answers repeat. The
last answer to a request has ``"done": true``. See README.md for the commands.
"""
from __future__ import annotations

import json
import sys
import threading
from enum import Enum
from typing import Any, Callable, TextIO

from . import __version__
from .calibration import (PAUSE_BETWEEN_STEPS, STARTUP_SETTLE, CalibrationEngine, Event, Step,
                          plan_for, steps_for)
from .errors import CalibrationError, Cancelled
from .identify import identify
from .models import BY_CODE, MODELS, DroneModel, Method
from .ports import BootWaiter, list_ports
from .simulator import SCENARIOS, SimulatedTransport, simulated_boot_wait
from .transport import BulkTransport, SerialTransport, find_dji_usb_devices

PROTOCOL = 1


def describe(model: DroneModel) -> dict[str, Any]:
    return {
        "code": model.code, "name": model.name, "aliases": list(model.aliases), "note": model.note,
        "evidence": model.evidence.value, "single_step": model.method is Method.LEGACY,
        "bulk": model.bulk, "bulk_option": model.bulk_option, "boot_window": model.boot_window,
        "steps": [{"name": s.value, "seconds": plan_for(model, s).expected} for s in steps_for(model)],
    }


def _plain(value: Any) -> Any:
    return value.value if isinstance(value, Enum) else value


class Server:
    def __init__(self, source: TextIO, target: TextIO) -> None:
        self._source, self._target = source, target
        self._write_lock = threading.Lock()
        self._cancel: threading.Event | None = None
        self._busy = threading.Lock()  # one conversation with a drone at a time
        self._threads: list[threading.Thread] = []

    def answer(self, request_id: Any, **data: Any) -> None:
        line = json.dumps({"id": request_id, **data})
        with self._write_lock:
            try:
                self._target.write(line + "\n")
                self._target.flush()
            except (OSError, ValueError):
                self.stop()  # nobody is listening any more

    def stop(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    def run(self) -> None:
        """Serve until ``quit`` or until the other side goes away."""
        for line in self._source:
            if not line.strip():
                continue
            try:
                request = json.loads(line)
                request_id, command = request["id"], request["cmd"]
            except (ValueError, KeyError, TypeError):
                self.answer(None, done=True, error="BAD_REQUEST", message="Not a valid request.")
                continue
            if command == "quit":
                break
            if command == "cancel":
                self.stop()
                self.answer(request_id, done=True)
                continue
            handler: Callable | None = {"hello": self._hello, "scan": self._scan, "identify": self._identify,
                                        "calibrate": self._calibrate}.get(command)
            if handler is None:
                self.answer(request_id, done=True, error="BAD_REQUEST", message=f"Unknown command: {command}")
                continue
            if command == "calibrate":
                self._cancel = threading.Event()  # here, so that a cancel right behind it counts
            thread = threading.Thread(target=self._handle, args=(handler, request_id, request), daemon=True)
            self._threads.append(thread)
            thread.start()
        # The front end is gone: never leave a sequence running by itself
        self.stop()
        for thread in self._threads:
            thread.join(3)

    def _handle(self, handler: Callable, request_id: Any, request: dict) -> None:
        try:
            self.answer(request_id, done=True, **handler(request_id, request))
        except Cancelled:
            self.answer(request_id, done=True, stopped=True)
        except CalibrationError as exc:
            self.answer(request_id, done=True, error=exc.code, message=str(exc))
        except Exception as exc:
            self.answer(request_id, done=True, error="UNEXPECTED", message=f"{type(exc).__name__}: {exc}")

    # -- commands ----------------------------------------------------------

    def _hello(self, request_id: Any, request: dict) -> dict:
        return {"protocol": PROTOCOL, "version": __version__, "models": [describe(m) for m in MODELS],
                "scenarios": SCENARIOS, "pause": PAUSE_BETWEEN_STEPS, "settle": STARTUP_SETTLE}

    def _scan(self, request_id: Any, request: dict) -> dict:
        ports = list_ports()
        bulk = False
        # Only worth asking when no DJI serial port explains the device
        if request.get("bulk") or not any(p.is_dji for p in ports):
            try:
                bulk = bool(find_dji_usb_devices())
            except Exception:
                pass  # no USB library: opening the connection explains that
        return {"ports": [{"device": p.device, "description": p.description, "is_dji": p.is_dji,
                           "is_usb": p.is_usb} for p in ports], "bulk": bulk}

    def _exclusive(self) -> None:
        if not self._busy.acquire(blocking=False):
            raise CalibrationError("PORT_BUSY", "The engine is already talking to a drone.")

    def _identify(self, request_id: Any, request: dict) -> dict:
        self._exclusive()
        try:
            found = identify(str(request["port"]))
        finally:
            self._busy.release()
        return {"model": found.model.code if found.model else "", "reported": found.reported,
                "problem": found.error}

    def _calibrate(self, request_id: Any, request: dict) -> dict:
        cancel = self._cancel
        model = BY_CODE[request["model"]]
        steps = tuple(Step(name) for name in request["steps"])
        demo, wait, bulk = request.get("demo"), bool(request.get("wait")), bool(request.get("bulk"))
        waiter = None
        if demo:
            def open_transport():
                return SimulatedTransport(model, demo)
            waiter = simulated_boot_wait() if wait else None
        elif bulk:
            open_transport = BulkTransport
        else:
            waiter = BootWaiter() if wait else None

            def open_transport():
                return SerialTransport(waiter.port if waiter else str(request["port"]),
                                       assistant_line_states=model.boot_window)

        def emit(event: Event) -> None:
            self.answer(request_id, event=event.kind, **{k: _plain(v) for k, v in event.data.items()})

        self._exclusive()
        try:
            results = CalibrationEngine(model, open_transport, emit, cancel, wait_for_device=waiter,
                                        settle=float(request.get("settle") or 0)).run(steps)
        finally:
            self._busy.release()
        return {"results": {step.value: outcome.value for step, outcome in results.items()}}


def serve() -> int:
    Server(sys.stdin, sys.stdout).run()
    return 0

