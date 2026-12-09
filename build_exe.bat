@echo off
cd /d "%~dp0"
echo [*] EXE qurulur (yalniz launcher.py deyisende ve ya yeni pip paketi elave olunanda lazimdir)...
pyinstaller --noconfirm --clean --onefile --windowed --name TempMailLauncher --collect-all requests --collect-all certifi --hidden-import tkinter --hidden-import tkinter.ttk --hidden-import tkinter.messagebox launcher.py
echo.
echo [OK] Hazirdir: dist\TempMailLauncher.exe
pause
