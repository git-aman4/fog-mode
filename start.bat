@echo off
REM Double-click to run the Fog Mode frontend.
REM Installs dependencies automatically the first time, then starts the dev server and opens the browser.
cd /d "%~dp0frontend"
if not exist node_modules (
  echo First run: installing dependencies, this can take a minute...
  call npm.cmd install
)
call npm.cmd run dev -- --open
pause
