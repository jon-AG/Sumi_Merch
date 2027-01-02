@echo off
setlocal
cd /d "%~dp0"
title Sumi Merch Tracker - Update
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto :nopy
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 goto :nopy
if /I "%~1"=="--visible" (
  echo Opening a visible browser to scan GoodsRepublic.
  %PY% -m src.tracker --visible
) else (
  echo Scanning GoodsRepublic in a headless browser. No browser window will open during the scan.
  %PY% -m src.tracker
)
if errorlevel 1 goto :failed
start "" "%~dp0index.html"
exit /b 0
:nopy
echo Run Setup.bat after installing Python 3.10 or newer.
pause
exit /b 1
:failed
echo.
echo Update did not complete. The previous scan is still available in index.html.
pause
exit /b 1
