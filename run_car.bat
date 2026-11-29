@echo off
REM === Drive the car: uses the .venv made by setup_venv.bat ===
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup_venv.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" ble_drive.py
pause
