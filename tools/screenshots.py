"""Render every screen from synthetic demo data, for visual QA and the README.

    python tools/screenshots.py OUT_DIR [--sizes 1280x720,1366x768,1600x900,1920x1080]
                                        [--pages dashboard,review] [--empty] [--dialogs]

It never opens your real data: each run seeds a fresh demo database in a temporary folder.
No browser is launched. Works headless with QT_QPA_PLATFORM=offscreen (on Windows, set
QT_QPA_FONTDIR=C:/Windows/Fonts as well). See VISUAL_QA.md.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from app.context import AppContext
from app.services.cleanup_run import CleanupRun
from app.services.demo import seed_demo
from app.ui.main_window import NAV, MainWindow
from app.ui.observation_form import ObservationDialog
from app.ui.run_mode import RunModeWindow
from app.ui.theme import apply_theme

DEFAULT_SIZES = "1280x720,1366x768,1600x900,1920x1080"


def _window(root: Path, *, demo_data: bool) -> tuple[AppContext, MainWindow]:
    ctx = AppContext.open(root, demo=demo_data)
    if demo_data:
        seed_demo(ctx)
    win = MainWindow(ctx)
    win.statusBar().showMessage("Demo mode: synthetic data only" if demo_data
                                else "Fresh install: no data", 0)
    return ctx, win


def _select_first(page: object) -> None:
    for attr in ("panel", "table", "queue"):
        panel = getattr(page, attr, None)
        if panel is not None and hasattr(panel, "select_first"):
            panel.select_first()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out", type=Path)
    ap.add_argument("--sizes", default=DEFAULT_SIZES)
    ap.add_argument("--pages", default=",".join(key for key, *_ in NAV))
    ap.add_argument("--empty", action="store_true", help="also render a fresh, empty install")
    ap.add_argument("--dialogs", action="store_true", help="also render secondary windows")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    pages = args.pages.split(",")
    sizes = [tuple(int(v) for v in s.split("x")) for s in args.sizes.split(",")]

    app = QApplication([])
    apply_theme(app)
    with tempfile.TemporaryDirectory(prefix="instaclean-shots-") as tmp:
        ctx, win = _window(Path(tmp) / "demo", demo_data=True)
        win.show()
        for w, h in sizes:
            win.resize(w, h)
            for key in pages:
                win.go(key)
                app.processEvents()
                _select_first(win.pages[key])
                app.processEvents()
                win.grab().save(str(args.out / f"{key}-{w}x{h}.png"))
        if args.dialogs:
            win.resize(1366, 768)
            dlg = ObservationDialog("demo.example", win)
            dlg.show()
            app.processEvents()
            dlg.grab().save(str(args.out / "dialog-observation.png"))
            dlg.close()
            run = RunModeWindow(win, CleanupRun(ctx.reviews.approved_account_ids()))
            run.show()
            app.processEvents()
            run.grab().save(str(args.out / "dialog-run-mode.png"))
            run.close()
        win.reset_browser()
        win.close()
        ctx.close()

        if args.empty:
            ctx, win = _window(Path(tmp) / "fresh", demo_data=False)
            win.resize(1366, 768)
            win.show()
            for key in pages:
                win.go(key)
                app.processEvents()
                win.grab().save(str(args.out / f"empty-{key}.png"))
            win.reset_browser()
            win.close()
            ctx.close()
    print(f"Saved screenshots to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
