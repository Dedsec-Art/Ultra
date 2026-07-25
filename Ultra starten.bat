@echo off
setlocal
cd /d "%~dp0"
set "ULTRA_PYTHONW=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%ULTRA_PYTHONW%" (
    echo FEHLER: Die isolierte Umgebung fehlt.
    echo Bitte zuerst "Ultra setup.bat" ausfuehren.
    pause
    exit /b 1
)
start "Ultra" "%ULTRA_PYTHONW%" "%~dp0ripper_py\ripper.py"
