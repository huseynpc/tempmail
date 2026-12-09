import base64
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
