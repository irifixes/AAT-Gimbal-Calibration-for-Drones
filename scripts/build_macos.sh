#!/bin/bash
# Builds the Mac app and its .dmg. Used by CI, and works on any Mac with
# Python 3.10 or newer:  bash scripts/build_macos.sh
# An optional argument names the .dmg (default: AAT-Gimbal-Calibration-macOS).
set -euo pipefail
cd "$(dirname "$0")/.."
DMG="${1:-AAT-Gimbal-Calibration-macOS}"
APP="dist/AAT Gimbal Calibration.app"

if [ -z "${CI:-}" ]; then
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip install --quiet -r requirements-dev.txt
fi

python -m pytest -q
python -m PyInstaller --noconfirm --clean packaging/macos.spec
"$APP/Contents/MacOS/AAT Gimbal Calibration" --self-test

STAGE="$(mktemp -d)"
ditto "$APP" "$STAGE/AAT Gimbal Calibration.app"
ln -s /Applications "$STAGE/Applications"
# hdiutil sometimes reports "Resource busy" on busy machines
for attempt in 1 2 3; do
  hdiutil create -volname "AAT Gimbal Calibration" -srcfolder "$STAGE" -ov -format UDZO "dist/$DMG.dmg" && break
  [ "$attempt" = 3 ] && exit 1
  sleep 5
done
rm -rf "$STAGE"

# Let a copy of the app update itself from the .dmg, then test what it installed
TRY="$(mktemp -d)"
COPY="$TRY/AAT Gimbal Calibration.app"
ditto "$APP" "$COPY"
touch "$COPY/Contents/Resources/old-copy"
"$COPY/Contents/MacOS/AAT Gimbal Calibration" --self-test-update "$PWD/dist/$DMG.dmg" "$TRY/report.json" || true
for _ in $(seq 60); do [ -s "$TRY/report.json" ] && break; sleep 2; done
cat "$TRY/report.json"
if grep -q FAILED "$TRY/report.json" || [ -e "$COPY/Contents/Resources/old-copy" ]; then
  echo "The app could not update itself"; exit 1
fi
rm -rf "$TRY"
echo "Built dist/$DMG.dmg"
