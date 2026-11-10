import os
import sys
import updater

def main():
    # Əvvəlcə güncəlləməni yoxla (əgər varsa, proqram özünü bağlayacaq)
    updater.check_and_update()
    
    # Güncəlləmə yoxdursa, GUI-ni aç
    try:
        import app
        app.run_app()
    except Exception as e:
        print(f"GUI başladıla bilmədi: {e}")

if __name__ == "__main__":
    main()