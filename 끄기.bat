@echo off
rem Stop the AI Office server running in the background (port 4321)
set FOUND=0
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"127.0.0.1:4321 .*LISTENING"') do (
  taskkill /PID %%p /T /F >nul 2>&1
  set FOUND=1
)
if "%FOUND%"=="1" (echo AI Office server stopped.) else (echo AI Office server was not running.)
timeout /t 3 >nul
