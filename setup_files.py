import json
import os
from typing import Dict, List


FILES: Dict[str, str] = {
    "version.txt": "3.2.0\n",
    "requirements.txt": "requests\ncertifi\n",
    ".gitignore": (
        ".env\n"
        "sync_config.json\n"
        "__pycache__/\n"
        "*.py[cod]\n"
        "*$py.class\n"
        "*.egg-info/\n"
        "dist/\n"
        "build/\n"
        "*.spec\n"
        "mails.json\n"
        "mails.json.tmp\n"
        "daemon_log.txt\n"
        "silent_log.txt\n"
        "*.log\n"
        "*.old\n"
        "*.new\n"
        ".update_tmp/\n"
        ".update_backup/\n"
        "app_code/\n"
        "app_code.new/\n"
        "app_code.bak/\n"
        "launcher_log.txt\n"
        "bad_update.json\n"
    ),
    "core/__init__.py": "# core package\n",
    "core/models.py": r'''from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class TempAccount:
    email: str
    password: str
    token: Optional[str] = None
    provider: str = "mail_tm"
    label: str = ""
    favorite: bool = False


@dataclass
class EmailMessage:
    msg_id: str
    sender: str
    subject: str
    text: str
    html: str = ""
    code: str = "Kod tapılmadı"
    links: List[str] = field(default_factory=list)
    received_at: str = ""
    is_read: bool = False
''',
    "core/otp_extractor.py": r'''import re
from typing import List, Optional
from urllib.parse import urlparse
import requests


class OtpExtractor:
    URL_PATTERN = re.compile(r"https?://[^\s\"'>]+")
    HREF_PATTERN = re.compile(r'href=["\'](https?://[^\s"\'>]+)["\']', re.IGNORECASE)
    STYLE_PATTERN = re.compile(r"<style[^\n]*?>.*?</style>", re.DOTALL | re.IGNORECASE)
    SCRIPT_PATTERN = re.compile(r"<script[^\n]*?>.*?</script>", re.DOTALL | re.IGNORECASE)
    TAG_PATTERN = re.compile(r"<[^>]+>")
    DIGIT_CODE_PATTERN = re.compile(r"\b\d{4,8}\b")
    ALNUM_CODE_PATTERN = re.compile(r"\b[A-Za-z0-9]{4,8}\b")
    SKIP_URL_KEYWORDS = ("unsubscribe", "cancel", "privacy", "terms", "optout")

    def clean_html(self, raw_html: str) -> str:
        if not raw_html:
            return ""
        clean = self.STYLE_PATTERN.sub("", raw_html)
        clean = self.SCRIPT_PATTERN.sub("", clean)
        clean = self.TAG_PATTERN.sub(" ", clean)
        return " ".join(clean.split())

    def extract_links(self, text_content: str, html_content: str) -> List[str]:
        href_links = self.HREF_PATTERN.findall(html_content or "")
        plain_links = self.URL_PATTERN.findall(text_content or "")
        return list(dict.fromkeys(href_links + plain_links))

    def extract_code_from_text(self, text: str) -> Optional[str]:
        if not text:
            return None
        without_urls = self.URL_PATTERN.sub("", text)
        digits = self.DIGIT_CODE_PATTERN.findall(without_urls)
        if digits:
            return digits[0]

        alphanumeric = self.ALNUM_CODE_PATTERN.findall(without_urls)
        for match in alphanumeric:
            if any(ch.isdigit() for ch in match) and any(ch.isalpha() for ch in match):
                return match
        return None

    def _is_safe_fetch_url(self, url: str) -> bool:
        try:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                return False
            host = parsed.hostname or ""
            if host in ("localhost", "127.0.0.1", "::1"):
                return False
            lowered = url.lower()
            return not any(word in lowered for word in self.SKIP_URL_KEYWORDS)
        except Exception:
            return False

    def fetch_webpage_text(self, url: str) -> str:
        if not self._is_safe_fetch_url(url):
            return ""
        try:
            target = url
            if "pastebin.com/" in target and "/raw/" not in target:
                paste_id = target.rstrip("/").split("/")[-1]
                if paste_id:
                    target = f"https://pastebin.com/raw/{paste_id}"
            headers = {"User-Agent": "Mozilla/5.0"}
            res = requests.get(target, headers=headers, timeout=8, allow_redirects=True)
            if res.status_code == 200:
                return self.clean_html(res.text)
        except Exception:
            return ""
        return ""

    def analyze_message(self, subject: str, text_content: str, html_content: str) -> str:
        cleaned_html = self.clean_html(html_content)
        combined = f"{subject} {text_content} {cleaned_html}"
        code = self.extract_code_from_text(combined)
        if code:
            return code

        for link in self.extract_links(text_content, html_content):
            page_text = self.fetch_webpage_text(link)
            if page_text:
                page_code = self.extract_code_from_text(page_text)
                if page_code:
                    return page_code
        return "Kod tapılmadı"
''',
    "core/storage.py": r'''import json
import os
from typing import List, Optional
from core.models import TempAccount


class AccountStorage:
    def __init__(self, file_path: str = "mails.json"):
        self.file_path = file_path
        self.last_active_email: Optional[str] = None

    def load_accounts(self) -> List[TempAccount]:
        if not os.path.exists(self.file_path):
            self.last_active_email = None
            return []
        try:
            with open(self.file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.last_active_email = data.get("last_active")
            accounts: List[TempAccount] = []
            for item in data.get("accounts", []):
                if isinstance(item, dict) and item.get("email") and item.get("password"):
                    accounts.append(
                        TempAccount(
                            email=item["email"],
                            password=item["password"],
                            token=item.get("token"),
                            provider=item.get("provider", "mail_tm"),
                            label=item.get("label", ""),
                            favorite=bool(item.get("favorite", False)),
                        )
                    )
            return accounts
        except Exception:
            self.last_active_email = None
            return []

    def save_accounts(self, accounts: List[TempAccount], last_active_email: Optional[str]) -> None:
        self.last_active_email = last_active_email
        payload = {
            "last_active": last_active_email,
            "accounts": [
                {
                    "email": acc.email,
                    "password": acc.password,
                    "token": acc.token,
                    "provider": acc.provider,
                    "label": acc.label,
                    "favorite": acc.favorite,
                }
                for acc in accounts
            ],
        }
        tmp_path = f"{self.file_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4, ensure_ascii=False)
        os.replace(tmp_path, self.file_path)
''',
    "core/hardware_id.py": r'''import hashlib
import os
import platform
import subprocess
from typing import Dict, Optional


def _norm(val: Optional[str]) -> str:
    if not val:
        return ""
    cleaned = " ".join(str(val).strip().upper().split())
    if cleaned in ("", "NONE", "NULL", "UNKNOWN", "TO BE FILLED BY O.E.M.", "DEFAULT STRING", "NOT SPECIFIED"):
        return ""
    return cleaned


def _run_ps(command: str, timeout: int = 4) -> str:
    if os.name != "nt":
        return ""
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0:
            return proc.stdout.strip()
    except Exception:
        return ""
    return ""


def _read_machine_guid() -> str:
    if os.name != "nt":
        return ""
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
            val, _ = winreg.QueryValueEx(key, "MachineGuid")
            return _norm(val)
    except Exception:
        return ""


def collect_hardware_signals() -> Dict[str, str]:
    signals: Dict[str, str] = {
        "machine_guid": _read_machine_guid(),
        "system_uuid": "",
        "board_serial": "",
        "bios_serial": "",
        "disk_serial": "",
    }
    if os.name != "nt":
        return signals

    signals["system_uuid"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_ComputerSystemProduct -ErrorAction SilentlyContinue).UUID")
    )
    signals["board_serial"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_BaseBoard -ErrorAction SilentlyContinue).SerialNumber")
    )
    signals["bios_serial"] = _norm(
        _run_ps("(Get-CimInstance -ClassName Win32_BIOS -ErrorAction SilentlyContinue).SerialNumber")
    )
    disk_raw = _run_ps(
        "(Get-CimInstance -ClassName Win32_DiskDrive -ErrorAction SilentlyContinue | Select-Object -First 1).SerialNumber"
    )
    signals["disk_serial"] = _norm(disk_raw)
    return signals


def generate_hardware_fingerprint() -> str:
    signals = collect_hardware_signals()
    present = [f"{k}={v}" for k, v in sorted(signals.items()) if v]
    if not present:
        fallback = f"FALLBACK|{platform.node()}|{platform.machine()}|{platform.version()}"
        return hashlib.sha256(fallback.encode("utf-8")).hexdigest()
    payload = "|".join(present)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
''',
    "providers/__init__.py": "# providers package\n",
    "providers/base_provider.py": r'''from abc import ABC, abstractmethod
from typing import List, Optional, Tuple
from core.models import EmailMessage, TempAccount


class MailProvider(ABC):
    name: str = "base"

    @abstractmethod
    def create_account(self) -> Optional[TempAccount]:
        raise NotImplementedError

    @abstractmethod
    def authenticate(self, email: str, password: str) -> Optional[str]:
        raise NotImplementedError

    @abstractmethod
    def list_messages(self, token: str) -> Tuple[int, List[dict]]:
        raise NotImplementedError

    @abstractmethod
    def get_message(self, token: str, msg_id: str) -> Optional[EmailMessage]:
        raise NotImplementedError
''',
    "providers/mail_tm/__init__.py": r'''from providers.mail_tm.api import MailTmProvider

__all__ = ["MailTmProvider"]
''',
    "providers/mail_tm/api.py": r'''import random
import string
from typing import List, Optional, Tuple
import requests
from core.models import EmailMessage, TempAccount
from core.otp_extractor import OtpExtractor
from providers.base_provider import MailProvider


class MailTmProvider(MailProvider):
    name = "mail_tm"

    def __init__(self, base_url: str = "https://api.mail.tm", timeout: int = 8):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.extractor = OtpExtractor()

    def _generate_credentials(self, domain: str) -> Tuple[str, str]:
        rand_user = "".join(random.choices(string.ascii_lowercase + string.digits, k=8))
        rand_pass = "".join(random.choices(string.ascii_letters + string.digits, k=10))
        return f"user_{rand_user}@{domain}", f"Pass_{rand_pass}"

    def create_account(self) -> Optional[TempAccount]:
        try:
            domains_res = requests.get(f"{self.base_url}/domains", timeout=self.timeout)
            if domains_res.status_code != 200:
                return None

            members = domains_res.json().get("hydra:member", [])
            if not members:
                return None

            domain = members[0].get("domain")
            if not domain:
                return None

            email, password = self._generate_credentials(domain)
            acc_res = requests.post(
                f"{self.base_url}/accounts",
                json={"address": email, "password": password},
                timeout=self.timeout,
            )
            if acc_res.status_code != 201:
                return None

            token = self.authenticate(email, password)
            if not token:
                return None

            return TempAccount(email=email, password=password, token=token, provider=self.name)
        except Exception:
            return None

    def authenticate(self, email: str, password: str) -> Optional[str]:
        try:
            res = requests.post(
                f"{self.base_url}/token",
                json={"address": email, "password": password},
                timeout=self.timeout,
            )
            if res.status_code == 200:
                return res.json().get("token")
        except Exception:
            return None
        return None

    def list_messages(self, token: str) -> Tuple[int, List[dict]]:
        try:
            headers = {"Authorization": f"Bearer {token}"}
            res = requests.get(f"{self.base_url}/messages", headers=headers, timeout=self.timeout)
            if res.status_code == 200:
                return 200, res.json().get("hydra:member", [])
            return res.status_code, []
        except Exception:
            return 0, []

    def get_message(self, token: str, msg_id: str) -> Optional[EmailMessage]:
        try:
            headers = {"Authorization": f"Bearer {token}"}
            res = requests.get(f"{self.base_url}/messages/{msg_id}", headers=headers, timeout=self.timeout)
            if res.status_code != 200:
                return None

            data = res.json()
            sender = data.get("from", {}).get("address", "Məchul")
            subject = data.get("subject", "")
            raw_text = data.get("text") or ""
            html_list = data.get("html") or []
            html_content = "".join(html_list) if isinstance(html_list, list) else str(html_list)

            if not raw_text.strip() and html_content:
                raw_text = self.extractor.clean_html(html_content)

            code = self.extractor.analyze_message(subject, raw_text, html_content)
            links = self.extractor.extract_links(raw_text, html_content)

            return EmailMessage(
                msg_id=str(data.get("id", msg_id)),
                sender=sender,
                subject=subject,
                text=raw_text,
                html=html_content,
                code=code,
                links=links,
                received_at=str(data.get("createdAt", "")),
            )
        except Exception:
            return None
''',
    "build_manifest.py": r'''"""
version.json (manifest) yaradır: hər idarə olunan faylın sha256 hash-ı.
EXE bu faylı oxuyub hansı faylların dəyişdiyini bilir.

İstifadə:  python build_manifest.py
(sync_github.py / push_dev.bat bunu avtomatik çağırır.)
"""
import hashlib
import json
import os
import sys
from typing import Dict

# launcher.py ilə EYNİ olmalıdır.
TEXT_EXTS = {".py", ".txt", ".json", ".md", ".cfg", ".ini", ".toml", ".yml", ".yaml", ".csv", ".html", ".css", ".js"}

EXCLUDE_DIRS = {
    ".git", ".github", "__pycache__", "dist", "build", ".venv", "venv", "env",
    "release", "app_code", "app_code.new", "app_code.bak", ".update_tmp", ".update_backup",
}
EXCLUDE_FILES = {
    # launcher EXE-nin içindədir, endirilmir
    "launcher.py",
    # yalnız inkişaf alətləri
    "setup_files.py", "sync_github.py", "build_manifest.py",
    "push_dev.bat", "watch_dev.bat", "build_exe.bat",
    ".gitignore", ".env", "requirements.txt", "version.json",
    # istifadəçi datası və loglar
    "mails.json", "mails.json.tmp", "sync_config.json",
    "launcher_log.txt", "daemon_log.txt", "silent_log.txt", "bad_update.json",
}
EXCLUDE_EXTS = {".pyc", ".pyo", ".pyd", ".log", ".tmp", ".swp", ".spec", ".key", ".pem", ".old", ".new", ".bak", ".exe"}


def _hash_file(rel: str, path: str) -> str:
    with open(path, "rb") as f:
        data = f.read()
    if os.path.splitext(rel)[1].lower() in TEXT_EXTS:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def collect_files(base_dir: str) -> Dict[str, str]:
    result: Dict[str, str] = {}
    for root, dirs, files in os.walk(base_dir):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
        for name in sorted(files):
            if name in EXCLUDE_FILES or os.path.splitext(name)[1].lower() in EXCLUDE_EXTS:
                continue
            full = os.path.join(root, name)
            rel = os.path.relpath(full, base_dir).replace("\\", "/")
            result[rel] = _hash_file(rel, full)
    return result


def read_version(base_dir: str) -> str:
    path = os.path.join(base_dir, "version.txt")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip() or "0.0.0"
    except Exception:
        return "0.0.0"


def write_manifest(base_dir: str) -> bool:
    """version.json-u yazır. Məzmun dəyişibsə True qaytarır."""
    files = collect_files(base_dir)
    if "app.py" not in files:
        raise RuntimeError("app.py tapılmadı, manifest yaradılmadı.")
    payload = {"version": read_version(base_dir), "files": files}
    text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    out_path = os.path.join(base_dir, "version.json")
    try:
        with open(out_path, "r", encoding="utf-8") as f:
            if f.read() == text:
                return False
    except Exception:
        pass
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return True


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    changed = write_manifest(base_dir)
    print("[OK] version.json yeniləndi." if changed else "[i] version.json dəyişməyib.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
''',
    "launcher.py": r'''"""
TempMail Launcher
=================
Bu fayl EXE-nin içinə düşür və demək olar ki, HEÇ VAXT dəyişmir.

Hər açılışda:
  1. GitHub-dan `version.json` manifestini oxuyur (fayl -> sha256 siyahısı).
  2. Dəyişən / yeni fayllar varsa, yalnız onları endirir, hash-ı yoxlayır,
     sintaksisini yoxlayır və `app_code/` qovluğuna ATOMİK şəkildə qoyur.
  3. Proqramı (app.py) EXE-nin içindən yox, `app_code/` qovluğundan işə salır.
  4. Yeni kod işə düşmürsə, avtomatik köhnə işlək versiyaya qayıdır.

Beləliklə GitHub-a hər push (yalnız versiya yox, bütün kod) növbəti açılışda
istifadəçiyə çatır. EXE-ni yenidən qurmaq yalnız bu fayl dəyişəndə və ya yeni
üçüncü tərəf kitabxana (pip paketi) əlavə olunanda lazımdır.
"""
import hashlib
import importlib
import json
import os
import re
import shutil
import sys
import time
import traceback
from typing import Dict, List, Optional
from urllib.parse import quote

import certifi
import requests

DEFAULT_REPO = "huseynpc/tempmail"
DEFAULT_BRANCH = "development"
RAW_BASE = "https://raw.githubusercontent.com"
API_BASE = "https://api.github.com"
USER_AGENT = "TempMailLauncher/4.0"

REMOTE_MANIFEST = "version.json"
LOCAL_MANIFEST = ".installed_manifest.json"
BAD_UPDATE_FILE = "bad_update.json"

# build_manifest.py ilə EYNİ olmalıdır (hash-lar uyğun gəlsin deyə).
TEXT_EXTS = {".py", ".txt", ".json", ".md", ".cfg", ".ini", ".toml", ".yml", ".yaml", ".csv", ".html", ".css", ".js"}

MAX_FILES = 400
MAX_FILE_BYTES = 8 * 1024 * 1024
STARTUP_GUARD_SECONDS = 15

HEX64 = re.compile(r"^[0-9a-f]{64}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")


def _pin_imports() -> None:
    """
    PyInstaller yalnız STATİK import-ları görür. app_code/ içindəki kod EXE
    qurularkən mövcud olmadığı üçün onun istifadə edəcəyi standart kitabxanaları
    burada əvvəlcədən EXE-yə "bağlayırıq". Yeni stdlib modulu lazım olsa, bura əlavə et.
    """
    try:
        import abc, argparse, base64, collections, concurrent.futures, contextlib, copy  # noqa
        import csv, ctypes, dataclasses, datetime, enum, functools, glob, hashlib, hmac  # noqa
        import html, http.client, io, itertools, json, locale, logging, math, os  # noqa
        import pathlib, platform, queue, random, re, secrets, shutil, socket, ssl  # noqa
        import string, struct, subprocess, tempfile, textwrap, threading, time  # noqa
        import traceback, typing, urllib.parse, urllib.request, uuid, webbrowser  # noqa
        import zipfile, zlib, email.utils  # noqa
    except Exception:
        pass
    try:
        import tkinter, tkinter.colorchooser, tkinter.filedialog, tkinter.font  # noqa
        import tkinter.messagebox, tkinter.scrolledtext, tkinter.simpledialog, tkinter.ttk  # noqa
    except Exception:
        pass
    try:
        import winreg  # noqa
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Köməkçilər
# --------------------------------------------------------------------------- #
class Log:
    def __init__(self, path: str):
        self.path = path
        self.lines: List[str] = []

    def add(self, msg: str) -> None:
        self.lines.append(msg)
        try:
            if os.path.exists(self.path) and os.path.getsize(self.path) > 200_000:
                os.remove(self.path)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")
        except Exception:
            pass


def _base_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _is_writable(path: str) -> bool:
    try:
        os.makedirs(path, exist_ok=True)
        probe = os.path.join(path, f".w_{os.getpid()}")
        with open(probe, "w") as f:
            f.write("1")
        os.remove(probe)
        return True
    except Exception:
        return False


def _data_dir(base: str) -> str:
    if _is_writable(base):
        return base
    fallback = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "TempMail")
    os.makedirs(fallback, exist_ok=True)
    return fallback


def _load_env_file(path: str) -> None:
    if not os.path.isfile(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))
    except Exception:
        pass


def _norm_bytes(rel: str, data: bytes) -> bytes:
    if os.path.splitext(rel)[1].lower() in TEXT_EXTS:
        return data.replace(b"\r\n", b"\n")
    return data


def _sha256(rel: str, data: bytes) -> str:
    return hashlib.sha256(_norm_bytes(rel, data)).hexdigest()


def _files_id(files: Dict[str, str]) -> str:
    return hashlib.sha256(json.dumps(files, sort_keys=True).encode("utf-8")).hexdigest()


def _safe_rel(rel: str) -> bool:
    if not rel or rel.startswith("/") or "\\" in rel or ":" in rel:
        return False
    if rel == LOCAL_MANIFEST:
        return False
    return all(p not in ("", ".", "..") for p in rel.split("/"))


def _http_get(url: str, log: Log, timeout: int = 12, extra: Optional[dict] = None) -> Optional[requests.Response]:
    try:
        verify = certifi.where()
        if not verify or not os.path.exists(verify):
            verify = True
        headers = {"User-Agent": USER_AGENT, "Cache-Control": "no-cache"}
        headers.update(extra or {})
        return requests.get(
            url,
            headers=headers,
            timeout=timeout,
            verify=verify,
        )
    except Exception as exc:
        log.add(f"[!] Bağlantı xətası: {exc.__class__.__name__}")
        return None


def _validate_manifest(data) -> Optional[dict]:
    if not isinstance(data, dict):
        return None
    files = data.get("files")
    if not isinstance(files, dict) or not files or len(files) > MAX_FILES:
        return None
    clean: Dict[str, str] = {}
    for rel, digest in files.items():
        if not (isinstance(rel, str) and isinstance(digest, str) and HEX64.match(digest) and _safe_rel(rel)):
            return None
        clean[rel] = digest
    if "app.py" not in clean:
        return None
    return {"version": str(data.get("version", "")).strip()[:32], "files": clean}


def _sources(repo: str, branch: str, rel: str, api_first: bool):
    """(ad, url, header) siyahısı. raw.githubusercontent CDN-i 5 dəq keşləyir və query-string-i
    nəzərə almır, ona görə təzə məlumat üçün GitHub API-ni (keşsiz) də istifadə edirik."""
    b = quote(branch, safe="/")
    raw = ("raw", f"{RAW_BASE}/{repo}/{b}/{quote(rel)}", {})
    api = ("api", f"{API_BASE}/repos/{repo}/contents/{quote(rel)}?ref={b}",
           {"Accept": "application/vnd.github.raw+json"})
    return [api, raw] if api_first else [raw, api]


def _why_invalid(data) -> str:
    if not isinstance(data, dict):
        return "JSON obyekt deyil"
    files = data.get("files")
    if not isinstance(files, dict) or not files:
        return "'files' bölməsi yoxdur"
    if any(isinstance(v, dict) for v in files.values()):
        return "KÖHNƏ formatdadır (hash əvəzinə size var) - GitHub keşi və ya köhnə push"
    if len(files) > MAX_FILES:
        return f"çox fayl var ({len(files)} > {MAX_FILES}) - layihədə artıq qovluq (venv?) ola bilər"
    for rel, digest in files.items():
        if not (isinstance(digest, str) and HEX64.match(digest)):
            return f"'{rel}' üçün hash düzgün deyil"
        if not _safe_rel(rel):
            return f"təhlükəli/yanlış fayl yolu: {rel!r}"
    if "app.py" not in files:
        return "app.py siyahıda yoxdur"
    return "naməlum səbəb"


def fetch_manifest(repo: str, branch: str, log: Log) -> Optional[dict]:
    for name, url, extra in _sources(repo, branch, REMOTE_MANIFEST, api_first=True):
        res = _http_get(url, log, extra=extra)
        if res is None:
            continue
        if res.status_code != 200:
            hint = ""
            if res.status_code == 403:
                hint = " (GitHub API limiti)"
            elif res.status_code == 404:
                hint = " (repo/branch tapılmadı, private ola bilər və ya version.json push edilməyib)"
            log.add(f"[!] version.json oxunmadı [{name}]: HTTP {res.status_code}{hint}")
            continue
        try:
            data = json.loads(res.content.decode("utf-8-sig"))
        except Exception:
            preview = res.content[:60].decode("utf-8", "replace").replace("\n", " ")
            log.add(f"[!] version.json [{name}] JSON deyil. Gələn cavab: {preview!r}")
            continue
        manifest = _validate_manifest(data)
        if manifest is not None:
            return manifest
        log.add(f"[!] version.json [{name}] yanlışdır: {_why_invalid(data)}")
    return None


def _read_installed(code_dir: str) -> dict:
    try:
        with open(os.path.join(code_dir, LOCAL_MANIFEST), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("files"), dict):
            return data
    except Exception:
        pass
    return {}


def _read_bad(data_dir: str) -> str:
    try:
        with open(os.path.join(data_dir, BAD_UPDATE_FILE), "r", encoding="utf-8") as f:
            return str(json.load(f).get("id", ""))
    except Exception:
        return ""


def _write_bad(data_dir: str, files_id: str) -> None:
    try:
        with open(os.path.join(data_dir, BAD_UPDATE_FILE), "w", encoding="utf-8") as f:
            json.dump({"id": files_id}, f)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# Yeniləmə
# --------------------------------------------------------------------------- #
def _stage_update(code_dir: str, manifest: dict, installed: dict, repo: str, branch: str, log: Log) -> Optional[str]:
    staging = code_dir + ".new"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        if os.path.isdir(code_dir):
            shutil.copytree(code_dir, staging, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            os.makedirs(staging)

        files: Dict[str, str] = manifest["files"]
        downloaded = 0
        for rel in sorted(files):
            want = files[rel]
            dest = os.path.join(staging, *rel.split("/"))
            if os.path.isfile(dest):
                with open(dest, "rb") as f:
                    if _sha256(rel, f.read()) == want:
                        continue
            data = None
            for name, url, extra in _sources(repo, branch, rel, api_first=False):
                res = _http_get(url, log, timeout=20, extra=extra)
                if res is None or res.status_code != 200:
                    log.add(f"[!] {rel} [{name}]: HTTP {res.status_code if res is not None else '-'}")
                    continue
                if len(res.content) > MAX_FILE_BYTES:
                    log.add(f"[!] Fayl çox böyükdür: {rel}")
                    continue
                if _sha256(rel, res.content) != want:
                    log.add(f"[!] {rel} [{name}]: hash uyğun gəlmir (köhnə keş ola bilər).")
                    continue
                data = res.content
                break
            if data is None:
                log.add(f"[!] Fayl düzgün endirilə bilmədi: {rel}. Yeniləmə ləğv edildi, növbəti açılışda təkrar yoxlanılacaq.")
                shutil.rmtree(staging, ignore_errors=True)
                return None
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
            downloaded += 1

        for rel in set(installed.get("files", {})) - set(files):
            if _safe_rel(rel):
                stale = os.path.join(staging, *rel.split("/"))
                if os.path.isfile(stale):
                    os.remove(stale)

        for rel in files:
            if rel.endswith(".py"):
                path = os.path.join(staging, *rel.split("/"))
                with open(path, "rb") as f:
                    compile(f.read(), rel, "exec")

        with open(os.path.join(staging, LOCAL_MANIFEST), "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)
        log.add(f"[*] {downloaded} fayl endirildi.")
        return staging
    except Exception as exc:
        log.add(f"[!] Yeniləmə hazırlanarkən xəta: {exc.__class__.__name__}: {exc}")
        shutil.rmtree(staging, ignore_errors=True)
        return None


def _swap_in(code_dir: str, staging: str, log: Log) -> bool:
    bak = code_dir + ".bak"
    shutil.rmtree(bak, ignore_errors=True)
    moved = False
    last: Optional[Exception] = None
    for _ in range(5):
        try:
            if not moved and os.path.isdir(code_dir):
                os.replace(code_dir, bak)
                moved = True
            os.replace(staging, code_dir)
            return True
        except OSError as exc:
            last = exc
            time.sleep(0.4)
    log.add(f"[!] Yeni kod yerinə qoyula bilmədi: {last}")
    if moved and not os.path.isdir(code_dir) and os.path.isdir(bak):
        try:
            os.replace(bak, code_dir)
        except OSError:
            pass
    shutil.rmtree(staging, ignore_errors=True)
    return False


def _rollback(code_dir: str, log: Log) -> bool:
    bak = code_dir + ".bak"
    if not os.path.isdir(bak):
        return False
    try:
        shutil.rmtree(code_dir, ignore_errors=True)
        os.replace(bak, code_dir)
        log.add("[!] Yeni kod işləmədi, əvvəlki işlək versiyaya qayıdıldı.")
        return True
    except OSError as exc:
        log.add(f"[!] Geri qayıtma alınmadı: {exc}")
        return False


class _Splash:
    def __init__(self, text: str):
        self.root = None
        try:
            import tkinter as tk

            root = tk.Tk()
            root.overrideredirect(True)
            root.configure(bg="#0d0b14")
            w, h = 340, 70
            x = (root.winfo_screenwidth() - w) // 2
            y = (root.winfo_screenheight() - h) // 2
            root.geometry(f"{w}x{h}+{x}+{y}")
            tk.Label(root, text=text, bg="#0d0b14", fg="#f3f0ff", font=("Segoe UI", 10, "bold")).pack(expand=True, fill="both")
            root.update()
            self.root = root
        except Exception:
            self.root = None

    def close(self) -> None:
        try:
            if self.root is not None:
                self.root.destroy()
        except Exception:
            pass
        self.root = None


def update_code(code_dir: str, data_dir: str, repo: str, branch: str, log: Log) -> str:
    """Qaytarır: 'updated' | 'current' | 'failed'."""
    log.add("[*] Yeniləmə yoxlanılır...")
    manifest = fetch_manifest(repo, branch, log)
    if manifest is None:
        log.add("[!] Yeniləmə yoxlanıla bilmədi, mövcud kod istifadə olunur.")
        return "failed"

    installed = _read_installed(code_dir)
    have_code = os.path.isfile(os.path.join(code_dir, "app.py"))
    if have_code and installed.get("files") == manifest["files"]:
        log.add(f"[+] Proqram ən son versiyadadır (v{manifest['version'] or '?'}).")
        return "current"

    if _read_bad(data_dir) == _files_id(manifest["files"]):
        log.add("[!] Bu yeniləmə əvvəl işləməyib, atlanır (GitHub-da yeni push gözlənilir).")
        return "failed"

    splash = _Splash("Yeniləmə endirilir...")
    try:
        staging = _stage_update(code_dir, manifest, installed, repo, branch, log)
        if staging is None or not _swap_in(code_dir, staging, log):
            return "failed"
    finally:
        splash.close()

    old_v = installed.get("version") or "-"
    log.add(f"[+] Kod yeniləndi: v{old_v} -> v{manifest['version'] or '?'}")
    return "updated"


# --------------------------------------------------------------------------- #
# Başlatma
# --------------------------------------------------------------------------- #
def _purge_modules(code_dir: str) -> None:
    root = os.path.abspath(code_dir)
    for name, mod in list(sys.modules.items()):
        path = getattr(mod, "__file__", None)
        if path and os.path.abspath(path).startswith(root):
            sys.modules.pop(name, None)


def _import_app(code_dir: str):
    code_abs = os.path.abspath(code_dir)
    sys.path[:] = [p for p in sys.path if os.path.abspath(p) != code_abs]
    sys.path.insert(0, code_abs)
    importlib.invalidate_caches()
    module = importlib.import_module("app")
    if not hasattr(module, "run_app"):
        raise ImportError("app.py daxilində run_app() tapılmadı")
    return module


def _fatal(log: Log, text: str) -> None:
    log.add(text)
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Temp Mail Pro", f"{text}\n\nƏtraflı log: {log.path}")
        root.destroy()
    except Exception:
        print(text, file=sys.stderr)


def main() -> None:
    try:
        _pin_imports()
    except Exception:
        pass

    base = _base_dir()
    data_dir = _data_dir(base)
    os.chdir(data_dir)
    log = Log(os.path.join(data_dir, "launcher_log.txt"))
    _load_env_file(os.path.join(base, ".env"))
    _load_env_file(os.path.join(data_dir, ".env"))

    repo = os.environ.get("GITHUB_REPO", "").strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", "").strip() or DEFAULT_BRANCH
    if not REPO_RE.match(repo) or not BRANCH_RE.match(branch):
        repo, branch = DEFAULT_REPO, DEFAULT_BRANCH

    code_dir = os.path.join(data_dir, "app_code")
    no_update = os.environ.get("TEMPMAIL_NO_UPDATE") == "1"
    if no_update and not getattr(sys, "frozen", False) and os.path.isfile(os.path.join(base, "app.py")):
        code_dir = base  # inkişaf rejimi: birbaşa layihə qovluğundan işlət

    status = "current"
    if not no_update:
        try:
            status = update_code(code_dir, data_dir, repo, branch, log)
        except Exception as exc:
            log.add(f"[!] Yeniləmə gözlənilməz xəta verdi: {exc.__class__.__name__}: {exc}")
            status = "failed"

    if not os.path.isfile(os.path.join(code_dir, "app.py")):
        _fatal(log, "Proqram faylları tapılmadı. İlk açılış üçün internet bağlantısı lazımdır, yoxlayıb yenidən aç.")
        sys.exit(1)

    updated = status == "updated"
    version = _read_installed(code_dir).get("version") or "?"
    started = time.time()
    try:
        module = _import_app(code_dir)
        module.run_app(active_version=version, startup_logs=list(log.lines))
        return
    except SystemExit:
        raise
    except Exception:
        log.add("[XƏTA] Proqram başlayarkən xəta:\n" + traceback.format_exc())
        failed_fast = (time.time() - started) < STARTUP_GUARD_SECONDS

    if updated and failed_fast:
        new_manifest = _read_installed(code_dir)
        _purge_modules(code_dir)
        if _rollback(code_dir, log):
            _write_bad(data_dir, _files_id(new_manifest.get("files", {})))
            _purge_modules(code_dir)
            try:
                module = _import_app(code_dir)
                module.run_app(
                    active_version=_read_installed(code_dir).get("version") or "?",
                    startup_logs=list(log.lines),
                )
                return
            except SystemExit:
                raise
            except Exception:
                log.add("[XƏTA] Köhnə versiya da başlamadı:\n" + traceback.format_exc())
    _fatal(log, "Proqram başlaya bilmədi.")
    sys.exit(1)


if __name__ == "__main__":
    main()
''',
    "app.py": r'''import datetime
import re
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import List, Optional
import webbrowser

from core.models import EmailMessage, TempAccount
from core.storage import AccountStorage
from providers.mail_tm import MailTmProvider


BUNDLED_VERSION = "3.2.0"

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
    def __init__(self, root: tk.Tk, active_version: str = BUNDLED_VERSION, startup_logs: Optional[List[str]] = None):
        self.root = root
        self.active_version = active_version
        self.startup_logs = startup_logs or []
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

    def _build_ui(self) -> None:
        top_bar = tk.Frame(self.root, bg=PALETTE["bg_panel"], height=44)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)

        now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        tk.Label(
            top_bar,
            text=f"TEMP MAIL PRO  |  v{self.active_version}  |  {now}",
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
            height=6,
            bg=PALETTE["bg_dark"],
            fg=PALETTE["text_muted"],
            font=("Consolas", 8),
            wrap=tk.WORD,
            bd=0,
            state=tk.DISABLED,
        )
        self.txt_log.pack(fill=tk.X, padx=6, pady=6)
        for line in self.startup_logs:
            self._log(line)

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


def run_app(active_version: str = BUNDLED_VERSION, startup_logs: Optional[List[str]] = None) -> None:
    root = tk.Tk()
    TempMailApp(root, active_version=active_version, startup_logs=startup_logs)
    root.mainloop()


if __name__ == "__main__":
    run_app()
''',
    "main.py": r'''import app


def main() -> None:
    app.run_app()


if __name__ == "__main__":
    main()
''',
    "sync_github.py": r'''import json
import os
import subprocess
import sys
import time
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote


CONFIG_FILE = "sync_config.json"
IGNORED_DIRS = {".git", "__pycache__", "dist", "build", ".venv", "venv", "env", ".update_tmp", ".update_backup", "app_code", "app_code.new", "app_code.bak"}
IGNORED_FILES = {".env", "mails.json", "mails.json.tmp", "sync_config.json", "version.json", "launcher_log.txt", "bad_update.json"}
IGNORED_EXTS = {".pyc", ".pyo", ".pyd", ".log", ".tmp", ".swp", ".spec", ".key", ".pem", ".old", ".new"}


def run_git(args: List[str], cwd: str) -> Tuple[int, str, str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def load_sync_config(base_dir: str) -> dict:
    cfg_path = os.path.join(base_dir, CONFIG_FILE)
    default_cfg = {
        "repo_url": "https://github.com/huseynpc/tempmail.git",
        "branch": "development",
        "commit_prefix": "sync",
        "debounce_seconds": 3,
        "poll_interval_seconds": 2,
        "max_retries": 3,
        "forbidden_files": [".env", "mails.json", "sync_config.json"],
    }
    if not os.path.exists(cfg_path):
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(default_cfg, f, indent=4, ensure_ascii=False)
        return default_cfg
    with open(cfg_path, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    default_cfg.update(loaded)
    return default_cfg


def get_auth_push_url(repo_url: str, token: Optional[str]) -> str:
    if not token:
        return repo_url
    clean_url = repo_url.strip()
    if clean_url.startswith("https://"):
        without_scheme = clean_url[len("https://") :]
        safe_token = quote(token.strip(), safe="")
        return f"https://x-access-token:{safe_token}@{without_scheme}"
    return clean_url


def has_forbidden_staged_files(base_dir: str, forbidden: List[str]) -> List[str]:
    code, out, _ = run_git(["diff", "--cached", "--name-only"], base_dir)
    if code != 0 or not out:
        return []
    staged = [line.strip().replace("\\", "/") for line in out.splitlines() if line.strip()]
    forbidden_norm = {item.strip().replace("\\", "/") for item in forbidden}
    blocked = []
    for item in staged:
        base_name = os.path.basename(item)
        if item in forbidden_norm or base_name in forbidden_norm or base_name.endswith(".key") or base_name.endswith(".pem"):
            blocked.append(item)
    return blocked


def ensure_branch(base_dir: str, branch: str) -> Tuple[bool, str]:
    code_ref, _, _ = run_git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], base_dir)
    if code_ref == 0:
        code_co, _, err_co = run_git(["checkout", branch], base_dir)
        if code_co != 0:
            return False, f"Branch-a keçid alınmadı ({branch}): {err_co}"
        return True, f"Branch hazırdır: {branch}"

    code_head, _, _ = run_git(["rev-parse", "--verify", "--quiet", "HEAD"], base_dir)
    if code_head == 0:
        code_cb, _, err_cb = run_git(["checkout", "-b", branch], base_dir)
        if code_cb != 0:
            return False, f"Yeni branch yaradıla bilmədi ({branch}): {err_cb}"
        return True, f"Yeni branch yaradıldı: {branch}"

    code_orphan, _, err_orphan = run_git(["checkout", "--orphan", branch], base_dir)
    if code_orphan != 0:
        return False, f"İlkin branch yaradıla bilmədi ({branch}): {err_orphan}"
    return True, f"İlkin branch yaradıldı: {branch}"


def sync_to_github(custom_message: str = "") -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cfg = load_sync_config(base_dir)
    branch = cfg["branch"]
    repo_url = cfg["repo_url"]
    max_retries = max(1, int(cfg.get("max_retries", 3)))
    token = os.environ.get("GITHUB_TOKEN", "").strip()

    code, _, err = run_git(["rev-parse", "--is-inside-work-tree"], base_dir)
    if code != 0:
        print(f"[XƏTA] Bu qovluq Git repository deyil: {err}")
        return 1

    try:
        from build_manifest import write_manifest

        manifest_changed = write_manifest(base_dir)
        print("[+] version.json yeniləndi (fayl hash-ları)." if manifest_changed else "[i] version.json dəyişməyib.")
    except Exception as exc:
        print(f"[XƏTA] version.json yaradıla bilmədi: {exc}")
        return 1

    ok, branch_msg = ensure_branch(base_dir, branch)
    print(f"[*] {branch_msg}")
    if not ok:
        print("[XƏTA] Branch hazırlanmadı.")
        return 1

    code_add, _, err_add = run_git(["add", "-A"], base_dir)
    if code_add != 0:
        print(f"[XƏTA] Fayllar əlavə edilə bilmədi: {err_add}")
        return 1

    blocked = has_forbidden_staged_files(base_dir, cfg.get("forbidden_files", []))
    if blocked:
        run_git(["reset", "HEAD", "--", *blocked], base_dir)
        print(f"[XƏTA] Təhlükəsizlik bloklaması! Bu fayllar GitHub-a göndərilmədi: {', '.join(blocked)}")
        return 1

    code_status, status_out, err_status = run_git(["status", "--porcelain"], base_dir)
    if code_status != 0:
        print(f"[XƏTA] Status yoxlanıla bilmədi: {err_status}")
        return 1

    if not status_out:
        print("[i] GitHub-a göndəriləcək yeni dəyişiklik yoxdur.")
        return 0

    print("[*] Dəyişən fayllar:")
    for line in status_out.splitlines():
        print(f"    {line}")

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    commit_msg = custom_message.strip() if custom_message.strip() else f"{cfg['commit_prefix']}: {timestamp}"

    code_commit, out_commit, err_commit = run_git(["commit", "-m", commit_msg], base_dir)
    if code_commit != 0:
        print(f"[XƏTA] Commit yaradıla bilmədi: {err_commit or out_commit}")
        return 1
    print(f"[+] Commit yaradıldı: {commit_msg}")

    push_target = get_auth_push_url(repo_url, token) if token else "origin"
    for attempt in range(1, max_retries + 1):
        code_push, out_push, err_push = run_git(["push", "-u", push_target, f"HEAD:{branch}"], base_dir)
        if code_push == 0:
            print(f"[OK] Dəyişikliklər uğurla GitHub-a göndərildi -> {repo_url} ({branch})")
            return 0
        safe_err = err_push.replace(token, "***") if token else err_push
        print(f"[!] Push cəhdi {attempt}/{max_retries} alınmadı: {safe_err or out_push}")
        if attempt < max_retries:
            time.sleep(2 * attempt)

    if not token:
        print("[i] Qeyd: GITHUB_TOKEN mühit dəyişəni təyin edilməyibsə, sistemin yadda saxladığı Git credential istifadə olunur.")
    return 1


def _scan_project_files(base_dir: str) -> Dict[str, Tuple[int, int]]:
    snapshot: Dict[str, Tuple[int, int]] = {}
    for root, dirs, files in os.walk(base_dir):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS]
        for fname in files:
            if fname in IGNORED_FILES:
                continue
            _, ext = os.path.splitext(fname)
            if ext.lower() in IGNORED_EXTS:
                continue
            full_path = os.path.join(root, fname)
            rel_path = os.path.relpath(full_path, base_dir).replace("\\", "/")
            try:
                st = os.stat(full_path)
                snapshot[rel_path] = (st.st_mtime_ns, st.st_size)
            except OSError:
                continue
    return snapshot


def watch_and_sync() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    cfg = load_sync_config(base_dir)
    debounce = max(1, int(cfg.get("debounce_seconds", 3)))
    poll_interval = max(0.5, float(cfg.get("poll_interval_seconds", 2)))

    print(f"[*] Avtomatik izləyici başladı (debounce: {debounce}s). Dayandırmaq üçün Ctrl+C basın.")
    prev = _scan_project_files(base_dir)
    pending_since: Optional[float] = None

    try:
        while True:
            time.sleep(poll_interval)
            curr = _scan_project_files(base_dir)
            if curr != prev:
                prev = curr
                pending_since = time.monotonic()
                print("[*] Fayl dəyişikliyi aşkarlandı, sabitləşmə gözlənilir...")
            elif pending_since is not None and (time.monotonic() - pending_since) >= debounce:
                pending_since = None
                sync_to_github()
    except KeyboardInterrupt:
        print("\n[*] İzləyici dayandırıldı.")
        return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--watch" in args:
        sys.exit(watch_and_sync())
    msg = " ".join(args)
    sys.exit(sync_to_github(msg))
''',
    "push_dev.bat": (
        "@echo off\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo [*] GitHub-a gonderilir (version.json avtomatik yenilenir)...\r\n"
        "python sync_github.py %*\r\n"
        "pause\r\n"
    ),
    "watch_dev.bat": "@echo off\ncd /d \"%~dp0\"\npython sync_github.py --watch\npause\n",
    "build_exe.bat": (
        "@echo off\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo [*] EXE qurulur (yalniz launcher.py deyisende ve ya yeni pip paketi elave olunanda lazimdir)...\r\n"
        "pyinstaller --noconfirm --clean --onefile --windowed --name TempMailLauncher "
        "--collect-all requests --collect-all certifi "
        "--hidden-import tkinter --hidden-import tkinter.ttk --hidden-import tkinter.messagebox "
        "launcher.py\r\n"
        "echo.\r\n"
        "echo [OK] Hazirdir: dist\\TempMailLauncher.exe\r\n"
        "pause\r\n"
    ),
}


