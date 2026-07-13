@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PYTHON_CMD="
python --version >nul 2>nul
if not errorlevel 1 set "PYTHON_CMD=python"
if not defined PYTHON_CMD if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" --version >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD="%LOCALAPPDATA%\Programs\Python\Python312\python.exe""
)
if not defined PYTHON_CMD (
    py -3 --version >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py -3"
)
if not defined PYTHON_CMD (
    echo No usable Python was found. Please install Python 3 and run install.bat.
    pause
    exit /b 1
)

echo ==========================================
echo  TikTok LIVE Crawler - thu ID moi tu live feed
echo ==========================================
echo LUU Y: tam dung quet (nut "Dung quet" tren dashboard)
echo cho thiet bi nay truoc khi chay, vi crawler dieu khien man hinh.
echo.

call %PYTHON_CMD% -m new_id_collector.feed_live %*
pause
