"""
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


def _http_get(url: str, log: Log, timeout: int = 12) -> Optional[requests.Response]:
    try:
        verify = certifi.where()
        if not verify or not os.path.exists(verify):
            verify = True
        return requests.get(
            url,
            headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"},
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


def fetch_manifest(repo: str, branch: str, log: Log) -> Optional[dict]:
    url = f"{RAW_BASE}/{repo}/{quote(branch, safe='/')}/{REMOTE_MANIFEST}?_cb={os.urandom(4).hex()}"
    res = _http_get(url, log)
    if res is None:
        return None
    if res.status_code != 200:
        hint = " (repo private ola bilər və ya version.json push edilməyib)" if res.status_code == 404 else ""
        log.add(f"[!] version.json oxunmadı: HTTP {res.status_code}{hint}")
        return None
    try:
        manifest = _validate_manifest(json.loads(res.content.decode("utf-8-sig")))
    except Exception:
        manifest = None
    if manifest is None:
        log.add("[!] version.json formatı yanlışdır.")
    return manifest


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
            url = f"{RAW_BASE}/{repo}/{quote(branch, safe='/')}/{quote(rel)}?_cb={os.urandom(4).hex()}"
            res = _http_get(url, log, timeout=20)
            if res is None or res.status_code != 200:
                log.add(f"[!] Fayl endirilmədi: {rel} (HTTP {res.status_code if res is not None else '-'})")
                shutil.rmtree(staging, ignore_errors=True)
                return None
            data = res.content
            if len(data) > MAX_FILE_BYTES:
                log.add(f"[!] Fayl çox böyükdür: {rel}")
                shutil.rmtree(staging, ignore_errors=True)
                return None
            if _sha256(rel, data) != want:
                log.add(f"[!] Hash uyğun gəlmir: {rel} (GitHub keşi ola bilər, növbəti açılışda təkrar yoxlanacaq).")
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
