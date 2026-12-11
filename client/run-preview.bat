@echo off
cd /d "%~dp0"
if exist "..\.venv\Scripts\python.exe" (
    "..\.venv\Scripts\python.exe" preview.py
) else if exist "..\..\TicTacToe-master\.venv\Scripts\python.exe" (
    "..\..\TicTacToe-master\.venv\Scripts\python.exe" preview.py
) else (
    py -3 preview.py
)
if errorlevel 1 pause
