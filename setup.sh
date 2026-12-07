#!/bin/bash
set -e
echo "=== Configuring ShowCue Appliance on Linux Mint Xfce ==="
sudo apt-get -o DPkg::Lock::Timeout=120 update
sudo apt-get -o DPkg::Lock::Timeout=120 install -y python3-venv python3-dev build-essential python3-gi \
    gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0 gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-pipewire \
    gstreamer1.0-libav gstreamer1.0-vaapi i965-va-driver mesa-va-drivers \
    libgl1-mesa-dev libasound2-dev libxcb-cursor0 ffmpeg cpufrequtils

python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
# Optional Cython acceleration (best-effort; skipped cleanly if Python 3.12+ build fails)
pip install "PyOpenGL_accelerate>=3.1.7" || echo "Note: PyOpenGL_accelerate skipped; using pure PyOpenGL + VBOs."

chmod +x start.sh main.py package.sh
echo "=== Setup Complete. Run ./start.sh or use Start ShowCue.desktop ==="
