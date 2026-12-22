# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
#
# The USB bulk interface lookup is derived from dji-firmware-tools
# (comm_serialtalk.py):
# Copyright (C) 2018 Mefistotelis <mefistotelis@gmail.com>
# Copyright (C) 2018 Original Gangsters <https://dji-rev.slack.com/>
# https://github.com/o-gs/dji-firmware-tools  (GPL-3.0-or-later)
"""Byte transports: USB serial and USB bulk.

A transport has ``name``, ``write(data)``, ``read()``, ``flush_input()``,
``reopen()`` and ``close()``. ``read()`` returns whatever arrived, or ``b""``
after a short wait.
"""
from __future__ import annotations

import errno
import sys
from typing import Protocol

from .errors import CalibrationError

DJI_VENDOR_ID = 0x2CA3
BAUDRATE = 9600
READ_WAIT = 0.05


class Transport(Protocol):
    name: str

    def write(self, data: bytes) -> None: ...
    def read(self) -> bytes: ...
    def flush_input(self) -> None: ...
    def reopen(self) -> None: ...
    def close(self) -> None: ...


def classify_open_error(exc: Exception, port: str) -> CalibrationError:
    """Map a failure to open a serial port to an error the user can act on."""
    text = str(exc)
    low = text.lower()
    code = getattr(exc, "errno", None)
    if (isinstance(exc, PermissionError) or code in (errno.EACCES, errno.EBUSY, errno.EPERM)
            or any(s in low for s in ("access is denied", "permissionerror", "permission denied",
                                      "resource busy", "exclusively lock"))):
        return CalibrationError("PORT_BUSY", f"Access denied: {port} is in use or blocked. ({text})")
    if (code in (errno.ENOENT, errno.ENXIO, errno.ENODEV)
            or any(s in low for s in ("filenotfounderror", "no such file", "cannot find the file"))):
        return CalibrationError("PORT_NOT_FOUND", f"{port} is no longer there. ({text})")
    return CalibrationError("PORT_OPEN_FAILED", f"Could not open {port}. ({text})")


class SerialTransport:
    def __init__(self, port: str, *, assistant_line_states: bool = False) -> None:
        import serial
        self.name = port
        self._serial = serial.Serial()
        self._serial.port = port
        self._serial.baudrate = BAUDRATE
        self._serial.timeout = READ_WAIT
        self._serial.write_timeout = 2
        if assistant_line_states:
            # What DJI Assistant uses; Mini 3 needs it. Applied when opening.
            self._serial.dtr = False
            self._serial.rts = True
        self.reopen()

    def reopen(self) -> None:
        self.close()
        try:
            self._serial.open()
        except (OSError, ValueError) as exc:  # SerialException is an OSError
            raise classify_open_error(exc, self.name) from exc

    def write(self, data: bytes) -> None:
        import serial
        try:
            self._serial.write(data)
        except serial.SerialTimeoutException as exc:
            raise CalibrationError("NO_RESPONSE", f"{self.name} is not accepting data.") from exc
        except (OSError, serial.PortNotOpenError) as exc:
            raise self._lost(exc) from exc

    def read(self) -> bytes:
        try:
            return self._serial.read(max(1, min(self._serial.in_waiting, 4096)))
        except (OSError, TypeError) as exc:
            # pyserial can raise TypeError when the device vanishes mid-read
            raise self._lost(exc) from exc

    def flush_input(self) -> None:
        try:
            self._serial.reset_input_buffer()
        except Exception as exc:  # termios.error is not an OSError
            raise self._lost(exc) from exc

    def close(self) -> None:
        try:
            self._serial.close()
        except Exception:
            pass  # the device may already be gone

    def _lost(self, exc: Exception) -> CalibrationError:
        return CalibrationError("DISCONNECTED", f"Lost the connection on {self.name}. ({exc})")


def usb_backends() -> list:
    """Usable PyUSB backends, best first.

    libusb-win32 comes first on Windows because upstream uses it there; the
    libusb-1.0 bundled with this app is what works on macOS.
    """
    backends = []
    if sys.platform == "win32":
        import usb.backend.libusb0
        backends.append(usb.backend.libusb0.get_backend())
    try:
        import libusb_package
        backends.append(libusb_package.get_libusb1_backend())
    except Exception:
        pass
    import usb.backend.libusb1
    backends.append(usb.backend.libusb1.get_backend())
    return [b for b in backends if b is not None]


