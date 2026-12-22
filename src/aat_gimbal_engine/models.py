# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 AAT All About Tech
"""Supported aircraft and how each one is calibrated.

Product codes, and the split between calibration methods, follow
``comm_og_service_tool.py`` in o-gs/dji-firmware-tools.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Method(Enum):
    NONE = "none"          # no gimbal calibration command
    LEGACY = "legacy"      # Phantom 3 style: one auto calibration, no replies to a PC
    STANDARD = "standard"  # Spark style: JointCoarse and LinearHall with reports on 0x08
    NEWER = "newer"        # Air 3 / Mini 3: reports on 0x30


class Evidence(Enum):
    TESTED = "Confirmed working by the protocol project"
    COMMUNITY = "Reported working by other repairers"
    UNVERIFIED = "Not verified on this model yet"


@dataclass(frozen=True)
class DroneModel:
    code: str
    name: str
    method: Method
    evidence: Evidence = Evidence.UNVERIFIED
    aliases: tuple[str, ...] = ()
    bulk: bool = False            # USB bulk by default
    bulk_option: bool = False     # USB bulk can be chosen
    boot_window: bool = False     # serial port only exists shortly after power-on
    note: str = ""

    @property
    def label(self) -> str:
        return f"{self.name}  ·  {self.code}"

    @property
    def search_text(self) -> str:
        return " | ".join((self.label, *self.aliases))

    @property
    def can_calibrate(self) -> bool:
        return self.method is not Method.NONE

    @property
    def has_linear_hall(self) -> bool:
        return self.method in (Method.STANDARD, Method.NEWER)


_N, _L, _S, _W = Method.NONE, Method.LEGACY, Method.STANDARD, Method.NEWER
_T, _C = Evidence.TESTED, Evidence.COMMUNITY

MODELS: tuple[DroneModel, ...] = (
    DroneModel("A2", "A2 Flight Controller", _N, aliases=("S800", "S900", "S1000"),
               note="This flight controller has no gimbal calibration command."),
    DroneModel("P330", "Phantom 1", _L),
    DroneModel("P330V", "Phantom 2 Vision", _L),
    DroneModel("P330Z", "Phantom 2 w/ Zenmuse H3-2D", _L),
    DroneModel("P330VP", "Phantom 2 Vision+", _L),
    DroneModel("WM610", "Inspire 1", _L),
    DroneModel("P3X", "Phantom 3 Professional", _L, aliases=("PH3PRO", "P3 Pro")),
    DroneModel("P3S", "Phantom 3 Advanced", _L, aliases=("PH3ADV", "P3 Adv")),
    DroneModel("MAT100", "Matrice 100", _L, aliases=("M100",)),
    DroneModel("P3C", "Phantom 3 Standard", _L, aliases=("PH3STD",)),
    DroneModel("MG1", "Agras MG-1", _L),
    DroneModel("WM325", "Phantom 3 4K", _L, aliases=("P3XW",)),
    DroneModel("WM330", "Phantom 4 Standard", _L, aliases=("P4", "PH4")),
    DroneModel("MAT600", "Matrice 600", _L, aliases=("M600",)),
    DroneModel("WM220", "Mavic Pro / Mavic Pro Platinum", _S, aliases=("MAVIC",)),
    DroneModel("WM620", "Inspire 2", _S),
    DroneModel("WM331", "Phantom 4 Pro", _S, aliases=("PH4PRO", "P4P")),
    DroneModel("MAT200", "Matrice 200", _S, aliases=("M200",)),
    DroneModel("MG1S", "Agras MG-1S", _S),
    DroneModel("WM332", "Phantom 4 Advanced", _S, aliases=("PH4ADV", "P4A")),
    DroneModel("WM100", "Spark", _S, _T, aliases=("SPARK",)),
    DroneModel("WM230", "Mavic Air", _S, _T, aliases=("MAVAIR", "Mavic Air 1")),
    DroneModel("WM335", "Phantom 4 Pro V2", _S, aliases=("P4P V2",)),
    DroneModel("WM240", "Mavic 2 Pro / Zoom", _S, _T, aliases=("M2P", "M2Z", "Mavic 2 Zoom")),
    DroneModel("WM245", "Mavic 2 Enterprise", _S, aliases=("M2E",)),
    DroneModel("WM246", "Mavic 2 Enterprise Dual", _S, aliases=("M2ED",)),
    DroneModel("WM160", "Mavic Mini / DJI Mini 2 / DJI Mini SE", _S, _C,
               aliases=("MMINI", "Mavic Mini 1", "Mini 1", "Mini SE"),
               note="Mini 2 and Mini SE use the Mavic Mini code, WM160."),
    DroneModel("WM231", "Mavic Air 2", _S, _C, aliases=("MAVAIR2", "Air 2")),
    DroneModel("WM232", "Mavic Air 2S", _S, aliases=("MAVAIR2S", "Air 2S")),
    DroneModel("WM260", "Mavic 3", _S, aliases=("MAV3",), bulk_option=True,
               note="If no serial port appears, switch the connection type to USB bulk."),
    DroneModel("MINI3", "DJI Mini 3", _W, _T, aliases=("WM163",), boot_window=True,
               note="The serial port only exists for about 10 seconds after power-on, so "
                    "Auto-Wait for Boot is switched on. This is the Mini 3, not the Mini 3 Pro."),
    DroneModel("AIR3", "DJI Air 3", _W, _T, aliases=("WA233",), bulk=True, bulk_option=True,
               note="Connects over USB bulk, so no COM port is needed."),
)

BY_CODE = {model.code: model for model in MODELS}
BY_CODE["WM163"] = BY_CODE["MINI3"]
BY_CODE["WA233"] = BY_CODE["AIR3"]
