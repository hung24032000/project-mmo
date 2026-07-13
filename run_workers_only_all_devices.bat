@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"

echo ==========================================
echo  TikTok Chest Tool - RUN WORKERS ONLY
echo ==========================================
echo.

where adb >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay adb trong PATH.
    pause
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay python trong PATH.
    pause
    exit /b 1
)

echo Kiem tra thiet bi ADB...
adb devices
echo.

set DEVICE_COUNT=0

for /f "skip=1 tokens=1,2" %%A in ('adb devices') do (
    if "%%B"=="device" (
        set /a DEVICE_COUNT+=1
        set "DEVICE_!DEVICE_COUNT!=%%A"
    ) else (
        if "%%B"=="unauthorized" (
            echo [CANH BAO] Thiet bi %%A dang unauthorized. Hay bam Allow tren dien thoai.
        )
        if "%%B"=="offline" (
            echo [CANH BAO] Thiet bi %%A dang offline. Hay rut cam lai cap USB.
        )
    )
)

if "%DEVICE_COUNT%"=="0" (
    echo [LOI] Khong co device nao o trang thai "device".
    pause
    exit /b 1
)

echo Tim thay %DEVICE_COUNT% device.
echo.

for /l %%I in (1,1,%DEVICE_COUNT%) do (
    set "DEV=!DEVICE_%%I!"
    set "WORKER_ID=worker_%%I_!DEV!"

    echo Mo !WORKER_ID! cho device !DEV!

    start "TikTok Worker !WORKER_ID!" cmd /k "cd /d ""%~dp0"" && set ANDROID_DEVICE_ID=!DEV!&& python -m worker.worker --worker-id !WORKER_ID!"

    timeout /t 2 /nobreak >nul
)

echo.
echo Da mo xong tat ca worker.
pause
