@echo off
rem Run all tests: server (node) + python tools (pytest)
cd /d "%~dp0"
echo === server tests (node --test) ===
node --test tests/server
if errorlevel 1 set FAILED=1
echo.
echo === python tool tests (pytest) ===
py -m pytest tests -q
if errorlevel 1 set FAILED=1
echo.
if defined FAILED (echo SOME TESTS FAILED) else (echo ALL TESTS PASSED)
pause
