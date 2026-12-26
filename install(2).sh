#!/usr/bin/env bash
# Usage: bash install.sh            (install)
#        bash install.sh uninstall  (remove the app; keeps ~/DroidDesk)
set -e
APP="$HOME/.local/share/droiddesk"
ENTRY="$HOME/.local/share/applications/droiddesk.desktop"

if [ "$1" = "uninstall" ]; then
    rm -rf "$APP" "$ENTRY"
    echo "DroidDesk removed."
    exit 0
fi

if command -v pacman >/dev/null; then
    sudo pacman -S --needed android-tools scrcpy pyside6 android-udev python-evdev
elif command -v dnf >/dev/null; then
    sudo dnf install android-tools python3-pyside6 python3-evdev || true
elif command -v apt >/dev/null; then
    sudo apt update
    sudo apt install adb python3-pyside6.qtwidgets python3-evdev || true
fi

ver=$(scrcpy --version 2>/dev/null | awk 'NR==1{print $2}')
if [ "${ver%%.*}" -lt 2 ] 2>/dev/null || [ -z "$ver" ]; then
    echo "scrcpy 2.0 or newer is required: https://github.com/Genymobile/scrcpy"
    exit 1
fi
python3 -c "import PySide6" || { echo "PySide6 is missing: pip install PySide6 (in a venv)"; exit 1; }

mkdir -p "$APP" "$(dirname "$ENTRY")"
cp "$(dirname "$0")/droiddesk.py" "$(dirname "$0")/gaming.py" "$(dirname "$0")/icon.svg" "$APP/"
cat > "$ENTRY" <<EOF
[Desktop Entry]
Type=Application
Name=DroidDesk
Comment=Mirror and control your Android phone
Exec=python3 "$APP/droiddesk.py"
Icon=$APP/icon.svg
Categories=Utility;
EOF
echo "Done. Open DroidDesk from your app menu, or run: python3 $APP/droiddesk.py"
