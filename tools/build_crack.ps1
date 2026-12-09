# Rebuild + inject case-collided resources + align + sign the cracked APK.
# Usage: powershell -ExecutionPolicy Bypass -File tools\build_crack.ps1
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Apktool = Join-Path $Root 'tools\apktool-cli-2.11.1.jar'
$Bt = Join-Path $Root 'tools\bt\android-14'
$Keystore = Join-Path $Root 'mt2crack.keystore'
$Src = Join-Path $Root 'client-src'
$Build = Join-Path $Root 'build'
$Dist = Join-Path $Root 'dist'
$Unsigned = Join-Path $Build 'crack_unsigned.apk'
$Injected = Join-Path $Build 'crack_injected.apk'
$Aligned = Join-Path $Build 'crack_aligned.apk'
$Final = Join-Path $Dist 'MT2_2.10.1_crack.apk'

New-Item -ItemType Directory -Force -Path $Build, $Dist | Out-Null

Write-Host '[1/5] apktool build'
& java -jar $Apktool b $Src -o $Unsigned
if ($LASTEXITCODE -ne 0) { throw 'apktool build failed' }

Write-Host '[2/5] inject case-collided resources (res/Hi.png, res/IN.xml)'
python (Join-Path $Root 'tools\inject_case_res.py') $Unsigned $Injected
if ($LASTEXITCODE -ne 0) { throw 'resource injection failed' }

Write-Host '[3/5] zipalign'
& (Join-Path $Bt 'zipalign.exe') -p -f 4 $Injected $Aligned
if ($LASTEXITCODE -ne 0) { throw 'zipalign failed' }

Write-Host '[4/5] apksigner (v1+v2+v3)'
& (Join-Path $Bt 'apksigner.bat') sign --ks $Keystore --ks-pass pass:mt2crack --key-pass pass:mt2crack `
    --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true `
    --out $Final $Aligned
if ($LASTEXITCODE -ne 0) { throw 'signing failed' }

Write-Host '[5/5] verify'
& (Join-Path $Bt 'apksigner.bat') verify $Final
if ($LASTEXITCODE -ne 0) { throw 'signature verification failed' }

Get-Item $Final | Select-Object FullName, Length, LastWriteTime
