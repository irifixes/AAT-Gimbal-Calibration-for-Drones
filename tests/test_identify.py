# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from aat_gimbal_engine.errors import CalibrationError
from aat_gimbal_engine.identify import identify
from aat_gimbal_engine.models import BY_CODE
from aat_gimbal_engine.simulator import MINI3_VERSION, SimulatedTransport
from test_calibration import FakeClock


class Drone(SimulatedTransport):
    def __init__(self, clock, answers, deaf_until_reopen=False):
        super().__init__(BY_CODE["WM160"], "normal", clock.now, clock.wait)
        self.answers, self.deaf, self.closed = answers, deaf_until_reopen, 0

    def write(self, data):
        for request in self._parser.feed(data):
            self.sent.append(request)
            if request.receiver_type in self.answers and not self.deaf:
                self._later(0.05, request, 1, self.answers[request.receiver_type], True)

    def reopen(self):
        self.deaf = False

    def close(self):
        self.closed += 1


@pytest.mark.parametrize("answers,deaf,model,reported", [
    ({31: MINI3_VERSION}, False, "MINI3", "WM163"),
    ({31: MINI3_VERSION}, True, "MINI3", "WM163"),
    ({3: b"\x00\x00WM231 FC"}, False, "WM231", "WM231"),
    ({3: b"\x00\x00WM161 FC"}, False, "WM160", "WM161"),
    ({3: b"\x00\x00WM162 FC"}, False, None, "WM162"),
    ({31: b"\x00\x00something"}, False, None, ""),
    ({}, False, None, "")])
def test_identify(answers, deaf, model, reported):
    clock = FakeClock()
    drone = Drone(clock, answers, deaf)
    start = clock.now()
    identity = identify("COM9", lambda port: drone, clock)
    assert identity.reported == reported and not identity.error
    assert identity.model is (BY_CODE[model] if model else None)
    assert drone.closed and clock.now() - start < 10
    # Only version questions: identifying must never start a calibration
    assert all((p.cmd_set, p.cmd_id, p.payload) == (0, 1, b"") for p in drone.sent)


def test_busy_port_is_reported():
    def busy(port):
        raise CalibrationError("PORT_BUSY", "in use")
    assert identify("COM9", busy, FakeClock()).error == "PORT_BUSY"
