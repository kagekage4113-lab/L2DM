@echo off
rem LD: open the browser UI (http://127.0.0.1:8765)
cd /d "%~dp0ld"
set PY=
where py >nul 2>nul && set PY=py -3
if not defined PY where python >nul 2>nul && set PY=python
if not defined PY (
  echo Python 3 is not installed. Install it from https://www.python.org/downloads/ ^(check "Add python.exe to PATH"^) and run this again.
  pause
  exit /b 1
)
%PY% -c "import numpy, cv2, PIL, scipy" >nul 2>nul || (
  echo Installing required packages ^(first time only^)...
  %PY% -m pip install -r requirements.txt
)
%PY% ld_ui.py
pause
