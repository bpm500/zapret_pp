@echo off
setlocal enabledelayedexpansion
title zapret++ Build

echo ============================================================
echo   zapret++  -  Build Standalone EXE
echo ============================================================
echo.

:: Detect Python launcher (python or py)
set "PYCMD="
where python >nul 2>&1
if not errorlevel 1 (
    set "PYCMD=python"
) else (
    where py >nul 2>&1
    if not errorlevel 1 (
        set "PYCMD=py"
    )
)

if "%PYCMD%"=="" (
    echo ERROR: Python not found!
    echo Install Python from https://python.org and add to PATH.
    echo.
    pause
    exit /b 1
)

echo [OK] Python found:
%PYCMD% --version
echo.

:: Install dependencies
echo [1/3] Installing dependencies...
echo.
%PYCMD% -m pip install --upgrade pip
%PYCMD% -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Failed to install dependencies!
    pause
    exit /b 1
)
echo.

:: Check required files
echo [2/3] Checking files...
if not exist "zapret_pp.py" (
    echo ERROR: zapret_pp.py not found!
    echo Make sure you run this bat from the same folder as zapret_pp.py
    pause
    exit /b 1
)
if not exist "autostart.py" (
    echo ERROR: autostart.py not found!
    echo Make sure you run this bat from the same folder as autostart.py
    pause
    exit /b 1
)
if not exist "tg_proxy_service.py" (
    echo ERROR: tg_proxy_service.py not found!
    pause
    exit /b 1
)
if not exist "proxy\tg_ws_proxy.py" (
    echo ERROR: proxy folder not found!
    pause
    exit /b 1
)
if not exist "zapret_pp.spec" (
    echo ERROR: zapret_pp.spec not found!
    pause
    exit /b 1
)
if not exist "icons\ico.ico"     echo WARNING: icons\ico.ico not found
if not exist "icons\on.png"      echo WARNING: icons\on.png not found
if not exist "icons\off.png"     echo WARNING: icons\off.png not found
if not exist "icons\pending.png" echo WARNING: icons\pending.png not found
echo.

:: Build Rust VPN engine & sign embedded VPN binaries before bundling into 1 EXE
if exist "rust-tunnel\Cargo.toml" (
    where cargo >nul 2>&1
    if not errorlevel 1 (
        echo [2/4] Building Rust VPN tunnel engine...
        pushd rust-tunnel
        cargo build --release --offline
        if errorlevel 1 cargo build --release
        if exist "target\release\rust-tunnel.exe" copy /y "target\release\rust-tunnel.exe" "rust-tunnel.exe" >nul
        popd
        echo.
    )
)

if exist "scripts\sign.ps1" (
    echo [2.5/4] Signing embedded VPN core binaries...
    powershell -ExecutionPolicy Bypass -File "scripts\sign.ps1" "rust-tunnel\rust-tunnel.exe" "rust-tunnel\xray.exe"
    echo.
)

:: Build single standalone EXE (bundles icons, flags, rust-tunnel.exe, xray.exe, wintun.dll, geoip/geosite)
echo [3/4] Building single standalone EXE...
echo.
%PYCMD% -m PyInstaller zapret_pp.spec --clean --noconfirm
echo.

:: Sign final zapret++.exe
if exist "scripts\sign.ps1" (
    if exist "dist\zapret++.exe" (
        echo [4/4] Signing dist\zapret++.exe...
        powershell -ExecutionPolicy Bypass -File "scripts\sign.ps1" "dist\zapret++.exe"
        echo.
    )
)

:: Result
if exist "dist\zapret++.exe" (
    echo ============================================================
    echo   SUCCESS: dist\zapret++.exe
    echo.
    echo   Copy zapret++.exe somewhere and place any folder next to
    echo   it containing bat files and bin\winws2.exe or bin\winws.exe.
    echo ============================================================
) else (
    echo ============================================================
    echo   BUILD FAILED - see errors above
    echo ============================================================
)
echo.
pause