@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo .venv not found - run setup_venv.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -c "import PySide6, pyqtgraph" 2>nul || ".venv\Scripts\pip.exe" install -r GUI\requirements.txt
".venv\Scripts\python.exe" GUI\app.py %*
if errorlevel 1 pause
