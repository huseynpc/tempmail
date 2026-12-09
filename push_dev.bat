@echo off
cd /d "%~dp0"
echo [*] Manifest ve release EXE yenilenir...
python build_manifest.py
if errorlevel 1 (
    echo [XETA] build_manifest.py xeta verdi, push dayandirildi.
    pause
    exit /b 1
)
echo [*] GitHub-a gonderilir...
python sync_github.py %*
pause
