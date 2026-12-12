@echo off
setlocal
call :open_service 18780 arrival 831179a5680d23f9eebbb17fc460dafe079f782601b1659226a5ceca678c65d3
if errorlevel 1 goto :failed
call :open_service 18778 swing f542d12d53c2ca0f2ebf78c3c499af15be6ee9f9fa1e3dda594def7b9c9f78d9
if errorlevel 1 goto :failed
call :open_service 18776 whole f0964c086cb991ba61f245d3a895360e111b49860b5cb3c66cda04855828ee5b
if errorlevel 1 goto :failed
call :open_service 18774 single 74c60a01da336160c0c86c3fc6dc706f520c28f7399273492bedd6a67c4cca64
if errorlevel 1 goto :failed
call :open_service 18772 trade 4189cf3bb050ed8b90928a62565d89ed9e6a0ed07bc9a813133232f62bbb5cb8
if errorlevel 1 goto :failed
if /i "%~1"=="--check" exit /b 0
start "" "http://127.0.0.1:18780/"
exit /b 0
:open_service
set "review_port=%~1"
set "expected_catalog=%~3"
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
powershell.exe -NoProfile -NonInteractive -Command "try { $r=Invoke-WebRequest -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 3 ('http://127.0.0.1:%review_port%/catalog.json'); $r.RawContentStream.Position=0; $bytes=[Security.Cryptography.SHA256]::Create().ComputeHash($r.RawContentStream); if ([BitConverter]::ToString($bytes).Replace('-','') -eq '%expected_catalog%') { exit 0 } } catch {} ; exit 1"
exit /b %errorlevel%
:failed
echo Map on port %review_port% unavailable or wrong catalog. See docs/attack-arrival.md.
if /i not "%~1"=="--check" pause
exit /b 1
