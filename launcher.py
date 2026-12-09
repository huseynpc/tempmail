import importlib.util
import os
import sys
from types import ModuleType
from typing import Optional

from updater.updater import check_and_apply_updates


def _resolve_runtime_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _load_module_from_file(module_name: str, file_path: str) -> Optional[ModuleType]:
    if not os.path.isfile(file_path):
        return None
    spec = importlib.util.spec_from_file_location(module_name, file_path)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    runtime_dir = _resolve_runtime_dir()
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    os.chdir(runtime_dir)

    check_and_apply_updates(runtime_dir)

    external_app = os.path.join(runtime_dir, "app.py")
    app_mod = _load_module_from_file("app", external_app)
    if app_mod is None:
        import app as app_mod

    try:
        app_mod.run_app()
    except Exception as exc:
        print(f"Tətbiq başladıla bilmədi: {exc}")


if __name__ == "__main__":
    main()
