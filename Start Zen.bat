@echo off
rem Double-click to start Zen (HUD window, voice and "Hey Zen").
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\pythonw.exe" (
    echo Zen isn't installed yet. See README.md, "Setup".
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" zen.py %*
