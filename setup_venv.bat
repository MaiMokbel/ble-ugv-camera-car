@echo off
REM === One-time setup: creates .venv and installs bleak ===
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python not found. Install Python from python.org and tick "Add to PATH".
        pause
        exit /b 1
    )
)

echo.
echo Upgrading pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip

echo.
echo Installing bleak (normal server)...
".venv\Scripts\python.exe" -m pip install bleak
if errorlevel 1 (
    echo.
    echo Normal server failed - trying mirror server...
    ".venv\Scripts\python.exe" -m pip install bleak -i https://mirrors.aliyun.com/pypi/simple/ --trusted-host mirrors.aliyun.com
)

echo.
".venv\Scripts\python.exe" -c "import bleak; print('=== SUCCESS: bleak installed. Now double-click run_car.bat ===')"
if errorlevel 1 (
    echo === FAILED: switch to your phone hotspot / turn off VPN, then run this file again ===
)
pause
