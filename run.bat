@echo off
title MobMic - Mobile Microphone for Windows
cd /d "%~dp0"

echo ==========================================================
echo               MobMic - Mobile Mic for Windows
echo ==========================================================
echo.
echo Starting MobMic Desktop Application...
echo.

python app.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ==========================================================
    echo An error occurred while running MobMic.
    echo Make sure dependencies are installed: pip install -r requirements.txt
    echo ==========================================================
    pause
)
