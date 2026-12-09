@echo off
cd /d "%~dp0"
python sync_github.py --watch
pause
