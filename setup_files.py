import json
import os
from typing import Dict, List


FILES: Dict[str, str] = {
    "version.txt": "3.1.8\n",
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
        ".update_tmp/\n"
        ".update_backup/\n"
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
    "updater/__init__.py": "# updater package\n",
    "updater/manifest.py": r'''import hashlib
import os
from typing import Dict, List


MANAGED_FILES: List[str] = [
    "app.py",
    "main.py",
    "core/__init__.py",
    "core/models.py",
    "core/otp_extractor.py",
    "core/storage.py",
    "core/hardware_id.py",
    "providers/__init__.py",
    "providers/base_provider.py",
    "providers/mail_tm/__init__.py",
    "providers/mail_tm/api.py",
]


def sha256_file(file_path: str) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def build_manifest_data(base_dir: str, version: str, branch: str = "development") -> dict:
    entries: Dict[str, dict] = {}
    for rel_path in MANAGED_FILES:
        full_path = os.path.join(base_dir, rel_path)
        if os.path.isfile(full_path):
            entries[rel_path] = {
                "sha256": sha256_file(full_path),
                "size": os.path.getsize(full_path),
            }
    return {
        "version": version.strip(),
        "branch": branch.strip(),
        "files": entries,
    }
''',
    "updater/updater.py": r'''import base64
import json
import os
import shutil
import subprocess
import sys
import traceback
from typing import Optional
import requests

from updater.manifest import sha256_file


DEFAULT_REPO = "huseynpc/tempmail"
DEFAULT_BRANCH = "development"


def _resolve_work_dir(base_dir: Optional[str] = None) -> str:
    if base_dir:
        return os.path.abspath(base_dir)
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.abspath(os.getcwd())


def _write_err_log(work_dir: str, msg: str) -> None:
    try:
        with open(os.path.join(work_dir, "update_error.log"), "w", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def _clear_err_log(work_dir: str) -> None:
    err_path = os.path.join(work_dir, "update_error.log")
    if os.path.exists(err_path):
        try:
            os.remove(err_path)
        except Exception:
            pass


def _read_local_version(work_dir: str) -> str:
    ver_path = os.path.join(work_dir, "version.txt")
    if os.path.exists(ver_path):
        try:
            with open(ver_path, "r", encoding="utf-8") as f:
                val = f.read().strip()
                if val:
                    return val
        except Exception:
            pass
    return ""


def _write_local_version(work_dir: str, version: str) -> None:
    if not version:
        return
    try:
        ver_path = os.path.join(work_dir, "version.txt")
        tmp_ver = f"{ver_path}.tmp"
        with open(tmp_ver, "w", encoding="utf-8") as f:
            f.write(version.strip() + "\n")
        os.replace(tmp_ver, ver_path)
    except Exception:
        pass


def _read_repo_and_branch(work_dir: str) -> tuple[str, str]:
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO).strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", DEFAULT_BRANCH).strip() or DEFAULT_BRANCH
    env_path = os.path.join(work_dir, ".env")
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if not s or s.startswith("#") or "=" not in s:
                        continue
                    k, v = s.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k == "GITHUB_REPO" and v:
                        repo = v
                    elif k == "GITHUB_BRANCH" and v:
                        branch = v
        except Exception:
            pass
    return repo, branch


def _safe_rel_path(base_dir: str, rel_path: str) -> Optional[str]:
    norm = rel_path.replace("\\", "/").lstrip("/")
    if not norm or ".." in norm.split("/"):
        return None
    full = os.path.abspath(os.path.join(base_dir, *norm.split("/")))
    base_abs = os.path.abspath(base_dir)
    if full != base_abs and not full.startswith(base_abs + os.sep):
        return None
    return norm


def _backup_and_apply(base_dir: str, tmp_dir: str, backup_dir: str, staged_files: list[tuple[str, str]]) -> bool:
    os.makedirs(backup_dir, exist_ok=True)
    applied: list[tuple[str, str]] = []
    try:
        for rel_norm, src_tmp in staged_files:
            dst_path = os.path.join(base_dir, *rel_norm.split("/"))
            bak_path = os.path.join(backup_dir, *rel_norm.split("/"))
            os.makedirs(os.path.dirname(dst_path), exist_ok=True)
            if os.path.exists(dst_path):
                os.makedirs(os.path.dirname(bak_path), exist_ok=True)
                shutil.copy2(dst_path, bak_path)
            shutil.copy2(src_tmp, dst_path)
            applied.append((rel_norm, dst_path))
        return True
    except Exception:
        for rel_norm, dst_path in applied:
            bak_path = os.path.join(backup_dir, *rel_norm.split("/"))
            if os.path.exists(bak_path):
                try:
                    shutil.copy2(bak_path, dst_path)
                except Exception:
                    pass
        return False


def _get_verify_arg() -> bool | str:
    try:
        import certifi

        ca_path = certifi.where()
        if ca_path and os.path.exists(ca_path):
            return ca_path
    except Exception:
        pass
    return True


def _fetch_github_content_bytes(repo: str, branch: str, rel_path: str, work_dir: str) -> Optional[bytes]:
    verify_arg = _get_verify_arg()
    api_url = f"https://api.github.com/repos/{repo}/contents/{rel_path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "TempMailUpdater",
    }
    try:
        res = requests.get(api_url, params={"ref": branch}, headers=headers, timeout=10, verify=verify_arg)
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict) and data.get("encoding") == "base64" and data.get("content"):
                clean_b64 = str(data["content"]).replace("\n", "").replace("\r", "")
                return base64.b64decode(clean_b64)
            dl_url = data.get("download_url") if isinstance(data, dict) else None
            if dl_url:
                sep = "&" if "?" in dl_url else "?"
                raw_res = requests.get(
                    f"{dl_url}{sep}_cb=1",
                    headers={"User-Agent": "TempMailUpdater"},
                    timeout=12,
                    verify=verify_arg,
                )
                if raw_res.status_code == 200:
                    return raw_res.content
        else:
            _write_err_log(work_dir, f"API status {res.status_code} for {rel_path}: {res.text[:250]}")
    except Exception as exc:
        _write_err_log(work_dir, f"API exception for {rel_path}: {exc!r}")

    raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{rel_path}"
    try:
        fb_res = requests.get(raw_url, headers={"User-Agent": "TempMailUpdater"}, timeout=10, verify=verify_arg)
        if fb_res.status_code == 200:
            return fb_res.content
        _write_err_log(work_dir, f"RAW status {fb_res.status_code} for {rel_path}")
    except Exception as exc:
        _write_err_log(work_dir, f"RAW exception for {rel_path}: {exc!r}")
    return None


def check_and_apply_updates(base_dir: Optional[str] = None) -> bool:
    work_dir = _resolve_work_dir(base_dir)
    repo, branch = _read_repo_and_branch(work_dir)
    local_ver = _read_local_version(work_dir)

    try:
        manifest_bytes = _fetch_github_content_bytes(repo, branch, "version.json", work_dir)
        if not manifest_bytes:
            ver_bytes = _fetch_github_content_bytes(repo, branch, "version.txt", work_dir)
            if ver_bytes:
                remote_ver = ver_bytes.decode("utf-8", errors="replace").strip()
                if remote_ver and remote_ver != local_ver:
                    _write_local_version(work_dir, remote_ver)
            return False

        manifest = json.loads(manifest_bytes.decode("utf-8"))
        remote_version = str(manifest.get("version", "")).strip()
        files_map = manifest.get("files") or {}
        if not remote_version or not isinstance(files_map, dict):
            _write_err_log(work_dir, "Invalid version.json structure")
            return False

        tmp_dir = os.path.join(work_dir, ".update_tmp")
        backup_dir = os.path.join(work_dir, ".update_backup")
        shutil.rmtree(tmp_dir, ignore_errors=True)
        shutil.rmtree(backup_dir, ignore_errors=True)
        os.makedirs(tmp_dir, exist_ok=True)

        staged: list[tuple[str, str]] = []
        for raw_rel, meta in files_map.items():
            safe_rel = _safe_rel_path(work_dir, str(raw_rel))
            if not safe_rel or not isinstance(meta, dict):
                continue
            expected_hash = str(meta.get("sha256", "")).strip().lower()
            if not expected_hash:
                continue

            local_target = os.path.join(work_dir, *safe_rel.split("/"))
            if os.path.isfile(local_target) and sha256_file(local_target).lower() == expected_hash:
                continue

            content_bytes = _fetch_github_content_bytes(repo, branch, safe_rel, work_dir)
            if not content_bytes:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return False

            tmp_file = os.path.join(tmp_dir, *safe_rel.split("/"))
            os.makedirs(os.path.dirname(tmp_file), exist_ok=True)
            with open(tmp_file, "wb") as f:
                f.write(content_bytes)

            if sha256_file(tmp_file).lower() != expected_hash:
                _write_err_log(work_dir, f"Hash mismatch for {safe_rel}")
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return False

            staged.append((safe_rel, tmp_file))

        if staged:
            applied_ok = _backup_and_apply(work_dir, tmp_dir, backup_dir, staged)
            shutil.rmtree(tmp_dir, ignore_errors=True)
            shutil.rmtree(backup_dir, ignore_errors=True)
            if applied_ok:
                _write_local_version(work_dir, remote_version)
                _clear_err_log(work_dir)
                return True
            return False

        shutil.rmtree(tmp_dir, ignore_errors=True)
        if local_ver != remote_version:
            _write_local_version(work_dir, remote_version)
        _clear_err_log(work_dir)
        return False
    except Exception:
        _write_err_log(work_dir, traceback.format_exc())
        return False


def build_exe_command(entry_script: str = "launcher.py", exe_name: str = "TempMailLauncher") -> list[str]:
    return [
        "pyinstaller",
        "--noconfirm",
        "--onefile",
        "--windowed",
        "--name",
        exe_name,
        "--collect-all",
        "requests",
        "--collect-all",
        "certifi",
        entry_script,
    ]


def run_pyinstaller(base_dir: str) -> int:
    cmd = build_exe_command("launcher.py", "TempMailLauncher")
    proc = subprocess.run(cmd, cwd=base_dir)
    return proc.returncode
''',
    "build_manifest.py": r'''import json
import os
import sys

from updater.manifest import build_manifest_data


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    ver_path = os.path.join(base_dir, "version.txt")
    version = "3.1.8"
    if os.path.exists(ver_path):
        with open(ver_path, "r", encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                version = v
    if len(sys.argv) > 1 and sys.argv[1].strip():
        version = sys.argv[1].strip()

    manifest = build_manifest_data(base_dir, version=version, branch="development")
    out_path = os.path.join(base_dir, "version.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)
    print(f"[OK] version.json yaradıldı (v{version}, {len(manifest['files'])} fayl).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
''',
    "launcher.py": r'''import importlib.util
import os
import sys
from types import ModuleType
from typing import Optional

from updater.updater import check_and_apply_updates


def _resolve_runtime_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _load_module_from_file(module_name: str, file_path: str) -> Optional[ModuleType]:
    if not os.path.isfile(file_path):
        return None
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    runtime_dir = _resolve_runtime_dir()
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    os.chdir(runtime_dir)

    check_and_apply_updates(runtime_dir)

    external_app = os.path.join(runtime_dir, "app.py")
    app_mod = _load_module_from_file("app", external_app)
    if app_mod is None:
        import app as app_mod

    try:
        app_mod.run_app()
    except Exception as exc:
        print(f"Tətbiq başladıla bilmədi: {exc}")


if __name__ == "__main__":
    main()
''',
    "app.py": r'''import datetime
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
IGNORED_DIRS = {".git", "__pycache__", "dist", "build", ".venv", "venv", "env", ".update_tmp", ".update_backup"}
IGNORED_FILES = {".env", "mails.json", "mails.json.tmp", "sync_config.json"}
IGNORED_EXTS = {".pyc", ".pyo", ".pyd", ".log", ".tmp", ".swp", ".spec", ".key", ".pem"}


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
        "echo [*] Manifest yenilenir...\r\n"
        "python build_manifest.py\r\n"
        "if errorlevel 1 (\r\n"
        "    echo [XETA] build_manifest.py xeta verdi, push dayandirildi.\r\n"
        "    pause\r\n"
        "    exit /b 1\r\n"
        ")\r\n"
        "echo [*] GitHub-a gonderilir...\r\n"
        "python sync_github.py %*\r\n"
        "pause\r\n"
    ),
    "watch_dev.bat": "@echo off\ncd /d \"%~dp0\"\npython sync_github.py --watch\npause\n",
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
    return "3.1.8"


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
    print("[+] Yeniləndi: .env (webhook silindi, versiya sinxronlaşdırıldı)")


def ensure_initial_files_without_overwrite() -> None:
    if not os.path.exists("mails.json"):
        with open("mails.json", "w", encoding="utf-8") as f:
            json.dump({"last_active": None, "accounts": []}, f, indent=4, ensure_ascii=False)
        print("[+] Yaradıldı: mails.json")
    else:
        print("[i] Qorundu (üzərinə yazılmadı): mails.json")

    version = read_version_txt()
    sync_env_file(version)


def main() -> None:
    for rel_path, content in FILES.items():
        write_file(rel_path, content)
    ensure_initial_files_without_overwrite()
    print("\n[OK] Setup tamamlandı.")


if __name__ == "__main__":
    main()