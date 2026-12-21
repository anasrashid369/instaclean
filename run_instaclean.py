"""Launcher used by PyInstaller and for running from source: ``python run_instaclean.py``."""

from app.ui.app import main

if __name__ == "__main__":
    raise SystemExit(main())
