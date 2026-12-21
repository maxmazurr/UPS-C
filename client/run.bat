@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m venv .venv
    ) else (
        py -3 -m venv .venv
    )
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 'Python 3.10+ is required.')"
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -c "import tkinter, customtkinter; from PIL import ImageTk" >nul 2>nul
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r client\requirements.txt
    if errorlevel 1 goto failed
)
if /I "%~1"=="--demo" (
    ".venv\Scripts\python.exe" client\preview.py --demo
) else (
    ".venv\Scripts\python.exe" client\app.py
)
if errorlevel 1 goto failed
exit /b 0

:failed
echo.
echo Could not start Tic Tac Toe. Read the error above.
echo Install Python 3.10+ with Tcl/Tk and the Python launcher, then try again.
pause
exit /b 1
