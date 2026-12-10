import hashlib
import importlib
import importlib.machinery
import json
import os
import re
import sys
import time
import traceback
import types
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
LOCAL_STATE_FILE = ".update_state.json"

TEXT_EXTS = {
    ".py", ".txt", ".json", ".md", ".cfg", ".ini", ".toml",
    ".yml", ".yaml", ".csv", ".html", ".css", ".js",
}

MAX_FILES = 400
MAX_FILE_BYTES = 8 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9_./-]+$")


def _pin_imports() -> None:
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


def _safe_rel(rel: str) -> bool:
    if not rel or rel.startswith("/") or "\\" in rel or ":" in rel:
        return False
    return all(p not in ("", ".", "..") for p in rel.split("/"))


def _http_get(url: str, logs: List[str], timeout: int = 12, extra: Optional[dict] = None) -> Optional[requests.Response]:
    try:
        verify = certifi.where()
        if not verify or not os.path.exists(verify):
            verify = True
        headers = {"User-Agent": USER_AGENT, "Cache-Control": "no-cache"}
        headers.update(extra or {})
        return requests.get(url, headers=headers, timeout=timeout, verify=verify)
    except Exception as exc:
        logs.append(f"[!] Bağlantı xətası: {exc.__class__.__name__}")
        return None


def _sources(repo: str, branch: str, rel: str, api_first: bool):
    b = quote(branch, safe="/")
    raw = ("raw", f"{RAW_BASE}/{repo}/{b}/{quote(rel)}", {})
    api = (
        "api",
        f"{API_BASE}/repos/{repo}/contents/{quote(rel)}?ref={b}",
        {"Accept": "application/vnd.github.raw+json"},
    )
    return [api, raw] if api_first else [raw, api]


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


def fetch_manifest(repo: str, branch: str, logs: List[str]) -> Optional[dict]:
    for name, url, extra in _sources(repo, branch, REMOTE_MANIFEST, api_first=True):
        res = _http_get(url, logs, extra=extra)
        if res is None or res.status_code != 200:
            if res is not None:
                logs.append(f"[!] version.json oxunmadı [{name}]: HTTP {res.status_code}")
            continue
        try:
            data = json.loads(res.content.decode("utf-8-sig"))
        except Exception:
            logs.append(f"[!] version.json [{name}] JSON deyil.")
            continue
        manifest = _validate_manifest(data)
        if manifest is not None:
            return manifest
    return None


def _read_state(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, LOCAL_STATE_FILE), "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
    except Exception:
        pass
    return {}


def _write_state(data_dir: str, version: str, files: Dict[str, str]) -> None:
    try:
        with open(os.path.join(data_dir, LOCAL_STATE_FILE), "w", encoding="utf-8") as f:
            json.dump({"version": version, "files": files}, f, indent=2)
    except Exception:
        pass


def fetch_memory_modules(repo: str, branch: str, logs: List[str]) -> tuple[str, Dict[str, str]]:
    logs.append("[*] Yeniləmə yoxlanılır...")
    manifest = fetch_manifest(repo, branch, logs)
    if manifest is None:
        logs.append("[!] Manifest alına bilmədi.")
        return "", {}

    version = manifest["version"] or "?"
    files: Dict[str, str] = manifest["files"]
    py_sources: Dict[str, str] = {}

    for rel in sorted(files):
        if not rel.endswith(".py"):
            continue
        want = files[rel]
        got_bytes: Optional[bytes] = None
        for name, url, extra in _sources(repo, branch, rel, api_first=False):
            res = _http_get(url, logs, timeout=20, extra=extra)
            if res is None or res.status_code != 200:
                continue
            if len(res.content) > MAX_FILE_BYTES:
                logs.append(f"[!] Fayl çox böyükdür: {rel}")
                continue
            if _sha256(rel, res.content) != want:
                logs.append(f"[!] {rel} [{name}]: hash uyğun gəlmir.")
                continue
            got_bytes = res.content
            break

        if got_bytes is None:
            logs.append(f"[!] {rel} yüklənə bilmədi.")
            return "", {}

        source = _norm_bytes(rel, got_bytes).decode("utf-8")
        compile(source, rel, "exec")
        py_sources[rel] = source

    if "app.py" not in py_sources:
        logs.append("[!] app.py tapılmadı.")
        return "", {}

    logs.append(f"[+] Yaddaşdan hazırlandı: v{version} ({len(py_sources)} modul).")
    return version, py_sources


