@echo off
title TubeGrab - Created by Nik (Imnik)
cd /d "%~dp0"

echo.
echo   =========================================
echo      TubeGrab  -  Created by Nik (Imnik)
echo   =========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
    echo   [X] Python is not installed.
    echo       Download it from https://www.python.org/downloads/
    echo       and tick "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo   [!] FFmpeg not found - MP3 and reels will not work.
    echo       Install it with:  winget install Gyan.FFmpeg
    echo.
)

echo   Checking packages...
python -c "import flask, yt_dlp" >nul 2>&1
if errorlevel 1 (
    echo   Installing packages, please wait...
    python -m pip install -r requirements.txt
)

echo   Updating yt-dlp (YouTube changes often)...
python -m pip install -U -q yt-dlp

echo.
echo   Starting TubeGrab at http://127.0.0.1:5000
echo   Your browser will open in a moment.
echo   Keep this window open. Close it to stop TubeGrab.
echo.

start "" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:5000"
python app.py

echo.
echo   TubeGrab stopped.
pause
