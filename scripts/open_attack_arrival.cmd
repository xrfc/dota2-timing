@echo off
setlocal
call :open_service 18780 arrival
if errorlevel 1 goto :failed
call :open_service 18778 swing
call :open_service 18776 whole
call :open_service 18774 single
call :open_service 18772 trade
if /i "%~1"=="--check" exit /b 0
start "" "http://127.0.0.1:18780/"
exit /b 0
:open_service
set "review_port=%~1"
call :is_ready
if not errorlevel 1 exit /b 0
start "" /min "%SystemRoot%\System32\wsl.exe" -d Ubuntu --cd /home/node/.openclaw/workspace/work/dota2-timing --exec /usr/bin/env PYTHONPATH=src .venv/bin/python scripts/review_attack_arrival.py serve --map %~2
for /l %%i in (1,1,25) do (
    call :is_ready
    if not errorlevel 1 exit /b 0
    timeout /t 1 /nobreak >nul
)
exit /b 1
:is_ready
powershell.exe -NoProfile -NonInteractive -Command "try { $c=Invoke-RestMethod -TimeoutSec 3 ('http://127.0.0.1:%review_port%/catalog.json'); if ($c.cases.Count -gt 0) { exit 0 } } catch {} ; exit 1"
exit /b %errorlevel%
:failed
echo The local review map could not start. See docs/attack-arrival.md.
pause
exit /b 1
