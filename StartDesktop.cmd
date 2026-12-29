@echo off
setlocal
cd /d "%~dp0"
call Start.cmd --desktop
exit /b %errorlevel%
