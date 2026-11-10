import os
import sys
import subprocess
import requests
from dotenv import load_dotenv

def check_and_update():
    load_dotenv()
    repo = os.getenv("GITHUB_REPO")
    current_version = os.getenv("CURRENT_VERSION", "1.0.0")
    
    if not repo:
        return False

    url = f"https://raw.githubusercontent.com/{repo}/main/version.txt"
    
    try:
        res = requests.get(url, timeout=5)
        if res.status_code == 200:
            latest_version = res.text.strip()
            if latest_version != current_version:
                print(f"Yeni versiya tapıldı: {latest_version}. Güncəllənir...")
                subprocess.run(["git", "pull"], check=True, cwd=os.path.dirname(os.path.abspath(__file__)))
                
                env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
                if os.path.exists(env_path):
                    with open(env_path, "r") as f:
                        lines = f.readlines()
                    with open(env_path, "w") as f:
                        for line in lines:
                            if line.startswith("CURRENT_VERSION"):
                                f.write(f"CURRENT_VERSION={latest_version}\n")
                            else:
                                f.write(line)
                
                print("Güncəlləmə bitdi. Proqram yenidən başladılır...")
                os.execv(sys.executable, ['python'] + sys.argv)
                return True
    except Exception as e:
        print(f"Güncəlləmə xətası: {e}")
    
    return False

if __name__ == "__main__":
    check_and_update()
