#!/bin/bash
set -e
echo "=== Configuring QCue on macOS (11+ Intel / Apple Silicon) ==="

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

chmod +x start_mac.sh main.py
echo "=== macOS Setup Complete. Run ./start_mac.sh to launch QCue ==="
