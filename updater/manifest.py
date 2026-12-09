import hashlib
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
