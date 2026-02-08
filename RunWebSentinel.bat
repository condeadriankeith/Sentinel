@echo off
title Sentinel Launcher
cd /d "%~dp0"

echo ========================================================
echo  Starting Sentinel Gateway...
echo ========================================================

echo 1. Launching Backend Server ^& AI Brain...
echo    (This window runs the Python Core)
start "Sentinel Server" python sentinel_gateway.py

echo.
echo 2. Waiting for connectivity...
:wait_loop
timeout /t 2 /nobreak >nul
curl -s -f -o nul http://localhost:8000/
if errorlevel 1 (
    echo    - Brain still initializing...
    goto wait_loop
)

echo.
echo 3. Connection Established! Opening Web Frontend...
start "" "http://localhost:8000"

echo.
echo ========================================================
echo  Sentinel is active.
echo  - Keep the "Sentinel Server" window open.
echo  - You can close this launcher window.
echo ========================================================
pause
