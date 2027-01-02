@echo off
setlocal
cd /d "%~dp0"
title Sumi Merch Tracker - Setup
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopy
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 goto :nopy
echo Installing browser control support...
%PY% -m pip install playwright
if errorlevel 1 goto :failed
echo Browser support installed. Use installed Google Chrome or Microsoft Edge.
echo Creating or refreshing the local dashboard without scraping...
%PY% -m src.tracker --render-only
if errorlevel 1 goto :failed
echo.
echo Setup complete! Double-click Update.bat whenever you want to scan.
pause
exit /b 0
:nopy
echo Python 3.10 or newer is required. Install it from https://www.python.org/downloads/
echo Enable Add Python to PATH in the installer, then run Setup.bat again.
pause
exit /b 1
:failed
echo Setup could not finish. See the error above.
pause
exit /b 1
