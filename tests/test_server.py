# SPDX-License-Identifier: GPL-3.0-or-later
"""The engine as another program sees it: a real process and its pipes."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

SOURCE = str(Path(__file__).resolve().parents[1] / "src")


class Client:
    def __init__(self):
        self.process = subprocess.Popen([sys.executable, "-m", "aat_gimbal_engine", "serve"], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": SOURCE})

    def send(self, **request):
        self.process.stdin.write(json.dumps(request) + "\n")
        self.process.stdin.flush()

    def until_done(self, request_id):
        messages = []
        while True:
            message = json.loads(self.process.stdout.readline())
            if message["id"] == request_id:
                messages.append(message)
                if message.get("done"):
                    return messages


@pytest.fixture
def engine():
    client = Client()
    yield client
    client.process.kill()
    client.process.wait()


def test_hello(engine):
    engine.send(id=1, cmd="hello")
    hello = engine.until_done(1)[-1]
    assert hello["protocol"] == 1 and len(hello["models"]) == 32
    models = {m["code"]: m for m in hello["models"]}
    assert models["A2"]["steps"] == [] and len(models["P3X"]["steps"]) == 1
    assert [s["name"] for s in models["WM160"]["steps"]] == ["JointCoarse", "LinearHall"]


def test_scan_and_bad_requests(engine):
    engine.send(id=1, cmd="scan")
    assert isinstance(engine.until_done(1)[-1]["ports"], list)
    engine.send(id=2, cmd="nonsense")
    assert engine.until_done(2)[-1]["error"] == "BAD_REQUEST"
    engine.process.stdin.write("not json\n")
    engine.send(id=3, cmd="identify", port="no-such-port")
    assert engine.until_done(None)[-1]["error"] == "BAD_REQUEST"
    assert engine.until_done(3)[-1]["problem"]


def test_demo_calibration_streams_events(engine):
    engine.send(id=5, cmd="calibrate", model="WM160", steps=["JointCoarse"], demo="normal")
    messages = engine.until_done(5)
    assert messages[-1]["results"] == {"JointCoarse": "confirmed"}
    assert {"log", "phase", "progress", "step_done"} <= {m.get("event") for m in messages}


def test_errors_and_cancel(engine):
    engine.send(id=1, cmd="calibrate", model="WM160", steps=["JointCoarse"], demo="port_busy")
    assert engine.until_done(1)[-1]["error"] == "PORT_BUSY"
    engine.send(id=2, cmd="calibrate", model="WM160", steps=["JointCoarse"], demo="unrecognized")
    engine.send(id=3, cmd="cancel")
    assert engine.until_done(2)[-1].get("stopped")


def test_engine_ends_when_the_other_program_goes_away(engine):
    engine.send(id=1, cmd="calibrate", model="WM160", steps=["JointCoarse"], demo="unrecognized")
    time.sleep(0.5)
    engine.process.stdin.close()
    assert engine.process.wait(timeout=8) == 0


def test_command_line_stands_alone():
    run = subprocess.run([sys.executable, "-m", "aat_gimbal_engine", "calibrate", "WM160", "--step", "JointCoarse",
                          "--demo", "normal"], capture_output=True, text=True, env={**os.environ, "PYTHONPATH": SOURCE})
    assert run.returncode == 0 and "JointCoarse: confirmed" in run.stdout
