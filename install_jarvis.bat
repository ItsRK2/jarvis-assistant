@echo off
rem Copyright (c) 2026 ItsRK2. All rights reserved. See LICENSE.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (
    start "" py -3 installer.py
    goto :eof
)
where python >nul 2>nul
if %errorlevel%==0 (
    start "" python installer.py
    goto :eof
)
echo Python is not installed.
echo 1. Get it from https://python.org
echo 2. Tick "Add python.exe to PATH" during the install.
echo 3. Run this file again.
pause
