@echo off
cd /d "%~dp0"
if exist "C:\Program Files\Python312\pythonw.exe" (
    start "" "C:\Program Files\Python312\pythonw.exe" "%~dp0app.py"
) else (
    start "" py -3w "%~dp0app.py"
)
