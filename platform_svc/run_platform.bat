@echo off
title platform_svc (API, localhost:8100)
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo The virtual environment is missing. Run start.bat first. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_service.py platform_svc
echo platform_svc stopped.
pause
