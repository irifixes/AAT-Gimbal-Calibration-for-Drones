# Third-party notices

AAT Gimbal Calibration for Drones is licensed under GPL-3.0-or-later (see `LICENSE`).

## Derived from

**dji-firmware-tools**, <https://github.com/o-gs/dji-firmware-tools>, GPL-3.0-or-later
Copyright (C) 2017-2018 Mefistotelis <mefistotelis@gmail.com>
Copyright (C) 2018 Original Gangsters

The packet format, checksums, gimbal calibration sequence and timings, Mini 3 boot handling and USB bulk
interface lookup in `src/aat_gimbal/core/` were rewritten for this app in 2026 from
`comm_og_service_tool.py`, `comm_serialtalk.py`, `comm_mkdupc.py` and `comm_dat2pcap.py`, as of commit
`6b89ce2bcc960508c0ac405f67a685f762e4d3de`. Files that contain derived work say so at the top.

## Bundled in the downloads

| Component | Licence |
|---|---|
| Python | PSF License |
| Qt and PySide6 | LGPL-3.0 |
| pySerial | BSD-3-Clause |
| PyUSB | BSD-3-Clause |
| libusb-package | Apache-2.0 |
| libusb | LGPL-2.1-or-later |
| psutil | BSD-3-Clause |
| certifi | MPL-2.0 |
| PyInstaller bootloader | GPL-2.0-or-later with an exception for bundled apps |

DJI and the drone names are trademarks of their owner. This project is not affiliated with or endorsed by DJI.
