import sys
from updater.updater import BUNDLED_VERSION, check_and_self_update
import app


def main() -> None:
    restarted, update_logs = check_and_self_update()
    if restarted:
        sys.exit(0)
    app.run_app(active_version=BUNDLED_VERSION, startup_logs=update_logs)


if __name__ == "__main__":
    main()
