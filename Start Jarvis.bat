@echo off
rem Double-click to start Jarvis (HUD window, voice and "Hey Jarvis").
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist ".venv\Scripts\pythonw.exe" (
    echo Jarvis isn't installed yet. See README.md, "Setup".
    pause
    exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" jarvis.py %*