def find_dji_usb_devices() -> list:
    """DJI USB devices, whether or not they offer a serial port."""
    import usb.core
    for backend in usb_backends():
        try:
            devices = list(usb.core.find(idVendor=DJI_VENDOR_ID, find_all=True, backend=backend))
        except usb.core.USBError:
            continue
        if devices:
            return devices
    return []


def pick_bulk_interface(description: str, interfaces: list):
    """Choose the DUML interface from a configuration description.

    Aircraft list their functions like "rndis,mass_storage,bulk,acm" and can
    have several look-alike bulk interfaces, so the position of "acm" decides.
    Controllers use names like "mtp_bulk_adb"; there the subclass decides.
    """
    if "," in description:
        parts = description.split(",")
        if "acm" not in parts:
            return None
        number = parts.index("acm") + 1
        for interface in interfaces:
            if interface.bInterfaceNumber == number and interface.bInterfaceSubClass == 0x43:
                return interface
    elif "_" in description and "bulk" in description.split("_"):
        for interface in interfaces:
            if interface.bInterfaceSubClass == 0x43:
                return interface
    return None


class BulkTransport:
    name = "USB bulk"

    def __init__(self) -> None:
        self._device = self._in = self._out = None
        self.reopen()

    def reopen(self) -> None:
        self.close()
        try:
            import usb.core
            import usb.util
        except ImportError as exc:
            raise CalibrationError("USB_BACKEND", "USB bulk support is missing from this build.") from exc
        if not usb_backends():
            raise CalibrationError("USB_BACKEND", "No USB library (libusb) could be loaded.")
        devices = find_dji_usb_devices()
        if not devices:
            raise CalibrationError("BULK_NOT_FOUND", "No DJI device was found on USB.")
        last_error = None
        for device in devices:
            try:
                for config in device:
                    description = usb.util.get_string(device, config.iConfiguration) or ""
                    interface = pick_bulk_interface(description, list(config))
                    if interface is None:
                        continue

                    def endpoint(direction, interface=interface):
                        return usb.util.find_descriptor(interface, custom_match=lambda e: (
                            usb.util.endpoint_direction(e.bEndpointAddress) == direction))

                    ep_in, ep_out = endpoint(usb.util.ENDPOINT_IN), endpoint(usb.util.ENDPOINT_OUT)
                    if ep_in is not None and ep_out is not None:
                        # Claim now, so that a busy or driverless device fails here
                        usb.util.claim_interface(device, interface.bInterfaceNumber)
                        self._device, self._in, self._out = device, ep_in, ep_out
                        return
            except (usb.core.USBError, NotImplementedError, ValueError) as exc:
                last_error = exc
        if last_error is not None:
            raise CalibrationError(
                "BULK_ACCESS", f"The drone's bulk interface could not be opened. ({last_error})")
        raise CalibrationError("BULK_NOT_FOUND", "The connected DJI device has no DUML bulk interface.")

    def write(self, data: bytes) -> None:
        import usb.core
        try:
            self._out.write(data, 2000)
        except usb.core.USBTimeoutError as exc:
            raise CalibrationError("NO_RESPONSE", "The USB bulk interface is not accepting data.") from exc
        except usb.core.USBError as exc:
            raise CalibrationError("DISCONNECTED", f"Lost the USB connection. ({exc})") from exc

    def read(self) -> bytes:
        import usb.core
        try:
            # At least 512: a buffer smaller than the packet overflows
            return bytes(self._in.read(max(self._in.wMaxPacketSize, 512), int(READ_WAIT * 1000)))
        except usb.core.USBTimeoutError:
            return b""
        except usb.core.USBError as exc:
            raise CalibrationError("DISCONNECTED", f"Lost the USB connection. ({exc})") from exc

    def flush_input(self) -> None:
        for _ in range(64):  # bounded: a chatty device must not hold us here
            if not self.read():
                return

    def close(self) -> None:
        if self._device is not None:
            import usb.util
            try:
                usb.util.dispose_resources(self._device)
            except Exception:
                pass
            self._device = self._in = self._out = None
