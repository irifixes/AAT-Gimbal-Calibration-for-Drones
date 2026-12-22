# SPDX-License-Identifier: GPL-3.0-or-later
"""Ports, transports, explanations and update checks."""
import errno
import io
import urllib.error
from types import SimpleNamespace as NS

import pytest
import serial

from aat_gimbal.core import diagnostics, ports, updates
from aat_gimbal.core.calibration import CalibrationEngine, Outcome, Step
from aat_gimbal.core.errors import CalibrationError
from aat_gimbal.core.models import BY_CODE
from aat_gimbal.core.ports import BootWaiter, PortInfo
from aat_gimbal.core.transport import SerialTransport, classify_open_error, pick_bulk_interface


def port(device, vid=None, description="", manufacturer=None):
    return NS(device=device, vid=vid, description=description, manufacturer=manufacturer, product=None)


def test_dji_ports_come_first():
    found = ports.list_ports(lambda: [port("COM1"), port("COM7", 0x1A86, "CH340"),
                                      port("COM9", 0x2CA3, "USB Serial Device")])
    assert [p.device for p in found] == ["COM9", "COM7", "COM1"]
    assert [p.is_dji for p in found] == [True, False, False]


class StepClock:
    time = 0.0

    def now(self):
        return self.time

    def wait(self, seconds):
        self.time += seconds


def waiting_engine():
    return NS(clock=StepClock(), log=lambda *a: None, check_cancelled=lambda: None)


def info(name, dji=False, usb=True):
    return PortInfo(name, "", dji, usb)


@pytest.mark.parametrize("scans,port_name,waited", [
    ([[info("COM1", usb=False)], [info("COM1", usb=False), info("COM5", True)]], "COM5", True),
    ([[info("COM5", True)]], "COM5", False),
    ([[info("COM3")], [], [info("COM3")]], "COM3", True),  # power-cycled
    ([[info("COM3")], [info("COM3"), info("BT", usb=False)], [info("COM3"), info("COM8")]], "COM8", True),
])
def test_boot_waiter(scans, port_name, waited):
    queue = list(scans)
    waiter = BootWaiter(lambda: queue.pop(0) if len(queue) > 1 else queue[0])
    assert waiter(waiting_engine()) is waited
    assert waiter.port == port_name


def test_boot_waiter_times_out():
    with pytest.raises(CalibrationError) as err:
        BootWaiter(lambda: [], timeout=5)(waiting_engine())
    assert err.value.code == "BOOT_WAIT_TIMEOUT"


@pytest.mark.parametrize("name,expected", [
    ("DJI Assistant 2.exe", True), ("DJI Assistant 2 (Consumer Drones Series)", True),
    ("Google Assistant", False), ("DJI Fly", False)])
def test_assistant_detection(name, expected):
    assert ports.assistant_running(lambda: ["explorer.exe", name]) is expected


@pytest.mark.parametrize("text,expected", [
    ("", False),
    ('{"Name":"BULK Interface","DeviceID":"USB\\\\VID_2CA3","ConfigManagerErrorCode":28}', True),
    ('[{"Name":"USB Serial Device (COM3)","ConfigManagerErrorCode":0}]', False)])
def test_windows_driver_check(text, expected):
    assert ports.parse_pnp(text) is expected


@pytest.mark.parametrize("exc,code", [
    (serial.SerialException("could not open port 'COM3': PermissionError(13, 'Access is denied.', None, 5)"), "PORT_BUSY"),
    (serial.SerialException(errno.EBUSY, "could not open port: Resource busy"), "PORT_BUSY"),
    (serial.SerialException("could not open port 'COM3': FileNotFoundError(2, 'The system cannot find the file specified.')"), "PORT_NOT_FOUND"),
    (serial.SerialException("could not open port 'COM3': OSError(22, 'semaphore timeout')"), "PORT_OPEN_FAILED")])
def test_open_errors(exc, code):
    assert classify_open_error(exc, "COM3").code == code


def test_serial_engine_against_a_mock_serial_port(monkeypatch):
    """The real SerialTransport, with only pyserial's Serial class replaced."""
    class MockSerial:
        def __init__(self):
            self.rx = b""
            self.writes = []
            self.is_open = False

        def open(self):
            assert (self.port, self.baudrate) == ("COM3", 9600)
            self.is_open = True

        def close(self):
            self.is_open = False

        def reset_input_buffer(self):
            self.rx = b""

        @property
        def in_waiting(self):
            return len(self.rx)

        def write(self, data):
            self.writes.append(data)
            self.rx += bytes.fromhex("55 0f 04 a2 04 0a 71 92 00 04 08 01 11 2c 70"
                                     "55 0f 04 a2 04 0a f9 e0 00 04 08 10 01 42 79")

        def read(self, size):
            data, self.rx = self.rx[:size], self.rx[size:]
            return data

    mock = MockSerial()
    monkeypatch.setattr(serial, "Serial", lambda: mock)
    engine = CalibrationEngine(BY_CODE["WM100"], lambda: SerialTransport("COM3"), lambda e: None, seq=0x1234)
    assert engine.run((Step.JOINT_COARSE,)) == {Step.JOINT_COARSE: Outcome.CONFIRMED}
    assert [w[:12].hex(" ") for w in mock.writes] == ["55 0e 04 66 0a 04 34 12 20 04 08 01"]
    assert not mock.is_open


def test_bulk_interface_choice():
    def make(*numbers, sub=0x43):
        return [NS(bInterfaceNumber=n, bInterfaceSubClass=sub) for n in numbers]
    assert pick_bulk_interface("rndis,mass_storage,bulk,acm", make(2, 3, 4)).bInterfaceNumber == 4
    assert pick_bulk_interface("rndis,mass_storage", make(1, 2)) is None
    assert pick_bulk_interface("mtp_bulk_adb", make(1)).bInterfaceNumber == 1
    assert pick_bulk_interface("", make(1)) is None


@pytest.mark.parametrize("text,code", [
    ("Error: Unrecognized response to calibration command JointCoarse request.", "UNRECOGNIZED_RESPONSE"),
    ("PermissionError(13, 'Access is denied.')", "PORT_BUSY"), ("40011", "DJI_40011"),
    ("Device manager shows Bulk Interface", "DRIVER_MISSING"),
    ("No response on calibration command LinearHall request.", "NO_RESPONSE")])
def test_lookup(text, code):
    assert code in [i.code for i in diagnostics.lookup(text)]


def test_lookup_finds_nothing_in_ordinary_text():
    assert diagnostics.lookup("hello 140011 there") == []


@pytest.mark.parametrize("tag,status", [("v1.0.0", "current"), ("v1.0.1", "newer"), ("v1.10", "newer"),
                                        ("v0.9.9", "current"), ("nightly", "error")])
def test_update_versions(tag, status):
    result = updates.check_for_update("1.0.0", "aat/app", lambda url: {"tag_name": tag, "html_url": "https://evil.example/"},
                                      wanted="")
    assert result.status == status
    if status == "newer":
        assert result.url == "https://github.com/aat/app/releases/latest"


def test_update_failures_are_explained():
    def http(code):
        def fetch(url):
            raise urllib.error.HTTPError(url, code, "", None, io.BytesIO())
        return fetch

    def offline(url):
        raise OSError("offline")
    assert updates.check_for_update("1.0.0", "a/b", http(404)).status == "none"
    assert "limiting" in updates.check_for_update("1.0.0", "a/b", http(403)).message
    assert updates.check_for_update("1.0.0", "a/b", offline).status == "error"
    assert updates.check_for_update("1.0.0", "OWNER/b", offline).status == "unconfigured"
