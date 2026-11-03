@echo off
cd /d "%~dp0"
rem If the server is already running in the background (auto start at login), just open the browser
netstat -ano | findstr /r /c:"127.0.0.1:4321 .*LISTENING" >nul
if %errorlevel%==0 (
  start "" http://localhost:4321
  exit /b
)
title AI Office
echo Starting AI Office. Closing this window stops the app.
start "" http://localhost:4321
node server.js
pause
