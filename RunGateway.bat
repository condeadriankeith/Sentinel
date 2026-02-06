@echo off
echo ============================================================
echo  SENTINEL GATEWAY SERVER
echo ============================================================
echo.
echo Starting the Sentinel Gateway on http://localhost:8000
echo API documentation: http://localhost:8000/docs
echo.
echo Press Ctrl+C to stop the server.
echo ============================================================
echo.

cd /d "%~dp0"
python sentinel_gateway.py

if errorlevel 1 (
    echo.
    echo ERROR: Failed to start gateway. Make sure FastAPI is installed:
    echo   pip install fastapi uvicorn[standard] websockets
    echo.
    pause
)
