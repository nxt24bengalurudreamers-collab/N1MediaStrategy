@echo off
title optimization_svc (API, localhost:8102)
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo The virtual environment is missing. Run start.bat first. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_service.py optimization_svc
echo optimization_svc stopped.
pause
