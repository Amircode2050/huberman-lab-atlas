@echo off
title Huberman Lab Atlas
cd /d "%~dp0"

echo.
echo   Huberman Lab Atlas
echo   ------------------
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo   Python was not found on PATH.
  echo   Install Python 3.9+ from https://www.python.org/downloads/
  echo   and tick "Add Python to PATH" during setup.
  echo.
  pause
  exit /b 1
)

python -c "import fastembed, numpy" >nul 2>&1
if errorlevel 1 (
  echo   Installing dependencies (first run only)...
  python -m pip install -r requirements.txt --quiet
  echo.
)

python huberman_agent.py
pause
