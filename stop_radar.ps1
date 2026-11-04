$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$pidFile = Join-Path $root "data\radar.pid"
$watchdogPidFile = Join-Path $root "data\watchdog.pid"
$flag = Join-Path $root "data\stopped.flag"

# Tell the watchdog to stay down before killing the server.
Set-Content -LiteralPath $flag -Value "stopped" -Encoding ascii

$stopped = $false

# The PID file can be stale if a second launcher replaced the process.
# Kill the process that actually owns the dashboard port first.
$port = 8770
$urlFile = Join-Path $root "data\desktop_url.txt"
if (Test-Path $urlFile) {
    $url = (Get-Content $urlFile -Raw).Trim()
    if ($url -match ':(\d+)') { $port = [int]$Matches[1] }
}
Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
    ForEach-Object {
        Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue
        $stopped = $true
    }

if (Test-Path $pidFile) {
    $text = (Get-Content $pidFile -Raw).Trim()
    if ($text -match '^\d+$') {
        $radarPid = [int]$text
        $proc = Get-Process -Id $radarPid -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $radarPid -Force
            $stopped = $true
        }
    }
}

if (-not $stopped) {
    Get-CimInstance Win32_Process |
        Where-Object {
            $_.Name -match '^pythonw?\.exe$' -and
            $_.CommandLine -match 'run\.py' -and
            $_.CommandLine -match '--no-browser'
        } |
        ForEach-Object {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            $stopped = $true
        }
}

if (Test-Path $watchdogPidFile) {
    $text = (Get-Content $watchdogPidFile -Raw).Trim()
    if ($text -match '^\d+$') {
        Stop-Process -Id ([int]$text) -Force -ErrorAction SilentlyContinue
    }
}
Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match 'watchdog\.ps1' } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $watchdogPidFile -Force -ErrorAction SilentlyContinue
