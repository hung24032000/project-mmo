@echo off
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
start "TikTok Chest Server" cmd /k "call %PYTHON_CMD% -m server.app"
timeout /t 3 /nobreak >nul
start "TikTok Chest Worker 01" cmd /k "call %PYTHON_CMD% -m worker.worker --worker-id worker_01"
