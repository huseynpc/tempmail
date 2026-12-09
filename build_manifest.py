import json
import os
import sys

from updater.manifest import build_manifest_data


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    ver_path = os.path.join(base_dir, "version.txt")
    version = "3.1.6"
    if os.path.exists(ver_path):
        with open(ver_path, "r", encoding="utf-8") as f:
            v = f.read().strip()
            if v:
                version = v
    if len(sys.argv) > 1 and sys.argv[1].strip():
        version = sys.argv[1].strip()

    manifest = build_manifest_data(base_dir, version=version, branch="development")
    out_path = os.path.join(base_dir, "version.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=4, ensure_ascii=False)
    print(f"[OK] version.json yaradıldı (v{version}, {len(manifest['files'])} fayl).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
