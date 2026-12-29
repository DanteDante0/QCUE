#!/bin/bash
set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

# Detect Homebrew prefix (works on both Apple Silicon /opt/homebrew and Intel /usr/local)
if command -v brew >/dev/null 2>&1; then
    BREW_PREFIX="$(brew --prefix)"
elif [ -d "/opt/homebrew" ]; then
    BREW_PREFIX="/opt/homebrew"
else
    BREW_PREFIX="/usr/local"
fi

if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Running scripts/setup_mac.sh first..."
    ./scripts/setup_mac.sh
fi

find .venv -name '._*' -delete 2>/dev/null || true
source .venv/bin/activate

if ! python3 -c "import PyInstaller" >/dev/null 2>&1; then
    echo "Installing PyInstaller in .venv..."
    pip install pyinstaller
    find .venv -name '._*' -delete 2>/dev/null || true
fi

# Build on a native APFS temp directory so exFAT AppleDouble (._*) files
# cannot corrupt PyInstaller cleanup, framework symlinks, or codesign.
STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT
HOOK_FILE="$STAGE_DIR/qcue_rthook.py"

cat > "$HOOK_FILE" <<'EOF'
import os
import sys
from pathlib import Path

base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
for env_name, sub in (
    ("GI_TYPELIB_PATH", "girepository-1.0"),
    ("GST_PLUGIN_PATH", "gstreamer-1.0"),
    ("GST_PLUGIN_SYSTEM_PATH", "gstreamer-1.0"),
):
    candidate = base / sub
    if candidate.is_dir():
        cur = os.environ.get(env_name, "")
        os.environ[env_name] = f"{candidate}:{cur}" if cur else str(candidate)

lib_dirs = [str(base)]
for fallback in ("/opt/homebrew/lib", "/usr/local/lib"):
    if os.path.isdir(fallback):
        lib_dirs.append(fallback)
cur_dyld = os.environ.get("DYLD_FALLBACK_LIBRARY_PATH", "")
if cur_dyld:
    lib_dirs.append(cur_dyld)
os.environ["DYLD_FALLBACK_LIBRARY_PATH"] = ":".join(lib_dirs)
os.environ.setdefault("GST_DEBUG", "1")
EOF

ADD_DATA_ARGS=(
    "--add-data" "$(pwd)/fixtures:fixtures"
    "--add-data" "$(pwd)/core/osc_profiles.json:core"
)
ICON_ARGS=()
if [ -f "$(pwd)/QCue pixel tears icon.icns" ]; then
    cp "$(pwd)/QCue pixel tears icon.icns" "$STAGE_DIR/QCue.icns"
    ICON_ARGS+=("--icon" "$STAGE_DIR/QCue.icns")
fi
if [ -d "${BREW_PREFIX}/lib/girepository-1.0" ]; then
    ADD_DATA_ARGS+=("--add-data" "${BREW_PREFIX}/lib/girepository-1.0:girepository-1.0")
fi

# Stage GStreamer plugins WITHOUT GTK3/GTK4/Qt/Validate plugins, which load
# conflicting Objective-C/GUI frameworks and crash libqcocoa.dylib at startup.
if [ -d "${BREW_PREFIX}/lib/gstreamer-1.0" ]; then
    GST_STAGE="$STAGE_DIR/gstreamer-1.0"
    mkdir -p "$GST_STAGE"
    rsync -a \
        --exclude='libgstgtk*.dylib' \
        --exclude='libgstqt*.dylib' \
        --exclude='libgstvalidate*.dylib' \
        --exclude='validate' \
        "${BREW_PREFIX}/lib/gstreamer-1.0/" "$GST_STAGE/"
    ADD_DATA_ARGS+=("--add-data" "${GST_STAGE}:gstreamer-1.0")
fi

echo "=== Building standalone QCue.app for $(uname -m) (staging on APFS) ==="
pyinstaller \
    --noconfirm \
    --clean \
    --windowed \
    --name "QCue" \
    --workpath "$STAGE_DIR/work" \
    --distpath "$STAGE_DIR/dist" \
    --specpath "$STAGE_DIR" \
    --runtime-hook "$HOOK_FILE" \
    --hidden-import ui.main_window \
    --hidden-import ui.theme \
    --hidden-import gi \
    --hidden-import gi.repository.Gst \
    --hidden-import gi.repository.GLib \
    --hidden-import gi.repository.GObject \
    --hidden-import pythonosc \
    --hidden-import mido \
    --hidden-import rtmidi \
    --hidden-import pygame \
    --hidden-import core.joystick_engine \
    --hidden-import core.joystick_profiles \
    --hidden-import core.help_content \
    --hidden-import ui.help_dialog \
    --hidden-import ui.special_lx_panel \
    --hidden-import ui.access_panel \
    --hidden-import OpenGL \
    --exclude-module PySide6.QtWebEngineCore \
    --exclude-module PySide6.QtWebEngineWidgets \
    --exclude-module PySide6.QtPdf \
    --exclude-module PySide6.QtPdfWidgets \
    "${ICON_ARGS[@]}" \
    "${ADD_DATA_ARGS[@]}" \
    "$(pwd)/main.py"

APP_PATH="$STAGE_DIR/dist/QCue.app"
echo "=== Removing conflicting GTK/Qt/Validate plugins & re-signing on APFS ==="
rm -f "$APP_PATH"/Contents/Frameworks/gst_plugins/libgstgtk*.dylib \
      "$APP_PATH"/Contents/Frameworks/gst_plugins/libgstqt*.dylib \
      "$APP_PATH"/Contents/Frameworks/gst_plugins/libgstvalidate*.dylib \
      "$APP_PATH"/Contents/Frameworks/libgtk-3*.dylib \
      "$APP_PATH"/Contents/Frameworks/libgtk-4*.dylib \
      "$APP_PATH"/Contents/Resources/libgtk-3*.dylib \
      "$APP_PATH"/Contents/Resources/libgtk-4*.dylib
find "$APP_PATH" -name '._*' -delete 2>/dev/null || true
xattr -cr "$APP_PATH" 2>/dev/null || true
codesign -s - --force --deep "$APP_PATH"

mkdir -p dist
rm -rf dist/QCue dist/QCue.app
export COPYFILE_DISABLE=1
cp -R "$APP_PATH" dist/QCue.app

echo "=== Built dist/QCue.app ($(uname -m)) ==="
echo "Tip: if installing directly on this Mac, drag dist/QCue.app to /Applications."
echo "If copied across an exFAT drive or another Mac, run: xattr -cr /Applications/QCue.app"
