# Download official Xray-core (Windows x64) and Wintun driver into rust-tunnel/
$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $dir

Write-Host "=== Downloading Xray-core for Windows x64 ===" -ForegroundColor Cyan
$xrayApi = Invoke-RestMethod -Uri "https://api.github.com/repos/XTLS/Xray-core/releases/latest" -Headers @{"User-Agent"="zapret-pp"}
$asset = $xrayApi.assets | Where-Object { $_.name -eq "Xray-windows-64.zip" } | Select-Object -First 1
if (-not $asset) { throw "Xray-windows-64.zip not found in latest release" }

$zipPath = Join-Path $dir "xray_tmp.zip"
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath -UseBasicParsing
$extractDir = Join-Path $dir "xray_extract_tmp"
if (Test-Path $extractDir) { Remove-Item $extractDir -Recurse -Force }
Expand-Archive -Path $zipPath -DestinationPath $extractDir -Force

foreach ($f in @("xray.exe", "geoip.dat", "geosite.dat")) {
    $src = Join-Path $extractDir $f
    if (Test-Path $src) {
        Copy-Item $src (Join-Path $dir $f) -Force
    }
}
Remove-Item $zipPath -Force
Remove-Item $extractDir -Recurse -Force
Write-Host "[OK] xray.exe installed in $dir" -ForegroundColor Green

Write-Host "=== Downloading Wintun (for per-app TUN routing) ===" -ForegroundColor Cyan
$wtZip = Join-Path $dir "wintun_tmp.zip"
Invoke-WebRequest -Uri "https://www.wintun.net/builds/wintun-0.14.1.zip" -OutFile $wtZip -UseBasicParsing
$wtDir = Join-Path $dir "wintun_extract_tmp"
if (Test-Path $wtDir) { Remove-Item $wtDir -Recurse -Force }
Expand-Archive -Path $wtZip -DestinationPath $wtDir -Force
$wtDll = Join-Path $wtDir "wintun\bin\amd64\wintun.dll"
if (Test-Path $wtDll) {
    Copy-Item $wtDll (Join-Path $dir "wintun.dll") -Force
    Write-Host "[OK] wintun.dll installed in $dir" -ForegroundColor Green
}
Remove-Item $wtZip -Force
Remove-Item $wtDir -Recurse -Force
Write-Host "Done!" -ForegroundColor Cyan
