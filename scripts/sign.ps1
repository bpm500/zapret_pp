# Code signing script for zapret++.exe and rust-tunnel.exe
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\sign.ps1 [file1.exe] [file2.exe]
#
# To use a commercial OV/EV certificate instead of the generated self-signed cert,
# set environment variables:
#   $env:ZPP_CERT_PFX  = "C:\path\to\your_cert.pfx"
#   $env:ZPP_CERT_PASS = "your_password"
#
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Targets
)

$ErrorActionPreference = "Stop"
$rootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$certDir = Join-Path $rootDir "certs"
New-Item -ItemType Directory -Path $certDir -Force | Out-Null

# Default targets if none specified
if (-not $Targets -or $Targets.Count -eq 0) {
    $Targets = @()
    $rt = Join-Path $rootDir "rust-tunnel\rust-tunnel.exe"
    $xr = Join-Path $rootDir "rust-tunnel\xray.exe"
    $zp = Join-Path $rootDir "dist\zapret++.exe"
    if (Test-Path $rt) { $Targets += $rt }
    if (Test-Path $xr) { $Targets += $xr }
    if (Test-Path $zp) { $Targets += $zp }
}

if ($Targets.Count -eq 0) {
    Write-Host "[WARN] No executables found to sign." -ForegroundColor Yellow
    exit 0
}

# Locate signtool.exe from Windows SDK
$signtool = $null
$kitsBase = "C:\Program Files (x86)\Windows Kits\10\bin"
if (Test-Path $kitsBase) {
    $signtool = Get-ChildItem -Path $kitsBase -Filter "signtool.exe" -Recurse -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -match '\\x64\\signtool\.exe$' } |
        Sort-Object FullName -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $signtool) {
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { $signtool = $cmd.Source }
}
if (-not $signtool) {
    Write-Host "[WARN] signtool.exe not found. Install Windows 10/11 SDK to sign binaries." -ForegroundColor Yellow
    exit 1
}

Write-Host "[OK] Using signtool: $signtool" -ForegroundColor Cyan

# Certificate selection
$pfxPath = $env:ZPP_CERT_PFX
$pfxPass = $env:ZPP_CERT_PASS
$isSelfSigned = $false

if (-not $pfxPath -or -not (Test-Path $pfxPath)) {
    $pfxPath = Join-Path $certDir "zapret_pp_codesign.pfx"
    $cerPath = Join-Path $certDir "zapret_pp_codesign.cer"
    if (-not $pfxPass) { $pfxPass = "zapretpp-local-sign" }
    $isSelfSigned = $true

    if (-not (Test-Path $pfxPath)) {
        Write-Host "[INFO] Generating local self-signed Code Signing certificate..." -ForegroundColor Cyan
        $cert = New-SelfSignedCertificate `
            -Type CodeSigningCert `
            -Subject "CN=zapretpp, O=zapretpp Project, C=RU" `
            -KeyAlgorithm RSA `
            -KeyLength 2048 `
            -HashAlgorithm SHA256 `
            -NotAfter (Get-Date).AddYears(5) `
            -CertStoreLocation "Cert:\CurrentUser\My"

        $secPass = ConvertTo-SecureString -String $pfxPass -Force -AsPlainText
        Export-PfxCertificate -Cert $cert -FilePath $pfxPath -Password $secPass | Out-Null
        Export-Certificate -Cert $cert -FilePath $cerPath | Out-Null
        Write-Host "[OK] Created $pfxPath" -ForegroundColor Green
        Write-Host "[OK] Public cert exported to $cerPath" -ForegroundColor Green
        Write-Host "[NOTE] For local trust, run: Import-Certificate -FilePath '$cerPath' -CertStoreLocation 'Cert:\CurrentUser\Root'" -ForegroundColor Yellow
    }
}

foreach ($file in $Targets) {
    if (-not (Test-Path $file)) { continue }
    # Preserve existing valid third-party signatures (e.g. WireGuard wintun.dll)
    $sig = Get-AuthenticodeSignature -FilePath $file -ErrorAction SilentlyContinue
    if ($sig -and $sig.Status -eq "Valid") {
        Write-Host "[SKIP] Already validly signed: $file ($($sig.SignerCertificate.Subject))" -ForegroundColor Green
        continue
    }
    Write-Host "[SIGN] $file ..." -ForegroundColor Cyan
    $argsList = @("sign", "/f", $pfxPath, "/p", $pfxPass, "/fd", "SHA256", "/v")
    if (-not $isSelfSigned) {
        $argsList += @("/tr", "http://timestamp.digicert.com", "/td", "SHA256")
    }
    $argsList += $file
    & $signtool @argsList
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARN] Failed signing $file (exit $LASTEXITCODE)" -ForegroundColor Yellow
    } else {
        Write-Host "[OK] Signed: $file" -ForegroundColor Green
    }
}
