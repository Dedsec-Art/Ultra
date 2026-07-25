@echo off
rem Phase-1b-Kette: BDMV -> Kandidaten -> Erwartung -> Identitaet -> Status.
rem Nutzung: Ordner auf diese Datei ziehen. Weitere Optionen (Boxset, Anker,
rem Serie) siehe: python ripper_py\identify_bdmv.py --help
cd /d "%~dp0"
chcp 65001 >nul
set "ULTRA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%ULTRA_PYTHON%" (
    echo FEHLER: Bitte zuerst "Ultra setup.bat" ausfuehren.
    pause
    exit /b 1
)
"%ULTRA_PYTHON%" ripper_py\identify_bdmv.py %*
echo.
pause
