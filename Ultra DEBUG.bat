@echo off
title Ultra DEBUG
cd /d "%~dp0"
set "ULTRA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%ULTRA_PYTHON%" (
    echo FEHLER: Die isolierte Umgebung fehlt.
    echo Bitte zuerst "Ultra setup.bat" ausfuehren.
    pause
    exit /b 1
)
echo ========================================
echo  Ultra - Debug-Start
echo ========================================
echo.
echo Python-Version:
"%ULTRA_PYTHON%" --version 2>&1
echo.
echo Pruefe customtkinter:
"%ULTRA_PYTHON%" -c "import customtkinter; print('customtkinter OK:', customtkinter.__version__)" 2>&1
echo.
echo Starte Ultra:
"%ULTRA_PYTHON%" ripper_py\ripper.py 2>&1
echo.
echo ========================================
echo  Beendet (Exitcode: %errorlevel%)
echo ========================================
pause
