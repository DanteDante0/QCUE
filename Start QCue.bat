@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv" (
    echo Virtual environment not found. Running scripts\setup_win.bat first...
    call "scripts\setup_win.bat"
)

call ".venv\Scripts\activate.bat"
set GST_DEBUG=1
set PYTHONUNBUFFERED=1
python main.py %*
