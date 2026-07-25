@echo off
rem Phase-1a-Analyzer: BDMV -> Episoden-Kandidaten (ohne zu rippen).
rem Nutzung: Doppelklick (sucht eingelegte Disc) ODER einen BDMV-/Disc-Ordner
rem auf diese Datei ziehen.
cd /d "%~dp0"
chcp 65001 >nul
set "ULTRA_PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%ULTRA_PYTHON%" (
    echo FEHLER: Bitte zuerst "Ultra setup.bat" ausfuehren.
    pause
    exit /b 1
)
"%ULTRA_PYTHON%" ripper_py\analyze_bdmv.py %*
echo.
pause
