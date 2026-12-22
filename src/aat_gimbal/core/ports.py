# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Finding the drone: serial ports, boot detection and Windows driver checks."""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

from .calibration import BOOT_WAIT_TIMEOUT
from .errors import CalibrationError
from .transport import DJI_VENDOR_ID


@dataclass(frozen=True)
class PortInfo:
    device: str
    description: str
    is_dji: bool
    is_usb: bool

    @property
    def label(self) -> str:
        if self.is_dji:
            return f"{self.device}  ·  likely DJI"
        # Windows repeats the port name at the end of its description
        text = self.description.replace(f"({self.device})", "").strip()
        return f"{self.device}  ·  {text}" if text and text not in ("n/a", self.device) else self.device


def list_ports(comports: Callable | None = None) -> list[PortInfo]:
    """Serial ports, likely DJI first, then other USB ports, then the rest."""
    if comports is None:
        from serial.tools.list_ports import comports
    ports = []
    for port in comports():
        words = " ".join(str(x) for x in (port.description, port.manufacturer, port.product) if x)
        ports.append(PortInfo(port.device, port.description or "",
                              port.vid == DJI_VENDOR_ID or "dji" in words.lower(), port.vid is not None))
    return sorted(ports, key=lambda p: (not p.is_dji, not p.is_usb, p.device))


class BootWaiter:
    """Waits for the drone's port to appear, then keeps its name in ``port``.

    Takes a port already recognised as DJI, or any USB port that was not there
    when the wait began.
    """

    def __init__(self, scan: Callable[[], list[PortInfo]] = list_ports,
                 timeout: float = BOOT_WAIT_TIMEOUT) -> None:
        self._scan, self._timeout = scan, timeout
        self.port: str | None = None

    def __call__(self, engine) -> bool:
        start = engine.clock.now()
        known = self._scan()
        waited = False
        found = next((p for p in known if p.is_dji), None)
        seen = {p.device for p in known}
        if found is None:
            waited = True
            engine.log("Waiting for the drone to appear on USB. Connect the cable and power it on.")
        while found is None:
            engine.check_cancelled()
            if engine.clock.now() - start > self._timeout:
                raise CalibrationError("BOOT_WAIT_TIMEOUT",
                                       f"No drone appeared within {self._timeout:.0f} s.")
            engine.clock.wait(0.05)
            ports = self._scan()
            found = next((p for p in ports if p.is_dji or (p.is_usb and p.device not in seen)), None)
            # Forget ports that went away, so a drone that was already plugged
            # in and is now power-cycled counts as new
            seen &= {p.device for p in ports}
        self.port = found.device
        engine.log(f"Found {found.label}.", "ok")
        return waited


# Only names and driver states are read; nothing on the PC is changed.
_PNP_QUERY = (
    "Get-CimInstance Win32_PnPEntity | Where-Object { $_.DeviceID -like '*VID_2CA3*' } | "
    "Select-Object Name, DeviceID, ConfigManagerErrorCode | ConvertTo-Json -Compress")


def parse_pnp(text: str) -> bool:
    """Whether a DJI device in PowerShell's answer has no working driver."""
    if not text.strip():
        return False
    data = json.loads(text)
    return any((item.get("ConfigManagerErrorCode") or 0) != 0
               for item in (data if isinstance(data, list) else [data]))


def driver_missing() -> bool:
    """Windows only: a DJI device is plugged in but its driver is missing."""
    if sys.platform != "win32":
        return False
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PNP_QUERY],
            capture_output=True, text=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW)
        return parse_pnp(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def assistant_running(names: Callable[[], list[str]] | None = None) -> bool:
    """Whether DJI Assistant 2, which locks the serial port, is running."""
    if names is None:
        def names() -> list[str]:
            import psutil
            return [p.info["name"] or "" for p in psutil.process_iter(["name"])]
    for name in names():
        flat = "".join(ch for ch in name.lower() if ch.isalnum())
        if "djiassistant" in flat or "assistantdji" in flat:
            return True
    return False
