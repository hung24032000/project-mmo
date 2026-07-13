@echo off
cd /d "%~dp0"
start "Old TikTok Chest Scanner" cmd /k run_old_scanner.bat
start "New ID Collector" cmd /k run_new_collector.bat
