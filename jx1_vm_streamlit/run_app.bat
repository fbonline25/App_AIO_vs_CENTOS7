@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  set "PY=py -3"
) else (
  where python >nul 2>nul
  if %errorlevel%==0 (
    set "PY=python"
  ) else (
    echo Python is not installed or not in PATH.
    echo Install Python 3.11+ first, for example:
    echo   winget install Python.Python.3.12
    pause
    exit /b 1
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment...
  %PY% -m venv .venv
  if errorlevel 1 (
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 (
  pause
  exit /b 1
)
python -m pip install -r requirements.txt
if errorlevel 1 (
  pause
  exit /b 1
)
python -m streamlit run app.py
pause
