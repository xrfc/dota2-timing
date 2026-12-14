"""Open only this local review instance, shared by the center and the maps."""

import secrets
import subprocess
from threading import Thread

WINDOWS_PROBE = r"""
$ErrorActionPreference='Stop'
$url='http://127.0.0.1:{PORT}{ENTRY}'
for ($i=0; $i -lt 6; $i++) {
    $request=[Net.WebRequest]::Create($url)
    $request.Method='HEAD'
    $request.Proxy=$null
    $request.AllowAutoRedirect=$false
    $request.Timeout=2000
    try {
        $response=$request.GetResponse()
    } catch [Net.WebException] {
        if ($_.Exception.Status -notin @([Net.WebExceptionStatus]::ConnectFailure,
                                        [Net.WebExceptionStatus]::Timeout)) { exit 1 }
        Start-Sleep -Milliseconds 300
        continue
    }
    try {
        if ([int]$response.StatusCode -ne 200 -or
            $response.Headers['X-Review-Instance'] -cne '{INSTANCE}') { exit 1 }
    } finally {
        $response.Close()
    }
    Start-Process -FilePath $url
    exit 0
}
exit 1
"""


def open_windows(server, *, entry, announce=print, run=None):
    """Open this instance through Windows loopback, then keep it in the foreground."""
    if entry not in ("/single/", "/"):
        raise ValueError("Unregistered local entry")
    # The marker distinguishes another local service on a colliding Windows port.
    # It is public and is not an access credential.
    marker = secrets.token_hex(16)
    server.review_instance = marker
    command = (
        WINDOWS_PROBE.replace("{PORT}", str(server.server_port))
        .replace("{INSTANCE}", marker)
        .replace("{ENTRY}", entry)
    )
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        try:
            launch = run or subprocess.run
            launch(
                [
                    "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe",
                    "-NoProfile",
                    "-NonInteractive",
                    "-Command",
                    command,
                ],
                timeout=20,
                check=True,
            )
        except (OSError, subprocess.SubprocessError) as error:
            raise ValueError("Windows 未确认本次复盘服务或无法打开浏览器。") from error
        announce("复盘已就绪。保留此窗口，结束时按 Ctrl+C。", flush=True)
        while worker.is_alive():
            worker.join(1)
        raise ValueError("复盘服务意外停止。")
    finally:
        if worker.is_alive():
            server.shutdown()
            worker.join()
