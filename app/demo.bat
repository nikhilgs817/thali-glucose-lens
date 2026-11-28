@echo off
rem Try Plate & Pulse with a made-up month of meals and readings. Your real log isn't touched.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Run install.bat first. & pause & exit /b 1)

start "" ".venv\Scripts\pythonw.exe" "%~dp0run.py" --demo --port 8766
timeout /t 3 >nul
start "" msedge --app=http://localhost:8766
