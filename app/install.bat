@echo off
rem Plate & Pulse setup for Windows. Run it once by double-clicking.
cd /d "%~dp0"
echo.
echo Setting up Plate ^& Pulse in %CD%
echo.

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (python --version >nul 2>&1 && set "PY=python")
if not defined PY (
  echo Python isn't installed. Get Python 3.11 or newer from https://www.python.org/downloads/
  echo and tick "Add python.exe to PATH" in the installer. Then run this again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Making a private Python folder for the app...
  %PY% -m venv .venv || goto :fail
)
echo Installing what the app needs. This takes a minute or two...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :fail

if not exist ".env" (
  copy ".env.example" ".env" >nul
  echo.
  echo Opening .env in Notepad. Put in your LibreLinkUp follower email, password and region,
  echo then save and close Notepad. You can also do this later.
  notepad ".env"
)

echo.
set /p AUTO="Start Plate & Pulse quietly every time you sign in to Windows? (Y/N) "
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\make-shortcuts.ps1" -Startup "%AUTO%"

echo.
echo Done. Opening Plate ^& Pulse now. Next time, use the Plate ^& Pulse icon on your desktop.
echo If Windows asks about the firewall, allow it on private networks so your iPhone can reach it.
start "" ".venv\Scripts\pythonw.exe" "%~dp0run.py" --open
pause
exit /b 0

:fail
echo.
echo Something went wrong above. Copy the red text and send it to Claude.
pause
exit /b 1
