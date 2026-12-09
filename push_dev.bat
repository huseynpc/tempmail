@echo off
cd /d "%~dp0"
echo [*] GitHub-a gonderilir (version.json avtomatik yenilenir)...
python sync_github.py %*
pause
