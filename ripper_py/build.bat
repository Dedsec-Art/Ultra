@echo off
setlocal
cd /d "%~dp0.."
call "%~dp0..\Portabel_bauen.bat"
exit /b %errorlevel%
