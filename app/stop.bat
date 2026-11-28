@echo off
rem Stops Plate & Pulse if it's running in the background.
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe'\" | Where-Object { $_.CommandLine -like '*run.py*' } | ForEach-Object { Stop-Process -Id $_.ProcessId }"
echo Plate ^& Pulse stopped.
timeout /t 2 >nul
