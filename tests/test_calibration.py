# SPDX-License-Identifier: GPL-3.0-or-later
"""Engine tests against scripted transports, on a fake clock."""
import threading

import pytest

from aat_gimbal_engine import duml
from aat_gimbal_engine.calibration import CalibrationEngine, Outcome, Step, steps_for
from aat_gimbal_engine.duml import Packet
from aat_gimbal_engine.errors import CalibrationError, Cancelled
from aat_gimbal_engine.models import BY_CODE, MODELS, Method
from aat_gimbal_engine.simulator import SimulatedTransport

BOTH = (Step.JOINT_COARSE, Step.LINEAR_HALL)


class FakeClock:
    def __init__(self):
        self.time = 1000.0

    def now(self):
        return self.time

    def wait(self, seconds):
        self.time += max(seconds, 0.001)


def make(code, scenario="normal", transport=None, **kwargs):
    clock = FakeClock()
    events = []
    transports = []

    def open_transport():
        transports.append(transport(clock) if transport else
                          SimulatedTransport(BY_CODE[code], scenario, clock.now, clock.wait))
        return transports[-1]

    engine = CalibrationEngine(BY_CODE[code], open_transport, events.append, clock=clock, seq=1, **kwargs)
    return engine, clock, events, transports


def issues(events):
    return [e.data["code"] for e in events if e.kind == "issue"]


@pytest.mark.parametrize("model", [m for m in MODELS if m.can_calibrate], ids=lambda m: m.code)
def test_every_model_runs_its_full_sequence(model):
    engine, _, _, transports = make(model.code)
    results = engine.run(steps_for(model))
    wanted = Outcome.UNCONFIRMED if model.method is Method.LEGACY else Outcome.CONFIRMED
    assert set(results.values()) == {wanted}
    sent = [p for p in transports[0].sent if p.cmd_set == duml.SET_GIMBAL]
    expected = [b"\x00"] if model.method is Method.LEGACY else [b"\x01", b"\x02"]
    assert [p.payload for p in sent] == expected
    assert all(p.cmd_id == 8 and p.receiver_type == 4 and p.ack_type == 1 for p in sent)


def test_model_table_matches_the_spec():
    codes = ("A2 P330 P330V P330Z P330VP WM610 P3X P3S MAT100 P3C MG1 WM325 WM330 MAT600 WM220 "
             "WM620 WM331 MAT200 MG1S WM332 WM100 WM230 WM335 WM240 WM245 WM246 WM160 WM231 WM232 "
             "WM260 MINI3 AIR3").split()
    assert [m.code for m in MODELS] == codes


@pytest.mark.parametrize("code,step", [("A2", Step.JOINT_COARSE), ("P3X", Step.LINEAR_HALL)])
def test_unsupported_steps_never_open_the_port(code, step):
    engine, _, _, transports = make(code)
    with pytest.raises(CalibrationError) as err:
        engine.run((step,))
    assert err.value.code == "UNSUPPORTED" and not transports


def test_unrecognized_reply_is_noted_but_never_called_success():
    engine, clock, events, _ = make("WM160", "unrecognized")
    start = clock.now()
    results = engine.run(BOTH)
    assert set(results.values()) == {Outcome.UNCONFIRMED}
    assert "UNRECOGNIZED_RESPONSE" in issues(events)
    # Step 2 must not start while the gimbal could still be busy with step 1
    assert clock.now() - start >= 15 + 5 + 30


def test_no_reply_retries_then_stops_before_step_two():
    engine, _, _, transports = make("WM160", "no_reply")
    with pytest.raises(CalibrationError) as err:
        engine.run(BOTH)
    assert err.value.code == "NO_RESPONSE"
    assert [p.payload for p in transports[0].sent] == [b"\x01"] * 3


@pytest.mark.parametrize("scenario,code", [("port_busy", "PORT_BUSY"), ("unplugged", "DISCONNECTED")])
def test_transport_failures_keep_their_code(scenario, code):
    engine, *_ = make("WM160", scenario)
    with pytest.raises(CalibrationError) as err:
        engine.run(BOTH)
    assert err.value.code == code


