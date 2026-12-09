import base64
import json
import os
import subprocess
import sys
import time
from typing import List, Optional, Tuple
import requests


DEFAULT_REPO = "huseynpc/tempmail"
DEFAULT_BRANCH = "development"
BUNDLED_VERSION = "3.2.0"
EXE_REMOTE_PATH = "release/TempMailLauncher.exe"


def _get_verify_arg() -> bool | str:
    try:
        import certifi

        ca_path = certifi.where()
        if ca_path and os.path.exists(ca_path):
            return ca_path
    except Exception:
        pass
    return True


def _read_repo_and_branch() -> Tuple[str, str]:
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO).strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", DEFAULT_BRANCH).strip() or DEFAULT_BRANCH
    return repo, branch


def cleanup_old_exe() -> None:
    if not getattr(sys, "frozen", False):
        return
    old_path = f"{os.path.abspath(sys.executable)}.old"
    if os.path.exists(old_path):
        for _ in range(5):
            try:
                os.remove(old_path)
                break
            except Exception:
                time.sleep(0.2)


def _fetch_remote_text(repo: str, branch: str, rel_path: str, logs: List[str]) -> Optional[str]:
    verify_arg = _get_verify_arg()
    api_url = f"https://api.github.com/repos/{repo}/contents/{rel_path}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "TempMailUpdater",
    }
    try:
        res = requests.get(
            api_url,
            params={"ref": branch, "_ts": os.urandom(4).hex()},
            headers=headers,
            timeout=10,
            verify=verify_arg,
        )
        if res.status_code == 200:
            data = res.json()
            if isinstance(data, dict) and data.get("encoding") == "base64" and data.get("content"):
                clean_b64 = str(data["content"]).replace("\n", "").replace("\r", "")
                return base64.b64decode(clean_b64).decode("utf-8", errors="replace").strip()
            dl_url = data.get("download_url") if isinstance(data, dict) else None
            if dl_url:
                sep = "&" if "?" in dl_url else "?"
                raw_res = requests.get(
                    f"{dl_url}{sep}_cb={os.urandom(4).hex()}",
                    headers={"User-Agent": "TempMailUpdater", "Cache-Control": "no-cache"},
                    timeout=10,
                    verify=verify_arg,
                )
                if raw_res.status_code == 200:
                    return raw_res.text.strip()
        else:
            logs.append(f"[!] GitHub API cavabı ({rel_path}): HTTP {res.status_code}")
    except Exception as exc:
        logs.append(f"[!] GitHub API xətası ({rel_path}): {exc}")

    raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{rel_path}?_cb={os.urandom(4).hex()}"
    try:
        fb_res = requests.get(
            raw_url,
            headers={"User-Agent": "TempMailUpdater", "Cache-Control": "no-cache"},
            timeout=10,
            verify=verify_arg,
        )
        if fb_res.status_code == 200:
            return fb_res.text.strip()
        logs.append(f"[!] GitHub RAW cavabı ({rel_path}): HTTP {fb_res.status_code}")
    except Exception as exc:
        logs.append(f"[!] GitHub RAW xətası ({rel_path}): {exc}")

    return None


def _download_new_exe(repo: str, branch: str, dest_new_path: str, logs: List[str]) -> bool:
    verify_arg = _get_verify_arg()
    candidates = [
        f"https://github.com/{repo}/releases/latest/download/TempMailLauncher.exe",
        f"https://raw.githubusercontent.com/{repo}/{branch}/{EXE_REMOTE_PATH}?_cb={os.urandom(4).hex()}",
    ]
    for url in candidates:
        try:
            res = requests.get(
                url,
                headers={"User-Agent": "TempMailUpdater", "Cache-Control": "no-cache"},
                timeout=30,
                stream=True,
                allow_redirects=True,
                verify=verify_arg,
            )
            if res.status_code == 200:
                total = 0
                with open(dest_new_path, "wb") as f:
                    for chunk in res.iter_content(chunk_size=65536):
                        if chunk:
                            f.write(chunk)
                            total += len(chunk)
                if total > 500_000:
                    with open(dest_new_path, "rb") as chk:
                        magic = chk.read(2)
                    if magic == b"MZ":
                        return True
                if os.path.exists(dest_new_path):
                    os.remove(dest_new_path)
        except Exception as exc:
            logs.append(f"[!] EXE yükləmə xətası: {exc}")
    return False


def check_and_self_update() -> Tuple[bool, List[str]]:
    logs: List[str] = []
    cleanup_old_exe()
    repo, branch = _read_repo_and_branch()
    logs.append(f"[*] Yeniləmə yoxlanılır (daxili: v{BUNDLED_VERSION})...")

    remote_ver = _fetch_remote_text(repo, branch, "version.txt", logs)
    if not remote_ver:
        ver_json = _fetch_remote_text(repo, branch, "version.json", logs)
        if ver_json:
            try:
                remote_ver = str(json.loads(ver_json).get("version", "")).strip()
            except Exception:
                remote_ver = ""

    if not remote_ver:
        logs.append("[!] Uzaq versiya yoxlanıla bilmədi, mövcud versiya işlədilir.")
        return False, logs

    if remote_ver == BUNDLED_VERSION:
        logs.append(f"[+] Proqram ən son versiyadadır (v{BUNDLED_VERSION}).")
        return False, logs

    logs.append(f"[*] Yeni versiya tapıldı: v{remote_ver}. EXE yenilənir...")
    if not getattr(sys, "frozen", False):
        logs.append("[i] Skript rejimində EXE əvəzlənməsi atlandı.")
        return False, logs

    exe_path = os.path.abspath(sys.executable)
    new_exe_path = f"{exe_path}.new"
    old_exe_path = f"{exe_path}.old"

    if not _download_new_exe(repo, branch, new_exe_path, logs):
        logs.append("[!] Yeni EXE paketi GitHub-da tapılmadı (release/TempMailLauncher.exe və ya GitHub Release).")
        return False, logs

    try:
        if os.path.exists(old_exe_path):
            os.remove(old_exe_path)
        os.rename(exe_path, old_exe_path)
        os.rename(new_exe_path, exe_path)
        subprocess.Popen([exe_path], cwd=os.path.dirname(exe_path))
        return True, logs
    except Exception as exc:
        logs.append(f"[!] EXE dəyişdirilərkən xəta: {exc}")
        if not os.path.exists(exe_path) and os.path.exists(old_exe_path):
            try:
                os.rename(old_exe_path, exe_path)
            except Exception:
                pass
        return False, logs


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
