@echo off
setlocal
cd /d "%~dp0.."
call "%~dp0..\Ultra setup.bat"
exit /b %errorlevel%
