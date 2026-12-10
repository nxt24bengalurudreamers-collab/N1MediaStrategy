@echo off
title frontend_svc (UI, localhost:5190)
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo The virtual environment is missing. Run start.bat first. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_service.py frontend_svc
echo frontend_svc stopped.
pause
