@echo off
setlocal
title Ultra - Portable Build
cd /d "%~dp0"

set "ULTRA_NAME=Ultra"
set "ULTRA_OUT=Ultra"
set "ULTRA_LOG=ripper_build_log.txt"
set "ULTRA_BUILD_VENV=%~dp0.build-venv"
set "SOURCE_DATE_EPOCH=0"
set "PYTHONHASHSEED=0"

call :find_python
if errorlevel 1 goto :no_python

echo === Build gestartet === > "%ULTRA_LOG%"
"%PYTHON_EXE%" %PYTHON_ARGS% --version >> "%ULTRA_LOG%" 2>&1

echo [1/4] Isolierte Build-Umgebung ...
"%PYTHON_EXE%" %PYTHON_ARGS% -m venv --clear "%ULTRA_BUILD_VENV%" >> "%ULTRA_LOG%" 2>&1
if errorlevel 1 goto :build_env_failed

echo [2/4] Gepinnte Pakete mit SHA-256 pruefen ...
"%ULTRA_BUILD_VENV%\Scripts\python.exe" -m pip install --require-hashes --only-binary=:all: -r "%~dp0ripper_py\requirements-build.lock" >> "%ULTRA_LOG%" 2>&1
if errorlevel 1 goto :dependency_failed

echo [3/4] Alte, lokale Build-Ausgaben entfernen ...
if exist "%~dp0build" rmdir /S /Q "%~dp0build"
if exist "%~dp0dist" rmdir /S /Q "%~dp0dist"
if exist "%~dp0%ULTRA_OUT%" rmdir /S /Q "%~dp0%ULTRA_OUT%"

echo [4/4] Portable Anwendung bauen ...
"%ULTRA_BUILD_VENV%\Scripts\python.exe" -m PyInstaller --clean --noconfirm "%~dp0Ultra.spec" >> "%ULTRA_LOG%" 2>&1
if errorlevel 1 goto :build_failed

move /Y "%~dp0dist\%ULTRA_NAME%" "%~dp0%ULTRA_OUT%" >> "%ULTRA_LOG%" 2>&1
if errorlevel 1 goto :build_failed
echo FERTIG_OK >> "%ULTRA_LOG%"

echo.
echo [OK] Portable Ausgabe: %~dp0%ULTRA_OUT%\%ULTRA_NAME%.exe
echo Abhaengigkeitsversionen und Python stehen in %ULTRA_LOG%.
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
echo [FEHLER] Benoetigt wird Python 3.10 bis 3.14.
pause
exit /b 1
:build_env_failed
echo [FEHLER] Build-Umgebung konnte nicht erstellt werden. Siehe %ULTRA_LOG%.
pause
exit /b 1
:dependency_failed
echo [FEHLER] Paket- oder Hashpruefung fehlgeschlagen. Siehe %ULTRA_LOG%.
pause
exit /b 1
:build_failed
echo [FEHLER] Build fehlgeschlagen. Siehe %ULTRA_LOG%.
pause
exit /b 1
