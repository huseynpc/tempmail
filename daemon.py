import time
import requests
import json
import os
from dotenv import load_dotenv

# .env faylını yükləyirik
load_dotenv()
WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
BASE_URL = "https://api.mail.tm"
DATA_FILE = "mails.json"

def send_webhook(text):
    if not WEBHOOK_URL or "SENIN_LINK" in WEBHOOK_URL: return
    try:
        requests.post(WEBHOOK_URL, json={"content": text}, timeout=3)
    except: pass

def log_message(text):
    # Arxa fonda olduğu üçün konsola yox, fayla yazırıq
    with open("daemon_log.txt", "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {text}\n")

def get_active_account():
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                last_active = data.get("last_active")
                if last_active:
                    for acc in data.get("accounts", []):
                        if acc["email"] == last_active:
                            return acc
        except: pass
    return None

def relogin(account):
    try:
        res = requests.post(f"{BASE_URL}/token", json={"address": account["email"], "password": account["password"]}, timeout=5)
        if res.status_code == 200:
            return res.json().get("token")
    except: pass
    return None

def update_saved_token(email, new_token):
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for acc in data.get("accounts", []):
                if acc["email"] == email:
                    acc["token"] = new_token
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=4)
        except: pass

def main_loop():
    log_message("Arxa fon servisi başladı.")
    processed_ids = set()
    current_email = None
    current_token = None
    current_password = None

    while True:
        account = get_active_account()
        
        # Əgər aktiv hesab yoxsa, 5 dəqiqə gözlə
        if not account:
            time.sleep(300)
            continue

        # Əgər hesab dəyişibsə, tokenləri yenilə
        if current_email != account["email"]:
            current_email = account["email"]
            current_password = account["password"]
            current_token = account["token"]
            processed_ids.clear()
            log_message(f"Aktiv hesab dəyişdi: {current_email}")

        headers = {"Authorization": f"Bearer {current_token}"}
        
        try:
            res = requests.get(f"{BASE_URL}/messages", headers=headers, timeout=5)
            
            if res.status_code == 401:
                log_message("Token vaxtı keçdi, yenidən daxil olunur...")
                new_token = relogin(account)
                if new_token:
                    current_token = new_token
                    update_saved_token(current_email, new_token)
                    continue
                else:
                    log_message("Yenidən daxil olmaq alınmadı.")
                    time.sleep(60)
                    continue

            if res.status_code == 200:
                messages = res.json().get("hydra:member", [])
                for msg in messages:
                    msg_id = msg["id"]
                    if msg_id not in processed_ids:
                        processed_ids.add(msg_id)
                        
                        msg_data = requests.get(f"{BASE_URL}/messages/{msg_id}", headers=headers, timeout=5).json()
                        sender = msg_data.get("from", {}).get("address", "Məchul")
                        subject = msg_data.get("subject", "")
                        text_content = msg_data.get("text", "")
                        
                        # Sadə kod axtarışı (Regex)
                        import re
                        digits = re.findall(r"\b\d{4,8}\b", text_content)
                        code = digits[0] if digits else "Kod tapılmadı"
                        
                        log_message(f"Yeni məktub: {subject} | Kimdən: {sender} | Kod: {code}")
                        send_webhook(f"📧 **Yeni Məktub!**\n**Kimdən:** {sender}\n**Mövzu:** {subject}\n**Kod:** `{code}`")
        except Exception as e:
            log_message(f"Xəta: {e}")

        # Hər 15 saniyədən bir yoxla (serveri yormamaq üçün)
        time.sleep(15)

if __name__ == "__main__":
    main_loop()