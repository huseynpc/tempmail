import datetime
import os
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import List, Optional
import webbrowser

from core.models import EmailMessage, TempAccount
from core.storage import AccountStorage
from providers.mail_tm import MailTmProvider


PALETTE = {
    "bg_dark": "#0d0b14",
    "bg_panel": "#151221",
    "bg_card": "#1d182e",
    "bg_hover": "#282140",
    "accent": "#7c3aed",
    "accent_hover": "#6d28d9",
    "accent_soft": "#2e1f5e",
    "text_main": "#f3f0ff",
    "text_muted": "#9b93b8",
    "code_fg": "#c084fc",
    "ok_fg": "#34d399",
    "warn_fg": "#fbbf24",
    "err_fg": "#f87171",
    "border": "#2a2340",
}


class TempMailApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Temp Mail Pro")
        self.root.geometry("1120x700")
        self.root.minsize(920, 560)
        self.root.configure(bg=PALETTE["bg_dark"])

        self.provider = MailTmProvider()
        self.storage = AccountStorage("mails.json")

        self.saved_accounts: List[TempAccount] = self.storage.load_accounts()
        self.last_active_email: Optional[str] = self.storage.last_active_email

        self.current_account: Optional[TempAccount] = None
        self.is_listening: bool = False
        self.processed_ids = set()
        self.messages: List[EmailMessage] = []
        self.filter_mode: str = "all"
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self.refresh_email_list())

        self._configure_styles()
        self._build_ui()
        self._auto_restore_last_session()

    def _configure_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Dark.TCombobox",
            fieldbackground=PALETTE["bg_card"],
            background=PALETTE["bg_card"],
            foreground=PALETTE["text_main"],
            arrowcolor=PALETTE["text_main"],
            bordercolor=PALETTE["border"],
            lightcolor=PALETTE["bg_card"],
            darkcolor=PALETTE["bg_card"],
        )

    def _ui(self, fn, *args, **kwargs) -> None:
        try:
            if self.root.winfo_exists():
                self.root.after(0, lambda: fn(*args, **kwargs))
        except Exception:
            pass

    def _read_version(self) -> str:
        exe_dir = os.path.dirname(
            os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)
        )
        candidates = [
            os.path.join(exe_dir, "version.txt"),
            os.path.join(os.getcwd(), "version.txt"),
        ]
        for ver_path in candidates:
            if os.path.exists(ver_path):
                try:
                    with open(ver_path, "r", encoding="utf-8") as f:
                        val = f.read().strip()
                        if val:
                            return val
                except Exception:
                    pass
        return "3.1.8"

    def _build_ui(self) -> None:
        top_bar = tk.Frame(self.root, bg=PALETTE["bg_panel"], height=44)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)

        ver = self._read_version()
        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        tk.Label(
            top_bar,
            text=f"TEMP MAIL PRO  |  v{ver}  |  {now}",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_main"],
            font=("Segoe UI", 9, "bold"),
        ).pack(side=tk.LEFT, padx=14)

        self.lbl_status = tk.Label(
            top_bar,
            text="Status: Offline",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["warn_fg"],
            font=("Segoe UI", 9, "bold"),
        )
        self.lbl_status.pack(side=tk.RIGHT, padx=14)

        body = tk.PanedWindow(
            self.root,
            orient=tk.HORIZONTAL,
            bg=PALETTE["border"],
            sashwidth=3,
            sashrelief=tk.FLAT,
        )
        body.pack(fill=tk.BOTH, expand=True)

        left_panel = tk.Frame(body, bg=PALETTE["bg_panel"], width=250)
        left_panel.pack_propagate(False)
        self._build_left_panel(left_panel)
        body.add(left_panel, minsize=210)

        center_panel = tk.Frame(body, bg=PALETTE["bg_dark"], width=360)
        center_panel.pack_propagate(False)
        self._build_center_panel(center_panel)
        body.add(center_panel, minsize=280)

        right_panel = tk.Frame(body, bg=PALETTE["bg_panel"])
        self._build_right_panel(right_panel)
        body.add(right_panel, minsize=340)

    def _make_btn(self, parent, text: str, cmd, bg: str = PALETTE["accent"], fg: str = "#ffffff") -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=PALETTE["accent_hover"],
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            bd=0,
            padx=10,
            pady=6,
            cursor="hand2",
        )

    def _build_left_panel(self, parent: tk.Frame) -> None:
        tk.Label(
            parent,
            text="HESAB İDARƏSİ",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(12, 6))

        btn_grid = tk.Frame(parent, bg=PALETTE["bg_panel"])
        btn_grid.pack(fill=tk.X, padx=10)

        self.btn_get = self._make_btn(btn_grid, "+ Yeni Email", self.create_new_account_async, bg=PALETTE["accent"])
        self.btn_get.pack(fill=tk.X, pady=2)

        row2 = tk.Frame(btn_grid, bg=PALETTE["bg_panel"])
        row2.pack(fill=tk.X, pady=2)

        self.btn_replace = self._make_btn(row2, "Dəyişdir", self.replace_account_async, bg=PALETTE["bg_card"])
        self.btn_replace.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 2))
        self.btn_replace.config(state=tk.DISABLED)

        self.btn_close = self._make_btn(row2, "Bağla", self.close_account, bg=PALETTE["bg_card"])
        self.btn_close.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(2, 0))
        self.btn_close.config(state=tk.DISABLED)

        acc_card = tk.Frame(parent, bg=PALETTE["bg_card"], highlightbackground=PALETTE["border"], highlightthickness=1)
        acc_card.pack(fill=tk.X, padx=10, pady=10)

        self.lbl_email = tk.Label(
            acc_card,
            text="Aktiv ünvan yoxdur",
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=("Consolas", 9, "bold"),
            wraplength=215,
            justify=tk.LEFT,
        )
        self.lbl_email.pack(anchor=tk.W, padx=8, pady=(8, 4))

        self.btn_copy_email = self._make_btn(acc_card, "Ünvanı Kopyala", self.copy_email, bg=PALETTE["accent_soft"])
        self.btn_copy_email.pack(fill=tk.X, padx=8, pady=(0, 8))
        self.btn_copy_email.config(state=tk.DISABLED)

        tk.Label(
            parent,
            text="BÖLMƏLƏR",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(6, 4))

        for label, mode in [("Bütün məktublar", "all"), ("OTP kodlu olanlar", "otp"), ("Oxunmamışlar", "unread")]:
            b = tk.Button(
                parent,
                text=label,
                command=lambda m=mode: self._set_filter(m),
                bg=PALETTE["bg_panel"],
                fg=PALETTE["text_main"],
                activebackground=PALETTE["bg_hover"],
                activeforeground="#ffffff",
                anchor=tk.W,
                bd=0,
                padx=12,
                pady=6,
                font=("Segoe UI", 9),
                cursor="hand2",
            )
            b.pack(fill=tk.X, padx=6, pady=1)

        tk.Label(
            parent,
            text="KEÇMİŞ HESAPLAR",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor=tk.W, padx=12, pady=(12, 4))

        hist_frame = tk.Frame(parent, bg=PALETTE["bg_panel"])
        hist_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 6))

        self.lst_accounts = tk.Listbox(
            hist_frame,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            selectbackground=PALETTE["accent"],
            selectforeground="#ffffff",
            bd=0,
            highlightthickness=0,
            font=("Consolas", 8),
        )
        self.lst_accounts.pack(fill=tk.BOTH, expand=True)
        self.lst_accounts.bind("<Double-Button-1>", lambda _e: self._restore_selected_from_list())

        self._make_btn(parent, "Seçilmiş Hesabı Aç", self._restore_selected_from_list, bg=PALETTE["bg_card"]).pack(
            fill=tk.X, padx=10, pady=(0, 10)
        )
        self._refresh_accounts_listbox()

    def _build_center_panel(self, parent: tk.Frame) -> None:
        header = tk.Frame(parent, bg=PALETTE["bg_panel"])
        header.pack(fill=tk.X, padx=10, pady=(10, 6))

        tk.Label(
            header,
            text="GƏLƏN MƏKTUBLAR",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT, padx=8, pady=6)

        search_box = tk.Entry(
            parent,
            textvariable=self.search_var,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            insertbackground=PALETTE["text_main"],
            bd=0,
            font=("Segoe UI", 9),
        )
        search_box.pack(fill=tk.X, padx=10, pady=(0, 8), ipady=6)

        list_wrap = tk.Frame(parent, bg=PALETTE["bg_dark"])
        list_wrap.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        self.lst_messages = tk.Listbox(
            list_wrap,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            selectbackground=PALETTE["accent"],
            selectforeground="#ffffff",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 9),
        )
        sb = tk.Scrollbar(list_wrap, command=self.lst_messages.yview)
        self.lst_messages.configure(yscrollcommand=sb.set)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        self.lst_messages.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.lst_messages.bind("<<ListboxSelect>>", self._on_message_select)

    def _build_right_panel(self, parent: tk.Frame) -> None:
        otp_bar = tk.Frame(parent, bg=PALETTE["bg_card"], highlightbackground=PALETTE["border"], highlightthickness=1)
        otp_bar.pack(fill=tk.X, padx=12, pady=(12, 8))

        self.lbl_code = tk.Label(
            otp_bar,
            text="Kod: -",
            bg=PALETTE["bg_card"],
            fg=PALETTE["code_fg"],
            font=("Consolas", 12, "bold"),
        )
        self.lbl_code.pack(side=tk.LEFT, padx=12, pady=10)

        self.btn_copy_code = self._make_btn(otp_bar, "Kodu Kopyala", self.copy_code, bg=PALETTE["accent"])
        self.btn_copy_code.pack(side=tk.RIGHT, padx=10, pady=8)

        reader_wrap = tk.Frame(parent, bg=PALETTE["bg_card"])
        reader_wrap.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

        self.txt_reader = tk.Text(
            reader_wrap,
            bg=PALETTE["bg_card"],
            fg=PALETTE["text_main"],
            font=("Consolas", 9),
            wrap=tk.WORD,
            bd=0,
            state=tk.DISABLED,
        )
        sb_r = tk.Scrollbar(reader_wrap, command=self.txt_reader.yview)
        self.txt_reader.configure(yscrollcommand=sb_r.set)
        sb_r.pack(side=tk.RIGHT, fill=tk.Y)
        self.txt_reader.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=8, pady=8)

        log_wrap = tk.LabelFrame(
            parent,
            text=" Sistem Logu ",
            bg=PALETTE["bg_panel"],
            fg=PALETTE["text_muted"],
            font=("Segoe UI", 8, "bold"),
            bd=1,
            relief=tk.SOLID,
        )
        log_wrap.pack(fill=tk.X, padx=12, pady=(0, 12))

        self.txt_log = tk.Text(
            log_wrap,
            height=5,
            bg=PALETTE["bg_dark"],
            fg=PALETTE["text_muted"],
            font=("Consolas", 8),
            wrap=tk.WORD,
            bd=0,
            state=tk.DISABLED,
        )
        self.txt_log.pack(fill=tk.X, padx=6, pady=6)
        self._log(f"[i] Versiya aktivdir: v{self._read_version()}")

    def _log(self, msg: str) -> None:
        def _write():
            self.txt_log.config(state=tk.NORMAL)
            self.txt_log.insert(tk.END, f"{msg}\n")
            self.txt_log.see(tk.END)
            self.txt_log.config(state=tk.DISABLED)

        self._ui(_write)

    def _refresh_accounts_listbox(self) -> None:
        def _update():
            self.lst_accounts.delete(0, tk.END)
            for acc in self.saved_accounts:
                prefix = "* " if self.current_account and acc.email == self.current_account.email else "  "
                self.lst_accounts.insert(tk.END, f"{prefix}{acc.email}")

        self._ui(_update)

    def _upsert_account(self, acc: TempAccount) -> None:
        for idx, existing in enumerate(self.saved_accounts):
            if existing.email == acc.email:
                self.saved_accounts[idx] = acc
                self.storage.save_accounts(self.saved_accounts, acc.email)
                self._refresh_accounts_listbox()
                return
        self.saved_accounts.append(acc)
        self.storage.save_accounts(self.saved_accounts, acc.email)
        self._refresh_accounts_listbox()

    def _auto_restore_last_session(self) -> None:
        if not self.last_active_email:
            return
        for acc in self.saved_accounts:
            if acc.email == self.last_active_email:
                self._log(f"[*] Son sessiya bərpa edilir: {acc.email}")
                self._activate_account_async(acc, refresh_token=True)
                break

    def create_new_account_async(self) -> None:
        self.btn_get.config(state=tk.DISABLED)
        self.lbl_email.config(text="Ünvan yaradılır...")
        self._log("[*] Yeni hesab yaradılır...")

        def worker():
            acc = self.provider.create_account()
            self._ui(self._on_new_account_created, acc)

        threading.Thread(target=worker, daemon=True).start()

    def _on_new_account_created(self, acc: Optional[TempAccount]) -> None:
        self.btn_get.config(state=tk.NORMAL)
        if not acc or not acc.token:
            self.lbl_email.config(text="Ünvan yaradıla bilmədi")
            self._log("[!] Hesab yaradılarkən xəta baş verdi.")
            return

        self._stop_listener()
        self.current_account = acc
        self.processed_ids.clear()
        self.messages.clear()
        self.refresh_email_list()
        self._clear_reader()

        self.lbl_email.config(text=acc.email)
        self.lbl_code.config(text="Kod: -")
        self.btn_get.config(state=tk.DISABLED)
        self.btn_replace.config(state=tk.NORMAL)
        self.btn_close.config(state=tk.NORMAL)
        self.btn_copy_email.config(state=tk.NORMAL)

        self._upsert_account(acc)
        self._log(f"[+] Yeni hesab hazırdır: {acc.email}")
        self._start_listener()

    def replace_account_async(self) -> None:
        self.close_account()
        self.create_new_account_async()

    def close_account(self) -> None:
        self._stop_listener()
        self.current_account = None
        self.messages.clear()
        self.refresh_email_list()
        self._clear_reader()

        self.lbl_email.config(text="Aktiv ünvan yoxdur")
        self.lbl_code.config(text="Kod: -")
        self.lbl_status.config(text="Status: Offline", fg=PALETTE["warn_fg"])

        self.btn_get.config(state=tk.NORMAL)
        self.btn_replace.config(state=tk.DISABLED)
        self.btn_close.config(state=tk.DISABLED)
        self.btn_copy_email.config(state=tk.DISABLED)
        self._refresh_accounts_listbox()
        self._log("[-] Sessiya bağlandı.")

    def _restore_selected_from_list(self) -> None:
        sel = self.lst_accounts.curselection()
        if not sel:
            return
        acc = self.saved_accounts[sel[0]]
        self._activate_account_async(acc, refresh_token=True)

    def _activate_account_async(self, acc: TempAccount, refresh_token: bool = True) -> None:
        self._stop_listener()
        self.current_account = acc
        self.processed_ids.clear()
        self.messages.clear()
        self.refresh_email_list()
        self._clear_reader()

        self.lbl_email.config(text=acc.email)
        self.lbl_code.config(text="Kod: -")
        self.btn_get.config(state=tk.DISABLED)
        self.btn_replace.config(state=tk.NORMAL)
        self.btn_close.config(state=tk.NORMAL)
        self.btn_copy_email.config(state=tk.NORMAL)
        self._refresh_accounts_listbox()
        self._log(f"[*] Hesab açıldı: {acc.email}")

        def worker():
            if refresh_token or not acc.token:
                token = self.provider.authenticate(acc.email, acc.password)
                if token:
                    acc.token = token
            self._ui(self._upsert_account, acc)
            self._start_listener()

        threading.Thread(target=worker, daemon=True).start()

    def _start_listener(self) -> None:
        self.is_listening = True
        threading.Thread(target=self._poll_loop, daemon=True).start()

    def _stop_listener(self) -> None:
        self.is_listening = False

    def _poll_loop(self) -> None:
        while self.is_listening and self.current_account:
            acc = self.current_account
            token = acc.token
            if not token:
                time.sleep(3)
                continue

            status, raw_msgs = self.provider.list_messages(token)
            if status == 401:
                new_token = self.provider.authenticate(acc.email, acc.password)
                if new_token:
                    acc.token = new_token
                    self._ui(self._upsert_account, acc)
                    continue
                self._ui(self.close_account)
                break

            if status == 200:
                self._ui(self.lbl_status.config, text="Status: Online", fg=PALETTE["ok_fg"])
                new_added = False
                for item in raw_msgs:
                    msg_id = str(item.get("id", ""))
                    if not msg_id or msg_id in self.processed_ids:
                        continue
                    self.processed_ids.add(msg_id)
                    msg_obj = self.provider.get_message(acc.token or token, msg_id)
                    if msg_obj:
                        self.messages.insert(0, msg_obj)
                        new_added = True
                        if msg_obj.code != "Kod tapılmadı":
                            self._ui(self.lbl_code.config, text=f"Kod: {msg_obj.code}")
                        self._log(f"[+] Yeni məktub: {msg_obj.subject or msg_obj.sender}")

                if new_added:
                    self._ui(self.refresh_email_list)
            else:
                self._ui(self.lbl_status.config, text="Status: Offline", fg=PALETTE["warn_fg"])

            for _ in range(40):
                if not self.is_listening:
                    break
                time.sleep(0.1)

    def _set_filter(self, mode: str) -> None:
        self.filter_mode = mode
        self.refresh_email_list()

    def _filtered_messages(self) -> List[EmailMessage]:
        query = self.search_var.get().strip().lower()
        result: List[EmailMessage] = []
        for m in self.messages:
            if self.filter_mode == "otp" and m.code == "Kod tapılmadı":
                continue
            if self.filter_mode == "unread" and m.is_read:
                continue
            if query:
                haystack = f"{m.sender} {m.subject} {m.text} {m.code}".lower()
                if query not in haystack:
                    continue
            result.append(m)
        return result

    def refresh_email_list(self) -> None:
        self._shown_messages = self._filtered_messages()
        self.lst_messages.delete(0, tk.END)
        for m in self._shown_messages:
            otp_tag = f"[{m.code}] " if m.code != "Kod tapılmadı" else ""
            unread_tag = "• " if not m.is_read else "  "
            subj = m.subject or "(Mövzusuz)"
            self.lst_messages.insert(tk.END, f"{unread_tag}{otp_tag}{subj} — {m.sender}")

    def _on_message_select(self, _event=None) -> None:
        sel = self.lst_messages.curselection()
        if not sel or not hasattr(self, "_shown_messages"):
            return
        idx = sel[0]
        if idx >= len(self._shown_messages):
            return
        msg = self._shown_messages[idx]
        msg.is_read = True
        self.refresh_email_list()
        self._render_message(msg)

    def _clear_reader(self) -> None:
        self.txt_reader.config(state=tk.NORMAL)
        self.txt_reader.delete("1.0", tk.END)
        self.txt_reader.config(state=tk.DISABLED)

    def _render_message(self, msg: EmailMessage) -> None:
        self.lbl_code.config(text=f"Kod: {msg.code}")
        self.txt_reader.config(state=tk.NORMAL)
        self.txt_reader.delete("1.0", tk.END)

        header = (
            f"Kimdən: {msg.sender}\n"
            f"Mövzu : {msg.subject or '(Mövzusuz)'}\n"
            f"Tarix : {msg.received_at}\n"
            f"Kod   : {msg.code}\n"
            + ("-" * 48)
            + "\n\n"
        )
        self.txt_reader.insert(tk.END, header)
        self._insert_clickable_links(msg.text)
        self.txt_reader.config(state=tk.DISABLED)

    def _insert_clickable_links(self, text: str) -> None:
        start_pos = self.txt_reader.index(tk.END)
        self.txt_reader.insert(tk.END, text)
        url_pattern = re.compile(r"https?://[^\s\"'>]+")
        for match in url_pattern.finditer(text):
            rel_start = f"{start_pos} + {match.start()} chars"
            rel_end = f"{start_pos} + {match.end()} chars"
            idx_start = self.txt_reader.index(rel_start)
            idx_end = self.txt_reader.index(rel_end)
            url = match.group(0)
            tag = f"url_{match.start()}"
            self.txt_reader.tag_add(tag, idx_start, idx_end)
            self.txt_reader.tag_config(tag, foreground="#a78bfa", underline=True)
            self.txt_reader.tag_bind(tag, "<Button-1>", lambda _e, target=url: webbrowser.open(target))

    def copy_email(self) -> None:
        if self.current_account:
            self.root.clipboard_clear()
            self.root.clipboard_append(self.current_account.email)
            self.root.update()
            self._log("[*] Ünvan buferə kopyalandı.")

    def copy_code(self) -> None:
        txt = self.lbl_code.cget("text")
        if ":" in txt:
            code = txt.split(":", 1)[1].strip()
            if code and code != "-":
                self.root.clipboard_clear()
                self.root.clipboard_append(code)
                self.root.update()
                self._log(f"[*] Kod kopyalandı: {code}")


def run_app() -> None:
    root = tk.Tk()
    TempMailApp(root)
    root.mainloop()


if __name__ == "__main__":
    run_app()