def test_cancel_stops_before_step_two():
    cancel = threading.Event()
    engine, _, events, transports = make("WM160", cancel=cancel)
    engine._emit = lambda e: (events.append(e), e.kind == "step_done" and cancel.set())
    with pytest.raises(Cancelled):
        engine.run(BOTH)
    assert [p.payload for p in transports[0].sent] == [b"\x01"]


class CapturedTransport(SimulatedTransport):
    """Replays Air 3 frames exactly as captured, in one read."""

    def __init__(self, clock):
        super().__init__(BY_CODE["AIR3"], "normal", clock.now, clock.wait)

    def write(self, data):
        self._queue = [(self._now(), bytes.fromhex(
            "55 0e 04 66 04 0a 04 f7 80 04 08 01 9d 80"
            "55 0f 04 a2 04 0a 15 4b 00 04 30 52 01 1d 72"
            "55 0f 04 a2 04 0a 97 60 00 04 30 64 00 05 98"))]


def test_captured_frames_in_one_read_are_all_used():
    engine, *_ = make("AIR3", transport=CapturedTransport)
    assert engine.run((Step.JOINT_COARSE,)) == {Step.JOINT_COARSE: Outcome.CONFIRMED}


def test_newer_progress_values_are_not_mistaken_for_completion():
    class Endless(SimulatedTransport):
        def __init__(self, clock):
            super().__init__(BY_CODE["AIR3"], "normal", clock.now, clock.wait)

        def _calibrate(self, request):
            self._later(0.1, request, 0x08, b"\x01", True)
            for i in range(1, 200):
                self._later(float(i), request, 0x30, b"\x64\x01")

    engine, clock, *_ = make("AIR3", transport=Endless)
    start = clock.now()
    assert engine.run((Step.LINEAR_HALL,)) == {Step.LINEAR_HALL: Outcome.UNCONFIRMED}
    assert 120 <= clock.now() - start < 122


def test_mini3_keep_serial_request_then_settle():
    engine, clock, _, transports = make("MINI3", wait_for_device=lambda e: True)
    start = clock.now()
    engine.run((Step.JOINT_COARSE,))
    first = transports[0].sent[0]
    assert (first.sender_type, first.sender_index, first.receiver_type) == (10, 1, 31)
    assert (first.seq, first.cmd_set, first.cmd_id, first.payload, first.ack_type) == (0x2710, 0, 1, b"", 2)
    assert clock.now() - start >= 15


def test_mini3_reopens_once_then_gives_up_without_calibrating():
    class Deaf(SimulatedTransport):
        reopened = 0

        def __init__(self, clock):
            super().__init__(BY_CODE["MINI3"], "normal", clock.now, clock.wait)

        def _later(self, *args, **kwargs):
            pass

        def reopen(self):
            self.reopened += 1

    engine, clock, _, transports = make("MINI3", transport=Deaf)
    start = clock.now()
    with pytest.raises(CalibrationError) as err:
        engine.run(BOTH)
    assert err.value.code == "BOOT_WINDOW_MISSED"
    assert transports[0].reopened == 1
    assert clock.now() - start < 9.5
    assert all(p.cmd_set == duml.SET_GENERAL for p in transports[0].sent)


def test_new_port_that_refuses_at_first_is_retried():
    tries = []

    def flaky():
        tries.append(1)
        if len(tries) < 4:
            raise CalibrationError("PORT_BUSY", "not ready")
        return SimulatedTransport(BY_CODE["WM160"], "normal", clock.now, clock.wait)

    clock = FakeClock()
    engine = CalibrationEngine(BY_CODE["WM160"], flaky, lambda e: None, clock=clock,
                               wait_for_device=lambda e: True)
    assert engine.run((Step.JOINT_COARSE,)) == {Step.JOINT_COARSE: Outcome.CONFIRMED}
