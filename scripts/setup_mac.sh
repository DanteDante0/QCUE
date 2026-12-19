#!/bin/bash
set -e
echo "=== Configuring QCue on macOS (11+ Intel / Apple Silicon) ==="
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR/.."

if ! command -v brew >/dev/null 2>&1; then
    echo "Error: Homebrew is required. Install it from https://brew.sh and re-run."
    exit 1
fi

BREW_PREFIX="$(brew --prefix)"

# Install GStreamer (with CoreAudio/VideoToolbox plugins), PyGObject, and FFmpeg
brew install python@3.12 gstreamer pygobject3 ffmpeg

PYTHON_BIN="${BREW_PREFIX}/bin/python3.12"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(command -v python3)"
fi

"$PYTHON_BIN" -m venv --system-site-packages .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Ensure PyGObject (gi) is available in this venv's Python version
if ! python3 -c "import gi; gi.require_version('Gst', '1.0')" 2>/dev/null; then
    export PKG_CONFIG_PATH="${BREW_PREFIX}/lib/pkgconfig:${BREW_PREFIX}/share/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"
    pip install PyGObject
fi

chmod +x scripts/start_mac.sh main.py
echo "=== macOS Setup Complete. Run ./scripts/start_mac.sh or double-click Start QCue.command to launch QCue ==="