def write_file(rel_path: str, content: str) -> None:
    parent = os.path.dirname(rel_path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(rel_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"[+] Yazıldı: {rel_path}")


def read_version_txt() -> str:
    if os.path.exists("version.txt"):
        try:
            with open("version.txt", "r", encoding="utf-8") as f:
                val = f.read().strip()
                if val:
                    return val
        except Exception:
            pass
    return "3.2.0"


def sync_env_file(version: str) -> None:
    env_path = ".env"
    if not os.path.exists(env_path):
        with open(env_path, "w", encoding="utf-8") as f:
            f.write(f"GITHUB_REPO=huseynpc/tempmail\nCURRENT_VERSION={version}\n")
        print("[+] Yaradıldı: .env")
        return

    with open(env_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    new_lines: List[str] = []
    has_repo = False
    has_ver = False

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            new_lines.append(line)
            continue
        key = stripped.split("=", 1)[0].strip()
        if key == "DISCORD_WEBHOOK_URL":
            continue
        if key == "GITHUB_REPO":
            has_repo = True
            new_lines.append(line if line.endswith("\n") else line + "\n")
        elif key == "CURRENT_VERSION":
            has_ver = True
            new_lines.append(f"CURRENT_VERSION={version}\n")
        else:
            new_lines.append(line if line.endswith("\n") else line + "\n")

    if not has_repo:
        new_lines.insert(0, "GITHUB_REPO=huseynpc/tempmail\n")
    if not has_ver:
        new_lines.append(f"CURRENT_VERSION={version}\n")

    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(new_lines)
    print("[+] Yeniləndi: .env (versiya sinxronlaşdırıldı)")


def ensure_initial_files_without_overwrite() -> None:
    if not os.path.exists("mails.json"):
        with open("mails.json", "w", encoding="utf-8") as f:
            json.dump({"last_active": None, "accounts": []}, f, indent=4, ensure_ascii=False)
        print("[+] Yaradıldı: mails.json")
    else:
        print("[i] Qorundu (üzərinə yazılmadı): mails.json")

    version = read_version_txt()
    sync_env_file(version)


OBSOLETE = ["updater/__init__.py", "updater/manifest.py", "updater/updater.py"]


def main() -> None:
    for rel_path, content in FILES.items():
        write_file(rel_path, content)
    ensure_initial_files_without_overwrite()
    stale = [p for p in OBSOLETE if os.path.exists(p)]
    if stale:
        print("\n[i] Bu köhnə fayllar artıq istifadə olunmur, istəsən silə bilərsən (updater/ qovluğu):")
        for p in stale:
            print(f"    - {p}")
    print("\n[OK] Setup tamamlandı.")


if __name__ == "__main__":
    main()