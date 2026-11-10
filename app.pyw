import random
import re
import string
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import requests

BASE_URL = "https://api.mail.tm"


class TempMailApp:

    def __init__(self, root):
        self.root = root
        self.root.title("Temp Mail Generator & Auto-Verifier")
        self.root.geometry("620x550")
        self.root.resizable(False, False)

        # Dəyişənlər
        self.email = None
        self.password = None
        self.token = None
        self.is_listening = False
        self.processed_ids = set()

        # Dizayn Stilləri
        self.style = ttk.Style()
        self.style.theme_use("clam")

        self.setup_ui()

    def setup_ui(self):
        # Yuxarı düymələr paneli
        btn_frame = tk.Frame(self.root, bg="#f0f0f0", pady=10)
        btn_frame.pack(fill=tk.X, padx=10)

        self.btn_get = tk.Button(
            btn_frame,
            text="Müvəqqəti email əldə et",
            bg="#4CAF50",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self.get_email,
        )
        self.btn_get.pack(side=tk.LEFT, padx=5)

        self.btn_replace = tk.Button(
            btn_frame,
            text="Müvəqqəti emaili yenisi ilə əvəz et",
            bg="#2196F3",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self.replace_email,
            state=tk.DISABLED,
        )
        self.btn_replace.pack(side=tk.LEFT, padx=5)

        self.btn_close = tk.Button(
            btn_frame,
            text="Müvəqqəti emaili bağla",
            bg="#f44336",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self.close_email,
            state=tk.DISABLED,
        )
        self.btn_close.pack(side=tk.LEFT, padx=5)

        # Info Paneli (Email və Kod üçün)
        info_frame = tk.LabelFrame(
            self.root, text=" Məlumat Paneli ", font=("Arial", 10, "bold")
        )
        info_frame.pack(fill=tk.X, padx=15, pady=5)

        email_line_frame = tk.Frame(info_frame)
        email_line_frame.pack(fill=tk.X, padx=10, pady=5)

        self.lbl_email = tk.Label(
            email_line_frame,
            text="Temp Email: Henüz alınmayıb",
            font=("Consolas", 11, "bold"),
            fg="#333",
        )
        self.lbl_email.pack(side=tk.LEFT)

        self.btn_copy = tk.Button(
            email_line_frame,
            text="Kopyala",
            bg="#9C27B0",
            fg="white",
            font=("Arial", 8, "bold"),
            command=self.copy_email,
            state=tk.DISABLED,
        )
        self.btn_copy.pack(side=tk.LEFT, padx=10)

        self.lbl_code = tk.Label(
            info_frame,
            text="Verification code: -",
            font=("Consolas", 12, "bold"),
            fg="#d32f2f",
        )
        self.lbl_code.pack(anchor=tk.W, padx=10, pady=5)

        # Məktublar (Inbox) Paneli
        msg_frame = tk.LabelFrame(
            self.root, text=" Accepted Mails ", font=("Arial", 10, "bold")
        )
        msg_frame.pack(fill=tk.BOTH, expand=True, padx=15, pady=10)

        self.txt_messages = tk.Text(
            msg_frame, font=("Arial", 9), wrap=tk.WORD, state=tk.DISABLED
        )
        scrollbar = tk.Scrollbar(
            msg_frame, command=self.txt_messages.yview
        )
        self.txt_messages.configure(yscrollcommand=scrollbar.set)

        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_messages.pack(
            side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5
        )

    # --- MAIL.TM API ƏMƏLİYYATLARI ---

    def create_acc_request(self):
        try:
            res = requests.get(f"{BASE_URL}/domains", timeout=5)
            if res.status_code != 200:
                return None, None, None

            domain = res.json()["hydra:member"][0]["domain"]
            rand_str = "".join(
                random.choices(string.ascii_lowercase + string.digits, k=8)
            )
            email = f"user_{rand_str}@{domain}"
            password = "Pass_" + "".join(
                random.choices(string.ascii_letters + string.digits, k=8)
            )

            res_acc = requests.post(
                f"{BASE_URL}/accounts",
                json={"address": email, "password": password},
                timeout=5,
            )
            if res_acc.status_code != 201:
                return None, None, None

            res_token = requests.post(
                f"{BASE_URL}/token",
                json={"address": email, "password": password},
                timeout=5,
            )
            token = res_token.json().get("token")

            return email, password, token
        except:
            return None, None, None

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

            self.log_message("[+] Yeni email yaradıldı. İzləmə başladı...\n")

            self.is_listening = True
            threading.Thread(target=self.listen_inbox, daemon=True).start()
        else:
            self.lbl_email.config(text="Temp Email: Xəta baş verdi!")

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

        self.btn_get.config(state=tk.NORMAL)
        self.btn_replace.config(state=tk.DISABLED)
        self.btn_close.config(state=tk.DISABLED)
        self.btn_copy.config(state=tk.DISABLED)

        self.log_message("[-] Email bağlandı və dinləmə dayandırıldı.\n")

    def log_message(self, text):
        self.txt_messages.config(state=tk.NORMAL)
        self.txt_messages.insert(tk.END, text + "\n")
        self.txt_messages.see(tk.END)
        self.txt_messages.config(state=tk.DISABLED)

    # --- KOD ANALİZİ VƏ VİKİ FİLTRLƏMƏ ---

    def clean_html(self, raw_html):
        clean = re.sub(r"<style[^\n]*?>.*?</style>", "", raw_html, flags=re.DOTALL)
        clean = re.sub(r"<script[^\n]*?>.*?</script>", "", clean, flags=re.DOTALL)
        clean = re.sub(r"<[^>]+>", " ", clean)
        return " ".join(clean.split())

    def extract_code_from_clean_text(self, text):
        # Öncə bütün linkləri mətndən silirik ki, URL ID-ləri kod kimi seçilməsin
        text_without_urls = re.sub(r"https?://[^\s\"'>]+", "", text)

        # 1. 4-8 rəqəmli kodlar
        digits = re.findall(r"\b\d{4,8}\b", text_without_urls)
        if digits:
            return digits[0]

        # 2. Xüsusi doğrulama kodları (Məs: ABC-1234 və ya 6-8 simvol qarışıq)
        alphanumeric = re.findall(
            r"\b[A-Za-z0-9]{4,8}\b", text_without_urls
        )
        for match in alphanumeric:
            if any(c.isdigit() for c in match) and any(c.isalpha() for c in match):
                return match

        return None

    def fetch_webpage_text(self, url):
        try:
            # Pastebin linkini avtomatik RAW mətn rejiminə keçiririk
            if "pastebin.com/" in url and "/raw/" not in url:
                paste_id = url.rstrip("/").split("/")[-1]
                url = f"https://pastebin.com/raw/{paste_id}"

            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            }
            res = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
            if res.status_code == 200:
                return self.clean_html(res.text)
        except:
            pass
        return ""

    def analyze_message(self, subject, text_content, html_content):
        # 1. Məktubun birbaşa mətni daxilində kod axtarırıq
        raw_text = f"{subject} {text_content} {self.clean_html(html_content)}"
        code = self.extract_code_from_clean_text(raw_text)

        if code:
            return code

        # 2. Məktubda kod yoxdursa, keçid linklərini axtarırıq
        href_links = re.findall(r'href=["\'](https?://[^\s"\'>]+)["\']', html_content)
        plain_links = re.findall(r"https?://[^\s\"'>]+", text_content)

        all_links = list(dict.fromkeys(href_links + plain_links))

        for link in all_links:
            if "unsubscribe" in link.lower() or "cancel" in link.lower():
                continue

            webpage_text = self.fetch_webpage_text(link)
            if webpage_text:
                page_code = self.extract_code_from_clean_text(webpage_text)
                if page_code:
                    return page_code

        return "Kod tapılmadı"

    def listen_inbox(self):
        headers = {"Authorization": f"Bearer {self.token}"}

        while self.is_listening:
            try:
                res = requests.get(
                    f"{BASE_URL}/messages", headers=headers, timeout=5
                )
                if res.status_code == 200:
                    messages = res.json().get("hydra:member", [])

                    for msg in messages:
                        msg_id = msg["id"]
                        if msg_id not in self.processed_ids:
                            self.processed_ids.add(msg_id)

                            msg_data = requests.get(
                                f"{BASE_URL}/messages/{msg_id}",
                                headers=headers,
                                timeout=5,
                            ).json()

                            sender = msg_data.get("from", {}).get(
                                "address", "Məchul"
                            )
                            subject = msg_data.get("subject", "")
                            text_content = msg_data.get("text", "")
                            html_content = "".join(msg_data.get("html", []))

                            code = self.analyze_message(subject, text_content, html_content)

                            # Interfeysi yeniləmək
                            self.lbl_code.config(
                                text=f"Verification code: {code}"
                            )

                            out_text = (
                                f"Accepted Mails : {sender}\n"
                                f"Mövzu : {subject}\n"
                                f"Mesaj : {text_content.strip()}\n"
                                f"{'-'*40}"
                            )
                            self.log_message(out_text)

            except:
                pass

            time.sleep(4)


if __name__ == "__main__":
    root = tk.Tk()
    app = TempMailApp(root)
    root.mainloop()