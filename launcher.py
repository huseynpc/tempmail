import os
import sys

from updater.updater import check_and_apply_updates


def _resolve_runtime_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def main() -> None:
    runtime_dir = _resolve_runtime_dir()
    if runtime_dir not in sys.path:
        sys.path.insert(0, runtime_dir)
    os.chdir(runtime_dir)

    check_and_apply_updates(runtime_dir)

    try:
        import app

        app.run_app()
    except Exception as exc:
        print(f"Tətbiq başladıla bilmədi: {exc}")


if __name__ == "__main__":
    main()
