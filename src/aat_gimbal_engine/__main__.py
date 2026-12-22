# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Command line. It is complete on its own; no other program is needed."""
from __future__ import annotations

import argparse
import sys

from aat_gimbal_engine import __version__
from aat_gimbal_engine.calibration import CalibrationEngine, Event, Outcome, Step, steps_for
from aat_gimbal_engine.errors import CalibrationError, Cancelled
from aat_gimbal_engine.identify import identify
from aat_gimbal_engine.models import BY_CODE, MODELS
from aat_gimbal_engine.ports import BootWaiter, list_ports
from aat_gimbal_engine.server import serve
from aat_gimbal_engine.simulator import SCENARIOS, SimulatedTransport
from aat_gimbal_engine.transport import BulkTransport, SerialTransport


def _calibrate(args: argparse.Namespace) -> int:
    model = BY_CODE.get(args.model.upper())
    if model is None:
        print(f"Unknown model {args.model}. Run 'models' for the list.", file=sys.stderr)
        return 2
    steps = steps_for(model) if args.step == "all" else (Step(args.step),)
    waiter = None
    if args.demo:
        def open_transport():
            return SimulatedTransport(model, args.demo)
    elif model.bulk or args.bulk:
        open_transport = BulkTransport
    else:
        if args.port == "wait":
            waiter = BootWaiter()

        def open_transport():
            return SerialTransport(waiter.port if waiter else args.port, assistant_line_states=model.boot_window)

    def show(event: Event) -> None:
        if event.kind == "log":
            print(event.data["text"], flush=True)

    results = CalibrationEngine(model, open_transport, show, wait_for_device=waiter).run(steps)
    for step, outcome in results.items():
        print(f"{step.value}: {outcome.value}")
    return 0 if all(o is Outcome.CONFIRMED for o in results.values()) else 3


def main() -> int:
    parser = argparse.ArgumentParser(prog="aat-gimbal-engine", description="Calibrates DJI gimbals over USB.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="answer JSON requests on stdin")
    commands.add_parser("models", help="list the supported models")
    commands.add_parser("ports", help="list the serial ports")
    ask = commands.add_parser("identify", help="ask a drone for its model")
    ask.add_argument("port")
    run = commands.add_parser("calibrate", help="calibrate a gimbal")
    run.add_argument("model", help="model code, for example WM160")
    run.add_argument("--port", default="wait", help="serial port; by default, wait for a drone")
    run.add_argument("--bulk", action="store_true", help="use USB bulk")
    run.add_argument("--step", choices=["all", *(s.value for s in Step)], default="all")
    run.add_argument("--demo", choices=list(SCENARIOS), help="use a pretend drone")
    args = parser.parse_args()
    try:
        if args.command == "serve":
            return serve()
        if args.command == "models":
            for model in MODELS:
                print(f"{model.code:8}{model.name}  ({model.evidence.value if model.can_calibrate else model.note})")
        elif args.command == "ports":
            for port in list_ports():
                print(port.label)
        elif args.command == "identify":
            found = identify(args.port)
            print(found.reported or found.error or "The drone did not say.")
        else:
            return _calibrate(args)
    except CalibrationError as exc:
        print(f"{exc.code}: {exc}", file=sys.stderr)
        return 1
    except (Cancelled, KeyboardInterrupt):
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
