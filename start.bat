@echo off
setlocal
cd /d "%~dp0"
title Media Strategy and Optimization Engine: start


rem Run setup on the first start, or when a piece is missing (venv, npm packages, env files).
set NEED_SETUP=0
if not exist ".venv\Scripts\python.exe" set NEED_SETUP=1
if not exist "frontend_svc\node_modules" set NEED_SETUP=1
if not exist "platform_svc\.env" set NEED_SETUP=1
if not exist "strategy_svc\.env" set NEED_SETUP=1
if not exist "optimization_svc\.env" set NEED_SETUP=1
if not exist "frontend_svc\.env" set NEED_SETUP=1
if "%NEED_SETUP%"=="1" (
  echo Setting up the local environment. This can take a few minutes the first time.
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\setup_local.ps1
  if errorlevel 1 goto failed
)

echo Starting platform_svc on http://127.0.0.1:8100 ...
start "platform_svc :8100" cmd /k platform_svc\run_platform.bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_for_health.ps1 -Port 8100
if errorlevel 1 goto failed

echo Starting strategy_svc on http://127.0.0.1:8101 and optimization_svc on http://127.0.0.1:8102 ...
start "strategy_svc :8101" cmd /k strategy_svc\run_strategy.bat
start "optimization_svc :8102" cmd /k optimization_svc\run_optimization.bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_for_health.ps1 -Port 8101
if errorlevel 1 goto failed
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_for_health.ps1 -Port 8102
if errorlevel 1 goto failed

echo Starting frontend_svc on http://127.0.0.1:5190 ...
start "frontend_svc :5190" cmd /k frontend_svc\run_frontend.bat
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\wait_for_health.ps1 -Port 5190 -Path /
if errorlevel 1 goto failed

echo.
echo All four containers are up on localhost.
echo   UI:                http://127.0.0.1:5190
echo   platform API:      http://127.0.0.1:8100/api/docs
echo   strategy API:      http://127.0.0.1:8101/api/docs
echo   optimization API:  http://127.0.0.1:8102/api/docs
echo Demo sign-in names are in platform_svc\.env (passwords are the SEED_PASSWORD_ values).
echo Stop everything with stop.bat.
goto end

:failed
echo.
echo Start failed. Read the message above and the service windows.
pause

:end
endlocal
