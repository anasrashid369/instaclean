"""Application entry point."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from app import APP_NAME
from app.context import AppContext
from app.core.config import default_data_dir
from app.utils.logging_setup import configure_logging


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="instaclean", description=f"{APP_NAME} desktop app")
    p.add_argument("--demo", action="store_true",
                   help="run with a separate, synthetic demo dataset")
    p.add_argument("--reset-demo", action="store_true", help="regenerate the demo dataset")
    p.add_argument("--data-dir", type=Path, help="override the data directory")
    return p.parse_args(argv)


def build_context(args: argparse.Namespace) -> AppContext:
    base = args.data_dir or default_data_dir()
    root = base / "demo" if args.demo else base
    configure_logging(root / "logs")
    ctx = AppContext.open(root, demo=args.demo)
    if args.demo:
        from app.database.maintenance import delete_all_data
        from app.services.demo import seed_demo

        if args.reset_demo:
            delete_all_data(ctx.db)
        if not ctx.queries.import_history():
            seed_demo(ctx)
    return ctx


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    from PySide6.QtWidgets import QApplication

    from app.ui.branding import app_icon
    from app.ui.main_window import MainWindow
    from app.ui.theme import apply_theme

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    apply_theme(app)
    app.setWindowIcon(app_icon())
    ctx = build_context(args)
    logging.getLogger(__name__).info("starting (demo=%s)", args.demo)
    win = MainWindow(ctx)
    win.show()
    try:
        return app.exec()
    finally:
        ctx.close()
