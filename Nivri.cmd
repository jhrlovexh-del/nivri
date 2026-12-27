@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "OPENMODE="
if /I "%~1"=="--headless" set "OPENMODE=--headless"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "ui\dist\index.html" goto setup
".venv\Scripts\python.exe" -I -B -X utf8 scripts\open.py --workbench %OPENMODE%
if not errorlevel 1 exit /b 0
if defined OPENMODE exit /b 1
pause
exit /b 1
:setup
echo Follow README.md to install dependencies and build the UI first.
if defined OPENMODE exit /b 1
pause
exit /b 1
