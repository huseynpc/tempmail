import json
import os
import re
import shutil
import sys

from updater.manifest import build_manifest_data


def _sync_bundled_version(base_dir: str, version: str) -> None:
    targets = [
        os.path.join(base_dir, "updater", "updater.py"),
        os.path.join(base_dir, "app.py"),
    ]
    for path in targets:
        if not os.path.isfile(path):
            continue
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        updated = re.sub(
            r'BUNDLED_VERSION\s*=\s*"[^"]+"',
            f'BUNDLED_VERSION = "{version}"',
            content,
        )
        if updated != content:
            with open(path, "w", encoding="utf-8") as f:
                f.write(updated)


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    ver_path = os.path.join(base_dir, "version.txt")
    version = "3.2.0"
    if os.path.exists(ver_path):
        with open(ver_path, "r", encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                version = v
    if len(sys.argv) > 1 and sys.argv[1].strip():
        version = sys.argv[1].strip()

    _sync_bundled_version(base_dir, version)

    dist_exe = os.path.join(base_dir, "dist", "TempMailLauncher.exe")
    release_dir = os.path.join(base_dir, "release")
    if os.path.isfile(dist_exe):
        os.makedirs(release_dir, exist_ok=True)
        shutil.copy2(dist_exe, os.path.join(release_dir, "TempMailLauncher.exe"))
        print("[+] release/TempMailLauncher.exe yeniləndi.")

    manifest = build_manifest_data(base_dir, version=version, branch="development")
    out_path = os.path.join(base_dir, "version.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)
    print(f"[OK] version.json yaradıldı (v{version}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
