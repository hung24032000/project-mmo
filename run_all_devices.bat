@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"

echo ==========================================
echo  TikTok Chest Tool - RUN ALL DEVICES
echo ==========================================
echo.

where adb >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay adb trong PATH.
    echo Hay cai ADB hoac them platform-tools vao PATH.
    pause
    exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
    echo [LOI] Khong tim thay python trong PATH.
    pause
    exit /b 1
)

echo [1/3] Kiem tra thiet bi ADB...
adb kill-server >nul 2>nul
adb start-server >nul 2>nul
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
    echo Hay chay: adb devices
    pause
    exit /b 1
)

echo Tim thay %DEVICE_COUNT% device dang san sang.
echo.

echo [2/3] Mo server...
start "TikTok Chest SERVER" cmd /k "cd /d ""%~dp0"" && python -m server.app"

echo Doi server khoi dong...
timeout /t 8 /nobreak >nul

echo [3/3] Mo worker cho tung device...
echo.

for /l %%I in (1,1,%DEVICE_COUNT%) do (
    set "DEV=!DEVICE_%%I!"
    set "WORKER_ID=worker_%%I_!DEV!"

    echo Mo !WORKER_ID! cho device !DEV!

    start "TikTok Worker !WORKER_ID!" cmd /k "cd /d ""%~dp0"" && set ANDROID_DEVICE_ID=!DEV!&& python -m worker.worker --worker-id !WORKER_ID!"

    timeout /t 2 /nobreak >nul
)

echo.
echo ==========================================
echo  DA MO XONG
echo ==========================================
echo Dashboard:
echo http://127.0.0.1:5050/dashboard
echo.
echo Ngon ngu thiet bi:
echo http://127.0.0.1:5050/language-settings
echo.
echo Moi device se co 1 cua so worker rieng.
echo Khong dong cua so nay neu muon tool tiep tuc chay.
echo.
pause
