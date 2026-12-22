@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" (
    echo Virtual environment not found. Running scripts\setup_win.bat first...
    call scripts\setup_win.bat
    if errorlevel 1 exit /b 1
)

call .venv\Scripts\activate.bat

python -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller in .venv...
    pip install pyinstaller
    if errorlevel 1 exit /b 1
)

set "ICON_ARG="
if exist "QCue pixel tears icon.ico" (
    set ICON_ARG=--icon "QCue pixel tears icon.ico"
)

echo === Building standalone QCue.exe for Windows ===
pyinstaller ^
    --noconfirm ^
    --clean ^
    --windowed ^
    --name "QCue" ^
    %ICON_ARG% ^
    --add-data "fixtures;fixtures" ^
    --hidden-import ui.main_window ^
    --hidden-import ui.theme ^
    --hidden-import gi ^
    --hidden-import gi.repository.Gst ^
    --hidden-import gi.repository.GLib ^
    --hidden-import gi.repository.GObject ^
    --hidden-import pythonosc ^
    --hidden-import mido ^
    --hidden-import rtmidi ^
    --hidden-import OpenGL ^
    --exclude-module PySide6.QtWebEngineCore ^
    --exclude-module PySide6.QtWebEngineWidgets ^
    --exclude-module PySide6.QtPdf ^
    --exclude-module PySide6.QtPdfWidgets ^
    main.py

if errorlevel 1 (
    echo Build failed.
    exit /b 1
)

echo === Built dist\QCue\QCue.exe ===
endlocal
