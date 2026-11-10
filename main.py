import os
import sys
import updater

def main():
    updater.check_and_update()
    try:
        import app
        app.run_app()  # BURANI DƏYİŞDİK
    except Exception as e:
        print(f"GUI başladıla bilmədi: {e}")

if __name__ == "__main__":
    main()