@echo off
setlocal
cd /d "%~dp0\.."

echo === Configuring QCue on Windows ===
where python >nul 2>nul
if errorlevel 1 (
    echo Error: Python 3.12+ is required. Install it from https://www.python.org/downloads/ and re-run.
    pause
    exit /b 1
)

if not exist ".venv" (
    python -m venv .venv
)
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
pip install -r requirements.txt

where gst-launch-1.0 >nul 2>nul
if errorlevel 1 (
    echo.
    echo Note: GStreamer was not found on PATH.
    echo For audio/video playback, install the GStreamer MSVC runtime from https://gstreamer.freedesktop.org/download/
    echo and add its bin folder to PATH.
)

echo === Windows Setup Complete. Double-click "Start QCue.bat" to launch QCue ===
pause
