@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" goto setup
if not exist "ui\dist\index.html" goto setup
".venv\Scripts\python.exe" -I -B -X utf8 scripts\open.py
if errorlevel 1 pause
exit /b
:setup
echo Follow README.md to install dependencies and build the UI first.
pause
exit /b 1
