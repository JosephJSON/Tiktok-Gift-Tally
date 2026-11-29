@echo off
title Gift Tally
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
python tally.py %*
echo.
echo Gift Tally stopped. Press any key to close.
pause >nul
