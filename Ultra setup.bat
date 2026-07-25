@echo off
setlocal
title Ultra - Setup
cd /d "%~dp0"

echo ========================================
echo  Ultra - sichere Installation
echo ========================================
echo.
call :find_python
if errorlevel 1 goto :no_python

set "ULTRA_VENV=%~dp0.venv"
echo [1/3] Erzeuge isolierte Python-Umgebung ...
"%PYTHON_EXE%" %PYTHON_ARGS% -m venv --clear "%ULTRA_VENV%"
if errorlevel 1 goto :venv_failed

echo [2/3] Installiere gepruefte, gehashte Abhaengigkeiten ...
"%ULTRA_VENV%\Scripts\python.exe" -m pip install --require-hashes --only-binary=:all: -r "%~dp0ripper_py\requirements.lock"
if errorlevel 1 goto :install_failed

echo [3/3] Pruefe die Laufzeit ...
"%ULTRA_VENV%\Scripts\python.exe" -c "import customtkinter, PIL, requests, numpy, yaml"
if errorlevel 1 goto :install_failed

echo.
echo ========================================
echo Installation abgeschlossen.
echo Start: Ultra starten.bat
echo ========================================
pause
exit /b 0

:find_python
py -3 -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_EXE=py"
    set "PYTHON_ARGS=-3"
    exit /b 0
)
python -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
if not errorlevel 1 (
    set "PYTHON_EXE=python"
    set "PYTHON_ARGS="
    exit /b 0
)
for /f "delims=" %%P in ('uv --no-cache python find --system 2^>nul') do (
    "%%P" -c "import sys; raise SystemExit(0 if (3,10) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_EXE=%%P"
        set "PYTHON_ARGS="
        exit /b 0
    )
)
exit /b 1

:no_python
echo FEHLER: Benoetigt wird Python 3.10 bis 3.14 (64 Bit empfohlen).
echo Download: https://www.python.org/downloads/windows/
pause
exit /b 1

:venv_failed
echo FEHLER: Die isolierte Umgebung .venv konnte nicht erstellt werden.
pause
exit /b 1

:install_failed
echo.
echo FEHLER: Die verifizierte Installation wurde abgebrochen.
echo Es wurden keine ungehashten Pakete als Ersatz installiert.
pause
exit /b 1
