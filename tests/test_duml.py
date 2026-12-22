# SPDX-License-Identifier: GPL-3.0-or-later
"""Frames marked "captured" come from real hardware, via dji-firmware-tools."""
import pytest

from aat_gimbal_engine import duml
from aat_gimbal_engine.duml import Packet, PacketParser

CAPTURED = [
    "55 0f 04 a2 04 0a 71 92 00 04 08 01 11 2c 70",  # Spark
    "55 0f 04 a2 04 0a f9 e0 00 04 08 10 01 42 79",
    "55 0f 04 a2 04 0a 89 b0 00 04 08 28 01 0d 50",
    "55 0e 04 66 04 0a 04 f7 80 04 08 01 9d 80",  # Air 3
    "55 0f 04 a2 04 0a 97 60 00 04 30 64 00 05 98",
    "55 0e 04 66 04 0a 11 27 80 04 08 01 9d 29",  # Mini 3
    "55 2b 04 58 1f 2a 10 27 80 00 01 00 12 57 4d 31 36 33 20 55 41 56 20 56 65 72 2e 41 "
    "00 03 02 01 00 00 00 05 04 00 00 00 c0 41 e9",
]


@pytest.mark.parametrize("text", CAPTURED)
def test_captured_frames_round_trip(text):
    frame = bytes.fromhex(text)
    assert Packet.decode(frame).encode() == frame


def test_calibration_request_layout():
    frame = Packet(duml.DEV_PC, 0, duml.DEV_GIMBAL, 0, 0x1234, duml.SET_GIMBAL,
                   duml.CMD_GIMBAL_CALIB, b"\x01", ack_type=duml.ACK_BEFORE_EXEC).encode()
    assert frame[:12].hex(" ") == "55 0e 04 66 0a 04 34 12 20 04 08 01"


def test_parser_handles_noise_split_and_damage():
    good = [bytes.fromhex(t) for t in CAPTURED[:3]]
    damaged = bytearray(good[1])
    damaged[12] ^= 0xFF
    stream = b"\x00\x55\x99" + good[0] + bytes(damaged) + good[1] + b"\x55" + good[2]
    parser = PacketParser()
    packets = [p for i in range(len(stream)) for p in parser.feed(stream[i:i + 1])]
    assert [p.encode() for p in packets] == good


def test_answers():
    request = Packet(10, 0, 4, 0, 7, 4, 8, b"\x01")
    reply = Packet(4, 0, 10, 0, 99, 4, 8, b"\x01")
    assert reply.answers(request, check_seq=False)
    assert not reply.answers(request)
    assert not Packet(3, 0, 10, 0, 7, 4, 8).answers(request)
    report = Packet(4, 0, 10, 0, 99, 4, 0x30, b"\x64\x00")
    assert not report.answers(request, check_seq=False)
    assert report.answers(request, check_seq=False, extra_cmd_ids=(0x30,))
