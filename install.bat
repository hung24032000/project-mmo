@echo off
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
    echo No usable Python was found. Please install Python 3.
    pause
    exit /b 1
)
call %PYTHON_CMD% -m pip install -r requirements.txt
if not exist .env copy .env.example .env
echo Done.
pause
