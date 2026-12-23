@echo off
setlocal
cd /d "%~dp0"
".venv\Scripts\python.exe" -I -B -X utf8 scripts\research_preview.py
if errorlevel 1 pause
