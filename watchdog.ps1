$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$flag = Join-Path $root "data\stopped.flag"
$log = Join-Path $root "data\watchdog.log"
$pidFile = Join-Path $root "data\watchdog.pid"

$mutex = New-Object System.Threading.Mutex($false, "Global\OKXRadarWatchdog")
if (-not $mutex.WaitOne(0)) {
    exit
}

try {
    Set-Content -LiteralPath $pidFile -Value $PID -Encoding ascii
    $failures = 0
    while (-not (Test-Path $flag)) {
        $ok = $false
        try {
            $r = Invoke-RestMethod "http://127.0.0.1:8770/api/health" -TimeoutSec 6
            $ok = [bool]$r.ok
        } catch {
            $ok = $false
        }
        if ($ok) {
            $failures = 0
        } else {
            $failures++
        }
        if ($failures -ge 3 -and -not (Test-Path $flag)) {
            $pythonw = (Get-Command pythonw.exe -ErrorAction SilentlyContinue).Source
            if (-not $pythonw) { $pythonw = "python.exe" }
            Start-Process -FilePath $pythonw -ArgumentList "run.py --no-browser" -WorkingDirectory $root -WindowStyle Hidden
            Add-Content -LiteralPath $log -Value "$(Get-Date -Format s) watchdog restart (health failed 3x)"
            $failures = 0
            Start-Sleep -Seconds 15
        }
        Start-Sleep -Seconds 30
    }
} finally {
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    try { $mutex.ReleaseMutex() } catch {}
}
