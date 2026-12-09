import json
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
