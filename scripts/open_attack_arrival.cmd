@echo off
setlocal
set "errorlevel="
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
set "review_script=app.js"
set "expected_script="
set "expected_html="
if "%~2"=="arrival" set "expected_script=2766580035c49bfb0367bc82434a79c13b7dcf4a888e2d8012e38ba436b7c978"
if "%~2"=="swing" set "expected_script=e5ca0965432cb691ffa9895a713c0647531726ec9f418ee93fa1896f829b1268"
if "%~2"=="swing" set "expected_html=42ff2258a21e56acb91a31f6080e1363aaac850dd439230ce6c6ad4cfc03ce96"
if "%~2"=="whole" set "expected_script=abe68811a8928bdb351f968c58d97f06ea919690a1f0c335b3c2f4b375649c8a"
if "%~2"=="single" set "expected_script=2d71483a4cada21450e5b1fccee448fc572f48b456b869c2d2fb1059ce70e709"
if "%~2"=="trade" set "review_script=lane.js"
if "%~2"=="trade" set "expected_script=62e79a175f8fbd2775d47092d955f1b96aef9695621dca84a2e4484e8b2fb4ab"
if not defined expected_script exit /b 1
call :is_ready
if errorlevel 2 exit /b 1
if not errorlevel 1 exit /b 0
start "" /min "%SystemRoot%\System32\wsl.exe" -d Ubuntu --cd /home/node/.openclaw/workspace/work/dota2-timing --exec /usr/bin/env PYTHONPATH=src .venv/bin/python scripts/review_attack_arrival.py serve --map %~2
for /l %%i in (1,1,25) do (
    call :is_ready
    if errorlevel 2 exit /b 1
    if not errorlevel 1 exit /b 0
    timeout /t 1 /nobreak >nul
)
exit /b 1
:is_ready
rem Only a failed connection to the catalog permits starting or polling a service.
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $base='http://127.0.0.1:%review_port%'; function Confirm-MapAsset([string]$asset, [string]$expected) { try { $r=Invoke-WebRequest -UseBasicParsing -MaximumRedirection 0 -TimeoutSec 3 -Uri ($base+$asset); $r.RawContentStream.Position=0; $sha=[Security.Cryptography.SHA256]::Create(); try { $bytes=$sha.ComputeHash($r.RawContentStream) } finally { $sha.Dispose() } } catch { if ($asset -eq '/catalog.json' -and $_.Exception.Status -eq [Net.WebExceptionStatus]::ConnectFailure) { exit 10 }; Write-Host ('Cannot verify '+$base+$asset); exit 2 }; if ($r.StatusCode -ne 200 -or [BitConverter]::ToString($bytes).Replace('-','') -ne $expected) { if ($asset -eq '/catalog.json') { Write-Host ('Wrong map catalog at '+$base+$asset) } else { Write-Host ('Outdated or unexpected map UI at '+$base+$asset) }; exit 2 } }; Confirm-MapAsset '/catalog.json' '%expected_catalog%'; Confirm-MapAsset '/%review_script%' '%expected_script%'; if ('%expected_html%') { Confirm-MapAsset '/' '%expected_html%' }; exit 0"
set "probe_status=%errorlevel%"
if "%probe_status%"=="0" exit /b 0
if "%probe_status%"=="10" exit /b 1
exit /b 2
:failed
echo Map on port %review_port% unavailable or outdated. Existing services were not stopped. See docs/attack-arrival.md.
if /i not "%~1"=="--check" pause
exit /b 1
