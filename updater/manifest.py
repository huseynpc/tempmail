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


def build_manifest_data(base_dir: str, version: str, branch: str = "development") -> dict:
    entries: Dict[str, dict] = {}
    for rel_path in MANAGED_FILES:
        full_path = os.path.join(base_dir, rel_path)
        if os.path.isfile(full_path):
            entries[rel_path] = {
                "size": os.path.getsize(full_path),
            }
    return {
        "version": version.strip(),
        "branch": branch.strip(),
        "exe_asset": "TempMailLauncher.exe",
        "files": entries,
    }
