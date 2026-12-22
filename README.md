# AAT Gimbal Calibration for Drones

Calibrate a DJI gimbal after a repair or replacement, from one desktop app. There is no Python, PySerial,
7-Zip or command line to set up.

![The app after a demo calibration](docs/screenshot-main.png)
![Troubleshooting](docs/screenshot-troubleshooting.png)

The app opens with an 18-second animation. Click it or press a key to skip. It already looks for a drone meanwhile.

Plug in a drone and the app says **DJI drone connected**, asks the drone for its model, and walks you through the
calibration one step at a time.

![The window that pops up when a drone is connected](docs/screenshot-connected.png)

The app runs the two factory routines that technicians usually start by hand with `comm_og_service_tool.py`:
**Joint Coarse**, then **Linear Hall**.

> This is an unofficial repair tool. It is not made or endorsed by DJI, and support varies by model and firmware.

## Install

Download the file for your computer from the
[latest release](https://github.com/irifixes/AAT-Gimbal-Calibration-for-Drones/releases/latest).

### Windows 10 or 11 (64-bit)

1. Download `AAT-Gimbal-Calibration-Windows.exe` and run it. If a `-Setup.exe` is listed too, it installs the
   same app with a Start menu entry and an optional desktop shortcut.
2. The app is not code-signed, so SmartScreen may warn you. Choose **More info**, then **Run anyway**.
3. Install [DJI Assistant 2](https://www.dji.com/downloads/softwares/dji-assistant-2-consumer-drones-series) once
   for its USB drivers. Phantom, Inspire and Matrice owners need the edition for their series. Quit it before
   calibrating.

### Run it on a Mac without a download

Double-click `Start on Mac.command` in this folder. The first start takes a few minutes, because it fetches what the
app needs. If macOS offers to install developer tools, accept, then double-click it again. If macOS blocks the file, go
to **System Settings > Privacy & Security** and choose **Open Anyway**.

### macOS (13 or later)

1. Download `AAT-Gimbal-Calibration-macOS.dmg` (M1 or newer), or `AAT-Gimbal-Calibration-macOS-Intel.dmg`.
2. Open it and drag the app to **Applications**.
3. The app is not notarized, so macOS blocks the first launch. **Right-click the app, choose Open, then Open**.
   On macOS 15 and later, try to open it once, then go to **System Settings > Privacy & Security** and choose
   **Open Anyway**.

## Use

1. Take off the propellers and gimbal cover. Put the drone on a level surface.
2. Open the app and leave it in **Live** mode. Connect the drone with a data-capable USB cable and power it on.
3. In the window that pops up, check the model. If the drone does not report it, choose it yourself.
4. Press **Start Step 1**. When it is done, press **Start Step 2**.
5. Disconnect USB and run **Auto Calibration** in DJI Fly or DJI GO 4.

| Step | What the gimbal does | When to run it |
|---|---|---|
| 1. Joint Coarse, about 15 s | Swings to the ends of its travel, then finds its center | After fitting or repairing a gimbal, or when the camera sits crooked |
| 2. Linear Hall, about 30 to 55 s | Moves slowly through every position to calibrate its Hall sensors | After every Step 1 |

**Run Both Steps Automatically** does the same without stopping in between.

**Mini 3** only offers its serial port for about 10 seconds after power-on. Leave the app
open, connect the cable, then power the drone on. If the port is missed, use **Auto-Wait for Boot**: press **Start
Step by Step** first, then power the drone on.

**Air 3** uses USB bulk, so there is no port to choose.

**Live** changes the calibration stored in the drone. **Demo** runs everything against a pretend drone, including
common failures, and never touches USB.

### USB drivers

A Mac needs none. Windows gets them from DJI Assistant 2; DJI owns those drivers, so they cannot be included here. The
app tells you when the driver is missing and links to the download.

### Results

| Badge | Meaning |
|---|---|
| Success | The gimbal itself reported that every step finished |
| Warning | The time passed without that report. Common on some models: if the gimbal moved, finish in the DJI app |
| Error | Calibration did not run or was cut off. The Troubleshooting tab shows the fix |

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

The first status means that dji-firmware-tools lists the model as tested or reported working. The codes `MINI3`
and `AIR3` are the same as `WM163` and `WA233` there. Mini 3 Pro is a different drone and is not supported.

## Troubleshooting

| Problem | What to do |
|---|---|
| Access denied, or port in use | Quit DJI Assistant 2 fully, replug the drone, then try Run as administrator on Windows |
| No port, "Bulk Interface" or unknown device | Install DJI Assistant 2 for its drivers, restart the PC, use a data cable |
| "Unrecognized response to calibration command" | Normal on many models. Let the gimbal finish, then check in the DJI app |
| No answer from the drone | Check the model and port, let the drone finish starting, reseat the gimbal cables |
| Mini 3 start-up window missed | Power off, press the calibration button first, then power on. It can take more than one try |
| Code 40011 in DJI Fly | Restart, run Auto Calibration, check that the gimbal sits straight, repeat both steps |

Code 40011 comes from DJI Fly and never over USB, so the app cannot detect it. Type it into the search box on the
Troubleshooting tab. If it stays while the gimbal works, the replacement part may not match the aircraft. This app
does not change serial numbers or pairing data.

## Release a new version

Updates go `v1.0.0`, `v1.1.0`, `v1.2.0` and so on. Commit the changes, then push a tag with the next number:

```bash
git tag v1.1.0
git push origin v1.1.0
```

The repository must stay public for the update check to work.

Every installed copy checks for a newer release when it starts. **Update Now** downloads it, checks it against the
SHA-256 that GitHub publishes, installs it and opens the app again. Versions before 1.2.0 only link to the download page.

GitHub Actions tests and builds the Windows and Mac apps, then publishes them on the Releases page. It takes the
version from the tag and tells the app which repository to check for updates. To build without releasing, open
**Actions > Build and release > Run workflow**.

## Develop

Python 3.9 or newer:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python run_app.py
python -m pytest
```

| Path | Contents |
|---|---|
| `src/aat_gimbal/core/` | DUML packets, calibration engine, ports, simulator, error help, update check |
| `src/aat_gimbal/ui/` | The PySide6 interface |
| `assets/splash/` | Layers of the opening animation, cut from the artwork by `scripts/make_splash.py` |
| `packaging/` | PyInstaller specs and the Inno Setup script |
| `scripts/` | Build scripts, also used by CI, and the icon generator |

Local builds: `bash scripts/build_macos.sh` on a Mac, `scripts\build_windows.ps1` on Windows. A finished build can
check itself with `--self-test`.

## Licence and credits

GPL-3.0-or-later. The protocol work is by Mefistotelis and the Original Gangsters in
[dji-firmware-tools](https://github.com/o-gs/dji-firmware-tools). See `THIRD_PARTY_NOTICES.md`.
