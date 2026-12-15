@echo off
setlocal
set "errorlevel="
set "project=/home/node/.openclaw/workspace/work/dota2-timing"
set "local="
if /i "%~1"=="--with-local" set "local=--with-local"
if not "%~1"=="" if not defined local exit /b 2
if not "%~2"=="" exit /b 2
echo Opening the offline Dota 2 review center. Keep this window open. Press Ctrl+C to stop.
"%SystemRoot%\System32\wsl.exe" -d Ubuntu --cd %project% --exec /usr/bin/env PYTHONPATH=src .venv/bin/python scripts/review_casebook.py center --port 0 --open-windows %local%
if not errorlevel 1 exit /b 0
echo Could not open the review center. See docs/carry-integration.md.
pause
exit /b 1
