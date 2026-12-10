@echo off
title strategy_svc (API, localhost:8101)
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (echo The virtual environment is missing. Run start.bat first. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_service.py strategy_svc
echo strategy_svc stopped.
pause
