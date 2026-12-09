# Capture the client's startup log so the failing stage can be identified.
# Usage: powershell -ExecutionPolicy Bypass -File tools\capture_log.ps1
#        powershell -ExecutionPolicy Bypass -File tools\capture_log.ps1 -Apk "D:\crackMT2\base.apk" -Seconds 90
param(
    [string]$Apk = "",
    [int]$Seconds = 60,
    [string]$Adb = "D:\platform-tools\adb.exe"
)

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Out = Join-Path $Root 'out'
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$LogPath = Join-Path $Out ('logcat_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.txt')

$devices = & $Adb devices
Write-Host $devices
if ($devices -notmatch 'device$' -and ($devices -split "`n" | Where-Object { $_ -match "`tdevice" }).Count -eq 0) {
    Write-Host 'NO DEVICE. 手机开开发者模式 + USB 调试, 数据线连上, 手机上点"允许调试".'
    exit 1
}

if ($Apk) {
    Write-Host "install $Apk"
    & $Adb uninstall com.locojoy.mt2.mi 2>$null | Out-Null
    & $Adb install -r $Apk
}

Write-Host 'clear log'
& $Adb logcat -c

Write-Host 'launch'
& $Adb shell am start -n com.locojoy.mt2.mi/com.locojoy.sdk.SplashActivity

Write-Host "capture ${Seconds}s -> $LogPath"
$p = Start-Process -FilePath $Adb -ArgumentList @('logcat', '-v', 'time') -RedirectStandardOutput $LogPath -PassThru -NoNewWindow
Start-Sleep -Seconds $Seconds
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue

$hits = Select-String -Path $LogPath -Pattern 'Unity|Locojoy|SDKCallBack|socket|Socket|connect|Connect|http|wss|exception|Exception|fail' -SimpleMatch:$false
Write-Host "lines=$((Get-Content $LogPath | Measure-Object -Line).Lines)  matched=$($hits.Count)"
Write-Host "log: $LogPath"
$hits | Select-Object -Last 60 | ForEach-Object { $_.Line }
