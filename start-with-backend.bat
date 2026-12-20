@echo off
REM Double-click to run the backend API (port 8000) and the frontend together.
REM Needs Python once: python -m pip install -r requirements-dev.txt
cd /d "%~dp0"
start "Fog Mode API" cmd /k python backend_local\dev_server.py
cd /d "%~dp0frontend"
if not exist node_modules (
  echo First run: installing dependencies, this can take a minute...
  call npm.cmd install
)
call npm.cmd run dev -- --open
pause
