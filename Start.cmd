@echo off
setlocal
cd /d "%~dp0"
set "PATH=%CD%\.tools\bin;%CD%\.tools\llvm\bin;%PATH%"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv || goto problem
)
.venv\Scripts\python.exe -c "import argon2, aiohttp, cryptography, jinja2, PIL, psycopg_pool, pyotp, qrcode, redis" 2>nul || (
  .venv\Scripts\python.exe -m pip install -r requirements.txt || goto problem
)
if not exist "bj-core.exe" (
  .venv\Scripts\python.exe manage.py build || goto problem
)
if "%~1"=="--desktop" (
  .venv\Scripts\python.exe manage.py launch --desktop
) else (
  .venv\Scripts\python.exe manage.py launch
)
if errorlevel 1 goto problem
exit /b
:problem
echo Startup failed. Read the error above and the prerequisites in README.md.
pause
exit /b 1
