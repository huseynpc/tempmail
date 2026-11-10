import random
import re
import string
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import requests
import json
import os
import webbrowser
import datetime
from dotenv import load_dotenv

load_dotenv()
WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL", "")
BASE_URL = "https://api.mail.tm"
DATA_FILE = "mails.json"

class TempMailApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Temp Mail Generator & Auto-Verifier (Pro)")
        self.root.geometry("850x680")
        self.root.configure(bg="#2b2b2b")
        self.root.resizable(False, False)

        self.email = None
        self.password = None
        self.token = None
        self.is_listening = False
        self.processed_ids = set()
        
        self.saved_accounts = self.load_data()
        self.last_active_email = None

        self.style = ttk.Style()
        self.style.theme_use("clam")
        self.style.configure("TNotebook", background="#2b2b2b", borderwidth=0)
        self.style.configure("TNotebook.Tab", background="#3c3f41", foreground="white", padding=[10, 5])
        self.style.map("TNotebook.Tab", background=[("selected", "#4CAF50")])

        self.setup_ui()
        self.auto_restore_last_session()

    def setup_ui(self):
        # Versiya və Tarix Paneli (Sol Üst)
        top_info = tk.Frame(self.root, bg="#2b2b2b")
        top_info.pack(fill=tk.X, padx=10, pady=(5, 0))
        
        try:
            with open("version.txt", "r") as f:
                ver = f.read().strip()
        except:
            ver = "1.0.0"
            
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        lbl_ver = tk.Label(top_info, text=f"Versiya: v{ver} | Tarix: {now}", bg="#2b2b2b", fg="#888888", font=("Segoe UI", 8))
        lbl_ver.pack(side=tk.LEFT)

        btn_frame = tk.Frame(self.root, bg="#2b2b2b", pady=10)
        btn_frame.pack(fill=tk.X, padx=10)

        btn_style = {"font": ("Segoe UI", 9, "bold"), "bd": 0, "padx": 10, "pady": 5, "cursor": "hand2"}

        self.btn_get = tk.Button(btn_frame, text="+ Yeni Email", bg="#4CAF50", fg="white", command=self.get_email, **btn_style)
        self.btn_get.pack(side=tk.LEFT, padx=5)

        self.btn_restore = tk.Button(btn_frame, text="Keçmiş Maillər", bg="#FF9800", fg="white", command=self.show_saved_accounts, **btn_style)
        self.btn_restore.pack(side=tk.LEFT, padx=5)

        self.btn_replace = tk.Button(btn_frame, text="Dəyişdir", bg="#2196F3", fg="white", command=self.replace_email, state=tk.DISABLED, **btn_style)
        self.btn_replace.pack(side=tk.LEFT, padx=5)

        self.btn_close = tk.Button(btn_frame, text="Bağla", bg="#f44336", fg="white", command=self.close_email, state=tk.DISABLED, **btn_style)
        self.btn_close.pack(side=tk.LEFT, padx=5)

        self.lbl_status = tk.Label(btn_frame, text="Status: Offline", bg="#2b2b2b", fg="#FF9800", font=("Segoe UI", 9, "bold"))
        self.lbl_status.pack(side=tk.RIGHT, padx=10)

        info_frame = tk.Frame(self.root, bg="#333333", bd=1, relief=tk.SOLID)
        info_frame.pack(fill=tk.X, padx=15, pady=5)

        email_line_frame = tk.Frame(info_frame, bg="#333333")
        email_line_frame.pack(fill=tk.X, padx=10, pady=5)

        self.lbl_email = tk.Label(email_line_frame, text="Temp Email: Gözlənilir...", font=("Consolas", 11, "bold"), fg="#00ffcc", bg="#333333")
        self.lbl_email.pack(side=tk.LEFT)

        self.btn_copy = tk.Button(email_line_frame, text="Kopyala", bg="#9C27B0", fg="white", command=self.copy_email, state=tk.DISABLED, font=("Segoe UI", 8, "bold"), bd=0)
        self.btn_copy.pack(side=tk.LEFT, padx=10)

        self.lbl_code = tk.Label(info_frame, text="Verification code: -", font=("Consolas", 12, "bold"), fg="#ff5555", bg="#333333")
        self.lbl_code.pack(anchor=tk.W, padx=10, pady=5)

        main_pane = tk.PanedWindow(self.root, orient=tk.HORIZONTAL, bg="#2b2b2b", sashwidth=4)
        main_pane.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

        left_frame = tk.LabelFrame(main_pane, text=" Sistem Logları ", bg="#2b2b2b", fg="white", font=("Segoe UI", 9, "bold"))
        self.txt_messages = tk.Text(left_frame, font=("Consolas", 9), wrap=tk.WORD, state=tk.DISABLED, bg="#1e1e1e", fg="#cccccc", bd=0)
        scrollbar_l = tk.Scrollbar(left_frame, command=self.txt_messages.yview)
        self.txt_messages.configure(yscrollcommand=scrollbar_l.set)
        scrollbar_l.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_messages.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        main_pane.add(left_frame, minsize=300)

        right_frame = tk.LabelFrame(main_pane, text=" Gələn Məktublar ", bg="#2b2b2b", fg="white", font=("Segoe UI", 9, "bold"))
        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        main_pane.add(right_frame, minsize=350)

    # --- WEBHOOK VƏ LİNK DƏSTƏYİ ---
    def send_webhook(self, text):
        if not WEBHOOK_URL or "SENIN_LINK" in WEBHOOK_URL: return
        try:
            requests.post(WEBHOOK_URL, json={"content": text}, timeout=3)
        except: pass

    def make_links_clickable(self, text_widget, text):
        # Mətni yazırıq, amma linkləri klikləyə bilək deyə tag ilə əlavə edirik
        text_widget.insert(tk.END, text)
        start = "1.0"
        while True:
            start = text_widget.search(r"https?://[^\s\"'>]+", start, stopindex=tk.END, regexp=True)
            if not start: break
            end = text_widget.index(f"{start} wordend")
            tag_name = f"link_{start}"
            text_widget.tag_add(tag_name, start, end)
            text_widget.tag_config(tag_name, foreground="#00aaff", underline=True)
            # Linkə klikləyəndə brauzerdə aç
            text_widget.tag_bind(tag_name, "<Button-1>", lambda e, url=text_widget.get(start, end): webbrowser.open(url))
            start = end

    # --- YADDAŞ ---
    def load_data(self):
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.last_active_email = data.get("last_active", None)
                    return data.get("accounts", [])
            except: return []
        return []

    def save_data(self):
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump({"last_active": self.email, "accounts": self.saved_accounts}, f, indent=4)

    def add_to_saved(self, email, password, token):
        for acc in self.saved_accounts:
            if acc["email"] == email:
                acc["token"] = token
                acc["password"] = password
                self.save_data()
                return
        self.saved_accounts.append({"email": email, "password": password, "token": token})
        self.save_data()

    def auto_restore_last_session(self):
        if self.last_active_email:
            self.log_message(f"[*] Son sessiya tapıldı: {self.last_active_email}")
            for acc in self.saved_accounts:
                if acc["email"] == self.last_active_email:
                    self.restore_email(acc["email"], acc["password"], acc["token"])
                    break

    # --- MAIL.TM API ---
    def create_acc_request(self):
        try:
            res = requests.get(f"{BASE_URL}/domains", timeout=5)
            if res.status_code != 200: return None, None, None

            domain = res.json()["hydra:member"][0]["domain"]
            rand_str = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
            email = f"user_{rand_str}@{domain}"
            password = "Pass_" + "".join(random.choices(string.ascii_letters + string.digits, k=8))

            res_acc = requests.post(f"{BASE_URL}/accounts", json={"address": email, "password": password}, timeout=5)
            if res_acc.status_code != 201: return None, None, None

            res_token = requests.post(f"{BASE_URL}/token", json={"address": email, "password": password}, timeout=5)
            token = res_token.json().get("token")
            return email, password, token
        except: return None, None, None

    def get_email(self):
        self.lbl_email.config(text="Temp Email: Yaranır...")
        self.root.update()
        email, password, token = self.create_acc_request()
        if email and token:
            self.email = email
            self.password = password
            self.token = token
            self.processed_ids.clear()

            self.lbl_email.config(text=f"Temp Email: {self.email}")
            self.lbl_code.config(text="Verification code: -")
            self.btn_get.config(state=tk.DISABLED)
            self.btn_replace.config(state=tk.NORMAL)
            self.btn_close.config(state=tk.NORMAL)
            self.btn_copy.config(state=tk.NORMAL)

            self.log_message(f"[+] Yeni email yaradıldı: {email}")
            self.add_to_saved(self.email, self.password, self.token)
            self.send_webhook(f"🆕 **Yeni Email Yaradıldı:** `{email}`")

            self.is_listening = True
            threading.Thread(target=self.listen_inbox, daemon=True).start()
            self.start_keep_alive()

    def copy_email(self):
        if self.email:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.email)
            self.root.update()

    def replace_email(self):
        self.close_email()
        self.get_email()

    def close_email(self):
        self.is_listening = False
        self.email = None
        self.token = None
        self.lbl_email.config(text="Temp Email: Bağlandı")
        self.lbl_code.config(text="Verification code: -")
        self.lbl_status.config(text="Status: Offline", fg="#FF9800")

        self.btn_get.config(state=tk.NORMAL)
        self.btn_replace.config(state=tk.DISABLED)
        self.btn_close.config(state=tk.DISABLED)
        self.btn_copy.config(state=tk.DISABLED)

        for tab in self.notebook.tabs():
            self.notebook.forget(tab)
        self.log_message("[-] Email bağlandı.")

    def log_message(self, text):
        self.txt_messages.config(state=tk.NORMAL)
        self.txt_messages.insert(tk.END, text + "\n")
        self.txt_messages.see(tk.END)
        self.txt_messages.config(state=tk.DISABLED)

    def start_keep_alive(self):
        def loop():
            while self.is_listening and self.email:
                try:
                    headers = {"Authorization": f"Bearer {self.token}"}
                    requests.get(f"{BASE_URL}/messages", headers=headers, timeout=5)
                    time.sleep(6 * 3600)
                except:
                    time.sleep(60)
        threading.Thread(target=loop, daemon=True).start()

    def clean_html(self, raw_html):
        clean = re.sub(r"<style[^\n]*?>.*?</style>", "", raw_html, flags=re.DOTALL)
        clean = re.sub(r"<script[^\n]*?>.*?</script>", "", clean, flags=re.DOTALL)
        clean = re.sub(r"<[^>]+>", " ", clean)
        return " ".join(clean.split())

    def extract_code_from_clean_text(self, text):
        text_without_urls = re.sub(r"https?://[^\s\"'>]+", "", text)
        digits = re.findall(r"\b\d{4,8}\b", text_without_urls)
        if digits: return digits[0]
        alphanumeric = re.findall(r"\b[A-Za-z0-9]{4,8}\b", text_without_urls)
        for match in alphanumeric:
            if any(c.isdigit() for c in match) and any(c.isalpha() for c in match): return match
        return None

    def fetch_webpage_text(self, url):
        try:
            if "pastebin.com/" in url and "/raw/" not in url:
                paste_id = url.rstrip("/").split("/")[-1]
                url = f"https://pastebin.com/raw/{paste_id}"
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
            if res.status_code == 200: return self.clean_html(res.text)
        except: pass
        return ""

    def analyze_message(self, subject, text_content, html_content):
        raw_text = f"{subject} {text_content} {self.clean_html(html_content)}"
        code = self.extract_code_from_clean_text(raw_text)
        if code: return code

        href_links = re.findall(r'href=["\'](https?://[^\s"\'>]+)["\']', html_content)
        plain_links = re.findall(r"https?://[^\s\"'>]+", text_content)
        all_links = list(dict.fromkeys(href_links + plain_links))

        for link in all_links:
            if "unsubscribe" in link.lower() or "cancel" in link.lower(): continue
            webpage_text = self.fetch_webpage_text(link)
            if webpage_text:
                page_code = self.extract_code_from_clean_text(webpage_text)
                if page_code: return page_code
        return "Kod tapılmadı"

    def listen_inbox(self):
        headers = {"Authorization": f"Bearer {self.token}"}
        while self.is_listening:
            try:
                res = requests.get(f"{BASE_URL}/messages", headers=headers, timeout=5)
                
                if res.status_code == 401:
                    if self.re_login(): headers = {"Authorization": f"Bearer {self.token}"}
                    else: self.close_email(); break
                
                if res.status_code == 200:
                    self.lbl_status.config(text="Status: Online", fg="#4CAF50")
                    messages = res.json().get("hydra:member", [])
                    for msg in messages:
                        msg_id = msg["id"]
                        if msg_id not in self.processed_ids:
                            self.processed_ids.add(msg_id)
                            msg_data = requests.get(f"{BASE_URL}/messages/{msg_id}", headers=headers, timeout=5).json()
                            sender = msg_data.get("from", {}).get("address", "Məchul")
                            subject = msg_data.get("subject", "")
                            
                            # HTML varsa text kimi təmizləyirik
                            raw_text = msg_data.get("text", "")
                            html_content = "".join(msg_data.get("html", []))
                            if not raw_text.strip(): raw_text = self.clean_html(html_content)

                            code = self.analyze_message(subject, raw_text, html_content)
                            self.lbl_code.config(text=f"Verification code: {code}")
                            
                            # Discord-a tam mesaj və linklərlə göndəririk
                            msg_short = raw_text[:1500] # Limit
                            discord_msg = (f"📧 **Yeni Məktub!**\n"
                                           f"**Kimdən:** {sender}\n"
                                           f"**Mövzu:** {subject}\n"
                                           f"**Kod:** `{code}`\n\n"
                                           f"**Mətn:**\n{msg_short}")
                            self.send_webhook(discord_msg)
                            
                            self.create_mail_tab(sender, subject, raw_text, code)
            except: 
                self.lbl_status.config(text="Status: Offline", fg="#FF9800")
            time.sleep(4)

    def re_login(self):
        try:
            res_token = requests.post(f"{BASE_URL}/token", json={"address": self.email, "password": self.password}, timeout=5)
            if res_token.status_code == 200:
                self.token = res_token.json().get("token")
                self.add_to_saved(self.email, self.password, self.token)
                return True
        except: pass
        return False

    def create_mail_tab(self, sender, subject, text, code):
        frame = tk.Frame(self.notebook, bg="#1e1e1e")
        
        # Skroll üçün Text
        txt = tk.Text(frame, font=("Consolas", 9), wrap=tk.WORD, bg="#1e1e1e", fg="#cccccc", bd=0)
        scrollbar = tk.Scrollbar(frame, command=txt.yview)
        txt.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        content = f"Kimdən: {sender}\nMövzu: {subject}\n\nKod: {code}\n\n{'-'*40}\n\n"
        txt.insert(tk.END, content)
        
        # Linkləri klikləyə bilək deyə funksiyanı çağırırıq
        self.make_links_clickable(txt, text)
        
        txt.config(state=tk.DISABLED)

        tab_title = subject[:15] + "..." if len(subject) > 15 else subject
        if not tab_title: tab_title = sender[:15]

        self.notebook.add(frame, text=tab_title)
        self.notebook.select(frame)

    def show_saved_accounts(self):
        win = tk.Toplevel(self.root)
        win.title("Keçmiş Maillər")
        win.geometry("400x300")
        win.configure(bg="#2b2b2b")

        listbox = tk.Listbox(win, font=("Consolas", 10), bg="#1e1e1e", fg="white", selectbackground="#4CAF50")
        listbox.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        for acc in self.saved_accounts:
            listbox.insert(tk.END, acc["email"])

        def restore():
            sel = listbox.curselection()
            if not sel: return
            acc = self.saved_accounts[sel[0]]
            win.destroy()
            self.restore_email(acc["email"], acc["password"], acc["token"])

        tk.Button(win, text="Bərpa Et", bg="#4CAF50", fg="white", font=("Segoe UI", 9, "bold"), command=restore).pack(pady=10)

    def restore_email(self, email, password, token):
        self.close_email()
        self.email = email
        self.password = password
        self.token = token
        self.processed_ids.clear()

        self.lbl_email.config(text=f"Temp Email: {self.email}")
        self.btn_get.config(state=tk.DISABLED)
        self.btn_replace.config(state=tk.NORMAL)
        self.btn_close.config(state=tk.NORMAL)
        self.btn_copy.config(state=tk.NORMAL)

        self.log_message(f"[+] Email bərpa edildi: {email}")
        self.re_login()

        self.is_listening = True
        threading.Thread(target=self.listen_inbox, daemon=True).start()
        self.start_keep_alive()

# main.py üçün qlobal dəyişənlər
root = None
app = None

def run_app():
    global root, app
    root = tk.Tk()
    app = TempMailApp(root)
    root.mainloop()

if __name__ == "__main__":
    run_app()