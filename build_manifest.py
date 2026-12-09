"""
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
