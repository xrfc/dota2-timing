@echo off
setlocal
set "errorlevel="
set "wsl=%SystemRoot%\System32\wsl.exe"
set "project=/home/node/.openclaw/workspace/work/dota2-timing"
if /i "%~1"=="--check" goto :check
if not "%~1"=="" exit /b 2
echo Starting the four local review maps. Keep this window open. Press Ctrl+C to stop.
"%wsl%" -d Ubuntu --cd %project% --exec /usr/bin/env PYTHONPATH=src .venv/bin/python scripts/review_carry_maps.py serve --with-single --port 0 --open-windows
if not errorlevel 1 exit /b 0
echo Could not open the local maps. See docs/carry-integration.md or run this script with --check.
pause
exit /b 1
:check
"%wsl%" -d Ubuntu --cd %project% --exec /usr/bin/env PYTHONPATH=src .venv/bin/python scripts/review_carry_maps.py verify --with-single
exit /b %errorlevel%
