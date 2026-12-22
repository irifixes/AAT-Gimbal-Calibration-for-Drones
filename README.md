# AAT gimbal engine

Calibrates DJI drone gimbals over USB after a repair. It is a free command-line program under GPL-3.0-or-later, and it
needs nothing else to work.

> This is an unofficial repair tool. It is not made or endorsed by DJI, and support varies by model and firmware.

## Use

```bash
pip install -r requirements.txt
cd src
python -m aat_gimbal_engine models                       # supported drones and their codes
python -m aat_gimbal_engine calibrate WM160              # waits for the drone, then runs both steps
python -m aat_gimbal_engine calibrate WM160 --port COM3 --step JointCoarse
python -m aat_gimbal_engine calibrate WM160 --demo normal   # a pretend drone
```

Take off the propellers and the gimbal cover first, and keep hands clear while the gimbal moves. Afterwards, run Auto
Calibration in DJI Fly or DJI GO 4. Exit code 0 means that the gimbal confirmed every step, and 3 that it did not.

On Windows, the USB drivers come with DJI Assistant 2. Quit that program before calibrating.

## Build one file

```bash
pip install -r requirements.txt pyinstaller
pyinstaller engine.spec
```

This makes `dist/aat-gimbal-engine`, or `.exe` on Windows.

## Use it from another program

`aat-gimbal-engine serve` reads one JSON object per line on stdin and answers on stdout in the same way. Every request
has an `id`, which its answers repeat. The last answer has `"done": true`. The engine stops when stdin closes.

| `cmd` | Other fields | Answer |
|---|---|---|
| `hello` | | `protocol`, `version`, `models`, `scenarios`, `pause`, `settle` |
| `scan` | `bulk` (optional) | `ports`, `bulk` |
| `identify` | `port` | `model`, `reported`, `problem` |
| `calibrate` | `model`, `steps`, and `port`, `bulk`, `wait`, `settle` or `demo` | `event` lines, then `results`, `stopped` or `error` |
| `cancel` | | Ends the running calibration |
| `quit` | | Ends the engine |

## Supported drones

| Drone | Code | Calibration | Status |
|---|---|---|---|
| A2 Flight Controller | `A2` | Not available | No calibration command |
| Phantom 1 | `P330` | Step 1 only | Not verified on this model yet |
| Phantom 2 Vision | `P330V` | Step 1 only | Not verified on this model yet |
| Phantom 2 w/ Zenmuse H3-2D | `P330Z` | Step 1 only | Not verified on this model yet |
| Phantom 2 Vision+ | `P330VP` | Step 1 only | Not verified on this model yet |
| Inspire 1 | `WM610` | Step 1 only | Not verified on this model yet |
| Phantom 3 Professional | `P3X` | Step 1 only | Not verified on this model yet |
| Phantom 3 Advanced | `P3S` | Step 1 only | Not verified on this model yet |
| Matrice 100 | `MAT100` | Step 1 only | Not verified on this model yet |
| Phantom 3 Standard | `P3C` | Step 1 only | Not verified on this model yet |
| Agras MG-1 | `MG1` | Step 1 only | Not verified on this model yet |
| Phantom 3 4K | `WM325` | Step 1 only | Not verified on this model yet |
| Phantom 4 Standard | `WM330` | Step 1 only | Not verified on this model yet |
| Matrice 600 | `MAT600` | Step 1 only | Not verified on this model yet |
| Mavic Pro / Mavic Pro Platinum | `WM220` | Steps 1 and 2 | Not verified on this model yet |
| Inspire 2 | `WM620` | Steps 1 and 2 | Not verified on this model yet |
| Phantom 4 Pro | `WM331` | Steps 1 and 2 | Not verified on this model yet |
| Matrice 200 | `MAT200` | Steps 1 and 2 | Not verified on this model yet |
| Agras MG-1S | `MG1S` | Steps 1 and 2 | Not verified on this model yet |
| Phantom 4 Advanced | `WM332` | Steps 1 and 2 | Not verified on this model yet |
| Spark | `WM100` | Steps 1 and 2 | Confirmed working by the protocol project |
| Mavic Air | `WM230` | Steps 1 and 2 | Confirmed working by the protocol project |
| Phantom 4 Pro V2 | `WM335` | Steps 1 and 2 | Not verified on this model yet |
| Mavic 2 Pro / Zoom | `WM240` | Steps 1 and 2 | Confirmed working by the protocol project |
| Mavic 2 Enterprise | `WM245` | Steps 1 and 2 | Not verified on this model yet |
| Mavic 2 Enterprise Dual | `WM246` | Steps 1 and 2 | Not verified on this model yet |
| Mavic Mini / DJI Mini 2 / DJI Mini SE | `WM160` | Steps 1 and 2 | Reported working by other repairers |
| Mavic Air 2 | `WM231` | Steps 1 and 2 | Reported working by other repairers |
| Mavic Air 2S | `WM232` | Steps 1 and 2 | Not verified on this model yet |
| Mavic 3 | `WM260` | Steps 1 and 2 | Not verified on this model yet |
| DJI Mini 3 | `MINI3` | Steps 1 and 2 | Confirmed working by the protocol project |
| DJI Air 3 | `AIR3` | Steps 1 and 2 | Confirmed working by the protocol project |

"Confirmed" means that dji-firmware-tools lists the model as tested or reported working. Mini 3 Pro is a different
drone from Mini 3 and is not supported.

## Test

```bash
pip install pytest
python -m pytest
```

## Licence and credits

GPL-3.0-or-later. The protocol work is by Mefistotelis and the Original Gangsters in
[dji-firmware-tools](https://github.com/o-gs/dji-firmware-tools). See `THIRD_PARTY_NOTICES.md`.

Versions 1.0.0 to 1.2.0 of the desktop app, which were published here under the same licence, are in this repository's
history under their tags.
