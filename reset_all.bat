@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo This will clean generated runtime files only.
echo It will NOT delete .env, templates, data\accounts.csv, or database data.
echo.

if exist data\screenshots rmdir /s /q data\screenshots
if exist data\popup rmdir /s /q data\popup
if exist data\view rmdir /s /q data\view
if exist data\roi_previews rmdir /s /q data\roi_previews
del /q data\*.log 2>nul
del /q data\*_window.xml 2>nul
for /d /r %%D in (__pycache__) do @if exist "%%D" rmdir /s /q "%%D"

echo Clean done.
pause