class _MemoryFinder:
    def __init__(self, sources_by_mod: Dict[str, tuple[str, bool]]):
        self.sources_by_mod = sources_by_mod

    def find_spec(self, fullname: str, path, target=None):
        if fullname not in self.sources_by_mod:
            return None
        _, is_pkg = self.sources_by_mod[fullname]
        return importlib.machinery.ModuleSpec(fullname, self, is_package=is_pkg)

    def create_module(self, spec):
        return None

    def exec_module(self, module) -> None:
        fullname = module.__name__
        source, is_pkg = self.sources_by_mod[fullname]
        rel_label = fullname.replace(".", "/") + ("/__init__.py" if is_pkg else ".py")
        module.__file__ = f"<memory>/{rel_label}"
        if is_pkg:
            module.__path__ = []
            module.__package__ = fullname
        else:
            module.__package__ = fullname.rsplit(".", 1)[0] if "." in fullname else ""
        code_obj = compile(source, module.__file__, "exec")
        exec(code_obj, module.__dict__)


def _install_memory_modules(py_sources: Dict[str, str]) -> None:
    sources_by_mod: Dict[str, tuple[str, bool]] = {}

    for rel, source in py_sources.items():
        if rel == "__init__.py":
            continue
        if rel.endswith("/__init__.py"):
            mod_name = rel[: -len("/__init__.py")].replace("/", ".")
            sources_by_mod[mod_name] = (source, True)
        elif rel.endswith(".py"):
            mod_name = rel[:-3].replace("/", ".")
            sources_by_mod[mod_name] = (source, False)

    for mod_name in list(sources_by_mod.keys()):
        parts = mod_name.split(".")
        for i in range(1, len(parts)):
            parent = ".".join(parts[:i])
            if parent not in sources_by_mod:
                sources_by_mod[parent] = ("", True)

    for mod_name in list(sources_by_mod.keys()):
        sys.modules.pop(mod_name, None)

    finder = _MemoryFinder(sources_by_mod)
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _MemoryFinder)]
    sys.meta_path.insert(0, finder)

    importlib.import_module("app")


def _fatal(logs: List[str], text: str) -> None:
    detail = "\n".join(logs[-8:])
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Temp Mail Pro", f"{text}\n\n{detail}")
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
    _load_env_file(os.path.join(base, ".env"))
    _load_env_file(os.path.join(data_dir, ".env"))

    repo = os.environ.get("GITHUB_REPO", "").strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", "").strip() or DEFAULT_BRANCH
    if not REPO_RE.match(repo) or not BRANCH_RE.match(branch):
        repo, branch = DEFAULT_REPO, DEFAULT_BRANCH

    logs: List[str] = []
    version, py_sources = fetch_memory_modules(repo, branch, logs)
    if not py_sources:
        _fatal(logs, "Yeniləmə/modul yaddaşa yüklənə bilmədi.")
        sys.exit(1)

    state = _read_state(data_dir)
    prev_ver = state.get("version") or "-"
    if prev_ver != version:
        logs.append(f"[*] Versiya: {prev_ver} -> {version}")
    _write_state(data_dir, version, {"app.py": "memory"})

    try:
        _install_memory_modules(py_sources)
        app_mod = sys.modules.get("app")
        if not app_mod or not hasattr(app_mod, "run_app"):
            raise ImportError("app.run_app tapılmadı")
        app_mod.run_app(active_version=version, startup_logs=logs)
    except SystemExit:
        raise
    except Exception:
        logs.append("[XƏTA] Proqram xətası:\n" + traceback.format_exc())
        _fatal(logs, "Proqram işləyərkən xəta baş verdi.")
        sys.exit(1)


if __name__ == "__main__":
    main()