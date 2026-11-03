$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$desktop = [Environment]::GetFolderPath("Desktop")
$ws = New-Object -ComObject WScript.Shell
$wscript = Join-Path $env:WINDIR "System32\wscript.exe"
$icon = Join-Path $root "assets\radar.ico"

$items = @(
    @{ Name = "链币雷达"; Vbs = "启动雷达.vbs"; Desc = "启动链币雷达监控台" },
    @{ Name = "停止链币雷达"; Vbs = "停止雷达.vbs"; Desc = "停止链币雷达后台服务" }
)

foreach ($item in $items) {
    $lnkPath = Join-Path $desktop ($item.Name + ".lnk")
    $lnk = $ws.CreateShortcut($lnkPath)
    $lnk.TargetPath = $wscript
    $lnk.Arguments = '"' + (Join-Path $root $item.Vbs) + '"'
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation = "$icon,0"
    $lnk.Description = $item.Desc
    $lnk.Save()
    Write-Host "created: $lnkPath"
}
