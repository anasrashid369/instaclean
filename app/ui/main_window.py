from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, __version__
from app.browser.controller import BrowserController
from app.browser.url_policy import demo_resolver, instagram_resolver
from app.context import AppContext
from app.ui.pages.accounts import ActivityPage, FollowingPage, NonFollowersPage, SuspiciousPage
from app.ui.pages.base import Page
from app.ui.pages.browser_review import BrowserReviewPage
from app.ui.pages.changes import ChangesPage
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.history import HistoryPage
from app.ui.pages.import_page import ImportPage
from app.ui.pages.pending import PendingRequestsPage
from app.ui.pages.protected import ProtectedPage
from app.ui.pages.review import ReviewPage
from app.ui.pages.settings import SettingsPage

NAV = [
    ("dashboard", "Dashboard", DashboardPage),
    ("import", "Import Data", ImportPage),
    ("following", "Following", FollowingPage),
    ("non_followers", "Non-Followers", NonFollowersPage),
    ("pending", "Pending Requests", PendingRequestsPage),
    ("changes", "Changes", ChangesPage),
    ("activity", "Activity Analysis", ActivityPage),
    ("suspicious", "Suspicious Accounts", SuspiciousPage),
    ("review", "Review Center", ReviewPage),
    ("protected", "Protected Accounts", ProtectedPage),
    ("browser", "Browser Review", BrowserReviewPage),
    ("history", "Cleanup History", HistoryPage),
    ("settings", "Settings", SettingsPage),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._browser: BrowserController | None = None
        self.setWindowTitle(f"{APP_NAME} {__version__}" + (" — DEMO MODE" if ctx.demo else ""))
        self.resize(1320, 820)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setFixedWidth(210)
        self.stack = QStackedWidget()
        self.pages: dict[str, Page] = {}
        self._keys: list[str] = []
        for key, title, cls in NAV:
            page = cls(self)
            self.pages[key] = page
            self._keys.append(key)
            self.stack.addWidget(page)
            self.nav.addItem(title)
        self.browser_page: BrowserReviewPage = self.pages["browser"]  # type: ignore[assignment]
        self.nav.currentRowChanged.connect(self._on_nav)

        side = QVBoxLayout()
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(0)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        side.addWidget(brand)
        if ctx.demo:
            badge = QLabel("DEMO MODE")
            badge.setObjectName("modeBadge")
            side.addWidget(badge)
        side.addWidget(self.nav, 1)
        side_w = QWidget()
        side_w.setLayout(side)
        side_w.setFixedWidth(210)

        central = QWidget()
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side_w)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage(f"Data: {ctx.paths.root}", 0)
        self.nav.setCurrentRow(0)

    # ------------------------------------------------------------ navigation
    def _on_nav(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        page = self.pages[self._keys[row]]
        page.ensure_fresh()

    def go(self, key: str) -> None:
        self.nav.setCurrentRow(self._keys.index(key))

    def current_page(self) -> Page:
        return self.pages[self._keys[self.stack.currentIndex()]]

    def data_changed(self, skip: Page | None = None) -> None:
        """Mark every page stale and refresh the visible one."""
        for p in self.pages.values():
            p.dirty = True
        cur = self.current_page()
        if cur is not skip:
            cur.ensure_fresh()
        else:
            cur.dirty = False

    def status(self, msg: str) -> None:
        self.statusBar().showMessage(msg, 8000)

    # ------------------------------------------------------------ browser
    def browser(self) -> BrowserController:
        if self._browser is None:
            s = self.ctx.settings
            resolver = demo_resolver(self.ctx.paths.root / "demo_pages") if self.ctx.demo \
                else instagram_resolver
            self._browser = BrowserController(
                channel=s.browser_channel,
                user_data_dir=self.ctx.paths.browser_profile if s.browser_persistent_profile
                else None,
                resolver=resolver,
            )
        return self._browser

    def reset_browser(self) -> None:
        if self._browser is not None:
            self._browser.shutdown()
            self._browser = None
            self.browser_page.browser_status.setProperty("running", False)
            self.browser_page.browser_status.setText("Browser not started")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.browser_page.run_window is not None:
            self.browser_page.run_window.close()
        self.reset_browser()
        super().closeEvent(event)


__all__ = ["MainWindow", "Qt"]
