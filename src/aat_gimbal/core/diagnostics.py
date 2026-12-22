# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Plain-language explanations for errors, and a lookup for pasted text."""
from __future__ import annotations

import re
from dataclasses import dataclass

DJI_ASSISTANT_URL = "https://www.dji.com/downloads/softwares/dji-assistant-2-consumer-drones-series"
UPSTREAM_URL = "https://github.com/o-gs/dji-firmware-tools"


@dataclass(frozen=True)
class Issue:
    code: str
    severity: str  # info, warning or error
    title: str
    explanation: str
    steps: tuple[str, ...] = ()
    link: tuple[str, str] | None = None
    patterns: tuple[str, ...] = ()


_ASSISTANT = ("Download DJI Assistant 2", DJI_ASSISTANT_URL)
_REPLUG = "Unplug USB, power the drone off and on, plug it back in, then press Refresh Ports."

_ALL = (
    Issue("UNRECOGNIZED_RESPONSE", "info", "Unrecognized response: normal on many models",
          "The gimbal answered in a form this app does not know. That alone does not stop the "
          "calibration, so watch the gimbal: if it is moving, let it finish.",
          ("Wait until the gimbal has stopped moving before unplugging.",
           "Confirm the result with Auto Calibration in DJI Fly or DJI GO 4."),
          patterns=(r"unrecogni[sz]ed (response|progress)",)),
    Issue("UNCONFIRMED", "warning", "Finished, but the gimbal did not confirm it",
          "The full calibration time passed without the gimbal's concluding report. Many models "
          "calibrate correctly without sending one, but this app cannot tell for you.",
          ("If the gimbal moved through its range, continue with Auto Calibration in DJI Fly or DJI GO 4.",
           "If it did not move at all, power-cycle the drone and run the calibration again."),
          patterns=(r"completion (is )?unconfirmed", r"result: unsure")),
    Issue("LEGACY_NO_REPLY", "info", "This model does not reply to a computer",
          "Gimbals of this generation report only to the mobile app. Watch the gimbal: it moves "
          "the yaw arm, then pitch, and ends with two beeps.",
          ("Do not touch the drone for 15 seconds.",)),
    Issue("PORT_BUSY", "error", "Access denied: the port is in use",
          "Another program is holding the serial port, or the system is blocking access to it.",
          ("Quit DJI Assistant 2 completely, including its system tray or menu bar icon.",
           "Close other serial programs, and any terminal still running the Python script.",
           _REPLUG,
           "On Windows, if it still fails, right-click the app and choose Run as administrator."),
          patterns=(r"access (is )?denied", r"permission ?(error|denied)", r"resource busy",
                    r"port.*(busy|in use)")),
    Issue("PORT_NOT_FOUND", "error", "The port has gone",
          "The drone was unplugged, powered off, or left serial mode.",
          (_REPLUG, "For Mini 3, switch on Auto-Wait for Boot and start with the drone powered off."),
          patterns=(r"could not open port", r"filenotfounderror", r"no such file or directory")),
    Issue("PORT_OPEN_FAILED", "error", "The port could not be opened",
          "The system refused to open the port. The log shows its exact message.",
          (_REPLUG, "Try another USB port, without a hub.")),
    Issue("DRIVER_MISSING", "error", "The USB driver is missing (“Bulk Interface”)",
          "Windows sees the drone but has no driver for it, so it has no COM port. Device Manager "
          "lists it as “Bulk Interface” or an unknown device.",
          ("Install DJI Assistant 2, which includes DJI's USB drivers.",
           "Restart the PC, connect the drone, and check that a COM port appears.",
           "Quit DJI Assistant 2 before calibrating."),
          _ASSISTANT, (r"bulk interface", r"unknown device", r"driver")),
    Issue("ASSISTANT_RUNNING", "warning", "DJI Assistant 2 is running",
          "It locks the drone's serial port, so calibration will probably be refused.",
          ("Quit DJI Assistant 2 completely, including its system tray or menu bar icon.",)),
    Issue("NO_RESPONSE", "error", "The drone did not answer",
          "The port opened, but nothing replied to the calibration command.",
          ("Check that the selected model matches the drone.",
           "Check that the selected port is the drone, not another USB device.",
           "Wait for the drone to finish starting up, then try again.",
           "On a repaired drone, reseat the gimbal's flex and signal cables."),
          patterns=(r"no response", r"did not answer", r"timeout while waiting")),
    Issue("DISCONNECTED", "error", "The connection was lost",
          "USB dropped during the run. The gimbal may still be finishing its movement.",
          ("Leave the drone alone until the gimbal stops.",
           "Use a different data-capable cable, plugged straight into the computer.",
           "Charge the battery, then run the full calibration again."),
          patterns=(r"lost the .*connection", r"device not configured", r"clearcommerror")),
    Issue("BOOT_WAIT_TIMEOUT", "error", "The drone never appeared",
          "No new serial port showed up while the app was waiting.",
          ("Start with the drone off and the USB cable connected, press the calibration button, "
           "then power the drone on.",
           "Use a data-capable cable. Charge-only cables never show a port.",
           "On Windows, install DJI Assistant 2 for its USB drivers."), _ASSISTANT),
    Issue("BOOT_WINDOW_MISSED", "error", "The start-up window was missed",
          "The drone switches from serial to storage mode about 10 seconds after power-on, and it "
          "did not agree to stay in serial mode in time.",
          ("Power the drone off and wait a few seconds.",
           "Press the calibration button first, then power the drone on.",
           "This can take more than one try."),
          patterns=(r"mass storage", r"main module")),
    Issue("USB_BACKEND", "error", "USB bulk support could not start",
          "The library used for USB bulk connections did not load.",
          ("Reinstall this app from its Releases page.",
           "On Windows, install DJI Assistant 2 for its USB drivers."), _ASSISTANT,
          (r"no backend available", r"libusb")),
    Issue("BULK_NOT_FOUND", "error", "No drone found over USB bulk",
          "No DJI device with a DUML bulk interface is connected.",
          ("Power the drone on and let it finish starting up.",
           "Use a data-capable USB-C cable.",
           "On Windows, install DJI Assistant 2 for its USB drivers."), _ASSISTANT,
          (r"could not find any dji bulk",)),
    Issue("BULK_ACCESS", "error", "The bulk interface could not be opened",
          "The drone was found, but its interface is in use or has no usable driver.",
          ("Quit DJI Assistant 2 completely.",
           "On Windows, install DJI Assistant 2 for its USB drivers, then restart the PC.",
           _REPLUG), _ASSISTANT),
    Issue("UNSUPPORTED", "error", "Not available for this model",
          "The selected model does not have this calibration command.",
          ("Check the selected model.",), patterns=(r"not supported", r"does not have hall")),
    Issue("UNEXPECTED", "error", "Something unexpected went wrong",
          "The log shows the details.",
          (_REPLUG, "If it happens again, export the log and report it.")),
    Issue("DJI_40011", "warning", "DJI code 40011: gimbal calibration error",
          "DJI Fly shows this code; it does not come through USB. After a gimbal swap it can mean "
          "that the calibration did not take, that the gimbal sits crooked, or that the new "
          "gimbal's data does not match the aircraft.",
          ("Restart the drone, then run Auto Calibration in DJI Fly on a level surface.",
           "Check that the gimbal sits straight, its dampers are seated and its cables are fully in.",
           "Run the full calibration here once more, both steps.",
           "If the gimbal works and only the code remains, suspect a part mismatch. This app does "
           "not change serial numbers or pairing data."),
          patterns=(r"\b40011\b", r"gimbal calibration error")),
    Issue("DJI_40002", "warning", "DJI code 40002: gimbal stuck",
          "DJI Fly shows this when the gimbal cannot turn freely.",
          ("Remove the gimbal cover and any packing.",
           "With the power off, check that all three axes move freely by hand."),
          patterns=(r"\b40002\b", r"gimbal stuck")),
    Issue("DJI_40012", "warning", "DJI code 40012: gimbal unable to connect",
          "The aircraft cannot talk to the gimbal, so calibration will not work until that is fixed.",
          ("With the power off, reseat or replace the gimbal's flex and signal cables.",),
          patterns=(r"\b40012\b", r"gimbal unable to connect")),
    Issue("DJI_40021", "warning", "DJI code 40021: gimbal IMU data error",
          "This has been reported after fitting replacement gimbals. The calibration here moves the "
          "gimbal's motors and Hall sensors; it does not rewrite IMU data.",
          ("Reseat the gimbal's cables, then restart the drone.",
           "If it stays, the replacement gimbal is probably not a match for the aircraft."),
          patterns=(r"\b40021\b", r"imu data error")),
)

ISSUES = {issue.code: issue for issue in _ALL}


def lookup(text: str) -> list[Issue]:
    """Known problems mentioned in pasted log text, or by DJI error code."""
    return [issue for issue in _ALL
            if any(re.search(pattern, text, re.IGNORECASE) for pattern in issue.patterns)]
