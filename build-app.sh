#!/bin/sh
# Build a stand-alone app with PyInstaller: dist/Retro Launcher.app on macOS,
# dist/retro-launcher/ on Linux. (Windows: build-app.bat.)
#   ./build-app.sh --install   on macOS, also install it as /Applications/myapps/Retro Launcher.app
#                              (where Chris's own Mac apps live; RETRO_APPS_DIR changes it)
cd "$(dirname "$0")" || exit 1
[ -x .venv/bin/python ] || { python3 -m venv .venv && .venv/bin/pip install -q -e .; }
.venv/bin/pip install -q pyinstaller || exit 1
NAME=retro-launcher
[ "$(uname -s)" = Darwin ] && NAME="Retro Launcher"
ICON=retro_launcher/assets/icon.png
[ "$(uname -s)" = Darwin ] && ICON=retro_launcher/assets/icon.icns
.venv/bin/pyinstaller --noconfirm --clean --windowed --name "$NAME" --icon "$ICON" \
    --osx-bundle-identifier com.geekychris.retrolauncher \
    --add-data "retro_launcher/assets:retro_launcher/assets" \
    --add-data "retro_launcher/systems:retro_launcher/systems" launch.py
if [ "${1:-}" = --install ] && [ "$(uname -s)" = Darwin ]; then
    APPS="${RETRO_APPS_DIR:-/Applications/myapps}"
    mkdir -p "$APPS" || exit 1
    rm -rf "$APPS/Retro Launcher.app"
    ditto "dist/Retro Launcher.app" "$APPS/Retro Launcher.app" || exit 1
    # older installs would shadow it in Spotlight and Launchpad
    for old in "/Applications/Retro Launcher.app" "$HOME/Applications/Retro Launcher.app"; do
        [ "$old" = "$APPS/Retro Launcher.app" ] || rm -rf "$old"
    done
    echo "installed $APPS/Retro Launcher.app"
fi
