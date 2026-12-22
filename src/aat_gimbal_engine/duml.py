# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
#
# Derived from dji-firmware-tools (comm_mkdupc.py, comm_dat2pcap.py):
# Copyright (C) 2017-2018 Mefistotelis <mefistotelis@gmail.com>
# Copyright (C) 2018 Original Gangsters <https://dji-rev.slack.com/>
# https://github.com/o-gs/dji-firmware-tools  (GPL-3.0-or-later)
"""DUML (also called DUPC) version 1 packets: building and parsing.

Layout, little endian:

    0      0x55 start marker
    1-2    length (10 bits) and protocol version (6 bits)
    3      CRC-8 of bytes 0-2
    4      sender    (type: 5 bits, index: 3 bits)
    5      receiver  (type: 5 bits, index: 3 bits)
    6-7    sequence number
    8      packet type (1 bit), ack type (2 bits), encryption (3 bits)
    9      command set
    10     command id
    11..   payload
    last 2 CRC-16 of everything before it
"""
from __future__ import annotations

from dataclasses import dataclass

SOF = 0x55
HEADER_LEN = 11
MIN_LEN = HEADER_LEN + 2
MAX_LEN = 0x3FF

# Device types
DEV_GIMBAL = 4
DEV_PC = 10
DEV_MAIN_MODULE = 31

# Acknowledgement types
ACK_NONE = 0
ACK_BEFORE_EXEC = 1
ACK_AFTER_EXEC = 2

# Command sets and ids
SET_GENERAL = 0x00
SET_GIMBAL = 0x04
CMD_VERSION_INQUIRY = 0x01
CMD_GIMBAL_CALIB = 0x08
CMD_GIMBAL_CALIB_PROGRESS = 0x30


def _reflected_table(poly: int) -> tuple[int, ...]:
    table = []
    for value in range(256):
        for _ in range(8):
            value = (value >> 1) ^ poly if value & 1 else value >> 1
        table.append(value)
    return tuple(table)


_CRC8 = _reflected_table(0x8C)
_CRC16 = _reflected_table(0x8408)


def crc8(data: bytes, seed: int = 0x77) -> int:
    crc = seed
    for byte in data:
        crc = _CRC8[(crc ^ byte) & 0xFF]
    return crc


def crc16(data: bytes, seed: int = 0x3692) -> int:
    crc = seed
    for byte in data:
        crc = (crc >> 8) ^ _CRC16[(crc ^ byte) & 0xFF]
    return crc


@dataclass(frozen=True)
class Packet:
    sender_type: int
    sender_index: int
    receiver_type: int
    receiver_index: int
    seq: int
    cmd_set: int
    cmd_id: int
    payload: bytes = b""
    ack_type: int = ACK_NONE
    is_response: bool = False
    encryption: int = 0
    version: int = 1

    def encode(self) -> bytes:
        length = MIN_LEN + len(self.payload)
        if length > MAX_LEN:
            raise ValueError("DUML payload is too long")
        head = bytes([SOF]) + (length | (self.version << 10)).to_bytes(2, "little")
        body = bytes([
            crc8(head),
            (self.sender_type & 31) | ((self.sender_index & 7) << 5),
            (self.receiver_type & 31) | ((self.receiver_index & 7) << 5),
            self.seq & 0xFF,
            (self.seq >> 8) & 0xFF,
            (int(self.is_response) << 7) | ((self.ack_type & 3) << 5) | (self.encryption & 7),
            self.cmd_set,
            self.cmd_id,
        ])
        frame = head + body + bytes(self.payload)
        return frame + crc16(frame).to_bytes(2, "little")

    @classmethod
    def decode(cls, frame: bytes) -> "Packet":
        """Decode one complete frame. Raises ValueError if it is not valid."""
        if len(frame) < MIN_LEN or frame[0] != SOF:
            raise ValueError("not a DUML frame")
        length_tag = int.from_bytes(frame[1:3], "little")
        if length_tag & MAX_LEN != len(frame):
            raise ValueError("DUML length does not match")
        if crc8(frame[:3]) != frame[3]:
            raise ValueError("bad DUML header checksum")
        if crc16(frame[:-2]) != int.from_bytes(frame[-2:], "little"):
            raise ValueError("bad DUML checksum")
        return cls(
            sender_type=frame[4] & 31, sender_index=frame[4] >> 5,
            receiver_type=frame[5] & 31, receiver_index=frame[5] >> 5,
            seq=int.from_bytes(frame[6:8], "little"),
            is_response=bool(frame[8] >> 7), ack_type=(frame[8] >> 5) & 3,
            encryption=frame[8] & 7,
            cmd_set=frame[9], cmd_id=frame[10], payload=bytes(frame[11:-2]),
            version=length_tag >> 10,
        )

    def answers(self, request: "Packet", *, check_seq: bool = True,
                extra_cmd_ids: tuple[int, ...] = ()) -> bool:
        """Whether this packet is a reply to ``request``.

        The response bit is deliberately not checked: many gimbals leave it off.
        """
        return (
            self.version == 1
            and self.cmd_set == request.cmd_set
            and (self.cmd_id == request.cmd_id or self.cmd_id in extra_cmd_ids)
            and (self.sender_type, self.sender_index) == (request.receiver_type, request.receiver_index)
            and (self.receiver_type, self.receiver_index) == (request.sender_type, request.sender_index)
            and (self.seq == request.seq or not check_seq)
        )


class PacketParser:
    """Turns a byte stream into packets, skipping noise and damaged frames."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self.skipped_bytes = 0

    def feed(self, data: bytes) -> list[Packet]:
        self._buffer += data
        packets = []
        buf = self._buffer
        while True:
            start = buf.find(SOF)
            if start < 0:
                self._skip(len(buf))
                break
            self._skip(start)
            if len(buf) < 4:
                break
            length = int.from_bytes(buf[1:3], "little") & MAX_LEN
            if crc8(buf[:3]) != buf[3] or length < MIN_LEN:
                self._skip(1)
                continue
            if len(buf) < length:
                break
            try:
                packets.append(Packet.decode(bytes(buf[:length])))
            except ValueError:
                self._skip(1)
                continue
            del buf[:length]
        return packets

    def _skip(self, count: int) -> None:
        self.skipped_bytes += count
        del self._buffer[:count]


def to_hex(data: bytes) -> str:
    return " ".join(f"{b:02x}" for b in data)
