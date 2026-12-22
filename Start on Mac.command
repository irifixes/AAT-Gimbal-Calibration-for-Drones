#!/bin/bash
# Double-click to run the app on a Mac. The first start installs what it needs
# into a private folder next to this file; nothing else on the Mac changes.
cd "$(dirname "$0")" || exit 1
fail() { echo; echo "$1"; echo; read -r -p "Press Return to close."; exit 1; }

PYTHON=""
for name in python3.13 python3.12 python3.11 python3.10 python3 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if "$name" -c 'import sys; sys.exit(not (3, 9) <= sys.version_info < (3, 14))' 2>/dev/null; then PYTHON="$name"; break; fi
done
[ -n "$PYTHON" ] || fail "Python 3 is needed. Accept the developer tools if macOS just offered them, or install Python 3.12 from python.org. Then double-click this file again."

if ! cmp -s requirements.txt .venv/installed.txt; then
  echo "Setting up for the first time. This takes a few minutes..."
  "$PYTHON" -m venv --clear .venv || fail "Could not create the app's private folder."
  .venv/bin/python -m pip install --quiet --upgrade pip || fail "Could not download. Check the internet connection."
  .venv/bin/python -m pip install --quiet -r requirements.txt || fail "Could not download. Check the internet connection."
  cp requirements.txt .venv/installed.txt
fi
echo "Starting AAT Gimbal Calibration. Keep this window open while you use the app."
.venv/bin/python run_app.py || fail "The app stopped with an error. The lines above say why."
