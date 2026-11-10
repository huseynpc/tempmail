import os
import sys
import requests
import subprocess

# .env faylını oxuyuruq
GITHUB_REPO = "huseynpc/tempmail"

def check_and_update():
    current_version = "1.0.0"
    if os.path.exists("version.txt"):
        with open("version.txt", "r") as f:
            current_version = f.read().strip()

    # GitHub Releases API-dən ən son versiyanı yoxlayırıq
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    try:
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            data = res.json()
            latest_version = data.get("tag_name", "").replace("v", "")
            
            if latest_version and latest_version != current_version:
                print(f"Yeni versiya tapıldı: v{latest_version}. Endirilir...")
                
                # Releases-dəki .exe faylını tapırıq
                assets = data.get("assets", [])
                exe_url = None
                for asset in assets:
                    if asset["name"].endswith(".exe"):
                        exe_url = asset["browser_download_url"]
                        break
                
                if exe_url:
                    # Yeni exe-ni endiririk
                    r = requests.get(exe_url, timeout=30)
                    with open("TempMailAgent_new.exe", "wb") as f:
                        f.write(r.content)
                    
                    # Köməkçi bat faylını yaradırıq ki, exe-ni əvəz etsin
                    with open("update.bat", "w") as f:
                        f.write('@echo off\n')
                        f.write('timeout /t 2 /nobreak >nul\n')
                        f.write('taskkill /F /IM TempMailAgent.exe >nul 2>&1\n')
                        f.write('move /Y TempMailAgent_new.exe TempMailAgent.exe\n')
                        f.write('start TempMailAgent.exe\n')
                        f.write('del "%~f0"\n')
                    
                    # Bat faylını işə salırıq
                    subprocess.Popen(["update.bat"], shell=True)
                    sys.exit() # Cari proqramı bağlayırıq ki, bat işləyə bilsin
    except Exception as e:
        print(f"Güncəlləmə xətası: {e}")

if __name__ == "__main__":
    check_and_update()