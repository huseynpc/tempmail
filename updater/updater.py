import json
import os
import shutil
import subprocess
from typing import Optional
import requests

from updater.manifest import sha256_file


DEFAULT_REPO = "huseynpc/tempmail"
DEFAULT_BRANCH = "development"


def _read_env_or_file(base_dir: str) -> tuple[str, str, str]:
    repo = os.environ.get("GITHUB_REPO", DEFAULT_REPO).strip() or DEFAULT_REPO
    branch = os.environ.get("GITHUB_BRANCH", DEFAULT_BRANCH).strip() or DEFAULT_BRANCH
    local_ver = ""

    env_path = os.path.join(base_dir, ".env")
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
                    elif k == "CURRENT_VERSION" and v:
                        local_ver = v
        except Exception:
            pass

    ver_path = os.path.join(base_dir, "version.txt")
    if os.path.exists(ver_path):
        try:
            with open(ver_path, "r", encoding="utf-8") as f:
                v = f.read().strip()
                if v:
                    local_ver = v
        except Exception:
            pass

    return repo, branch, local_ver or "0.0.0"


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


def check_and_apply_updates(base_dir: Optional[str] = None) -> bool:
    work_dir = os.path.abspath(base_dir or os.getcwd())
    repo, branch, current_version = _read_env_or_file(work_dir)
    raw_base = f"https://raw.githubusercontent.com/{repo}/{branch}"

    try:
        m_res = requests.get(f"{raw_base}/version.json", timeout=6)
        if m_res.status_code != 200:
            v_res = requests.get(f"{raw_base}/version.txt", timeout=6)
            if v_res.status_code == 200:
                remote_ver = v_res.text.strip()
                if remote_ver and remote_ver != current_version:
                    with open(os.path.join(work_dir, "version.txt"), "w", encoding="utf-8") as f:
                        f.write(remote_ver + "\n")
            return False

        manifest = m_res.json()
        remote_version = str(manifest.get("version", "")).strip()
        files_map = manifest.get("files") or {}
        if not remote_version or remote_version == current_version or not isinstance(files_map, dict):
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

            dl_res = requests.get(f"{raw_base}/{safe_rel}", timeout=12)
            if dl_res.status_code != 200:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return False

            tmp_file = os.path.join(tmp_dir, *safe_rel.split("/"))
            os.makedirs(os.path.dirname(tmp_file), exist_ok=True)
            with open(tmp_file, "wb") as f:
                f.write(dl_res.content)

            if sha256_file(tmp_file).lower() != expected_hash:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return False

            staged.append((safe_rel, tmp_file))

        if not staged:
            with open(os.path.join(work_dir, "version.txt"), "w", encoding="utf-8") as f:
                f.write(remote_version + "\n")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return False

        if _backup_and_apply(work_dir, tmp_dir, backup_dir, staged):
            with open(os.path.join(work_dir, "version.txt"), "w", encoding="utf-8") as f:
                f.write(remote_version + "\n")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            shutil.rmtree(backup_dir, ignore_errors=True)
            return True

        shutil.rmtree(tmp_dir, ignore_errors=True)
        return False
    except Exception:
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
        entry_script,
    ]


def run_pyinstaller(base_dir: str) -> int:
    cmd = build_exe_command("launcher.py", "TempMailLauncher")
    proc = subprocess.run(cmd, cwd=base_dir)
    return proc.returncode
