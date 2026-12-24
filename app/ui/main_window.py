from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QResizeEvent, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, __version__
from app.browser.controller import BrowserController
from app.browser.url_policy import demo_resolver, instagram_resolver
from app.context import AppContext
from app.ui.branding import app_icon, mark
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
from app.ui.theme import T, icon
from app.ui.widgets import Toast

NAV = [
    # key, title, page class, Lucide icon, sidebar group
    ("dashboard", "Dashboard", DashboardPage, "layout-dashboard", "Overview"),
    ("import", "Import Data", ImportPage, "download", "Overview"),
    ("following", "Following", FollowingPage, "users", "Accounts"),
    ("non_followers", "Non-Followers", NonFollowersPage, "user-x", "Accounts"),
    ("activity", "Activity Analysis", ActivityPage, "activity", "Accounts"),
    ("suspicious", "Suspicious Accounts", SuspiciousPage, "shield-alert", "Accounts"),
    ("pending", "Pending Requests", PendingRequestsPage, "clock", "Accounts"),
    ("changes", "Changes", ChangesPage, "git-compare-arrows", "Accounts"),
    ("review", "Review Center", ReviewPage, "list-checks", "Cleanup"),
    ("browser", "Browser Review", BrowserReviewPage, "globe", "Cleanup"),
    ("protected", "Protected Accounts", ProtectedPage, "shield-check", "Cleanup"),
    ("history", "Cleanup History", HistoryPage, "history", "Cleanup"),
    ("settings", "Settings", SettingsPage, "settings", "App"),
]


class MainWindow(QMainWindow):
    def __init__(self, ctx: AppContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._browser: BrowserController | None = None
        self.setWindowTitle(f"{APP_NAME} {__version__}" + (" — DEMO MODE" if ctx.demo else ""))
        self.setWindowIcon(app_icon())
        self.resize(1366, 820)
        self.setMinimumSize(1200, 680)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(16, 16))
        self.nav.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.nav.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.stack = QStackedWidget()
        self.stack.setObjectName("content")
        self.pages: dict[str, Page] = {}
        self._keys: list[str] = []
        self._row_of: dict[str, int] = {}
        group = None
        for n, (key, title, cls, icon_name, grp) in enumerate(NAV):
            if grp != group:
                group = grp
                header = QListWidgetItem(grp.upper())
                header.setFlags(Qt.ItemFlag.NoItemFlags)  # drawn as a section label
                self.nav.addItem(header)
            page = cls(self)
            self.pages[key] = page
            self._keys.append(key)
            self.stack.addWidget(page)
            item = QListWidgetItem(icon(icon_name, T.text_2, active=T.text), title)
            shortcut = f"Ctrl+{n + 1}" if n < 9 else ""
            item.setToolTip(f"{title}  ({shortcut})" if shortcut else title)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.nav.addItem(item)
            self._row_of[key] = self.nav.count() - 1
            if shortcut:
                QShortcut(QKeySequence(shortcut), self, activated=lambda k=key: self.go(k))
        self.browser_page: BrowserReviewPage = self.pages["browser"]  # type: ignore[assignment]
        self.nav.currentItemChanged.connect(self._on_nav_item)

        side = QVBoxLayout()
        side.setContentsMargins(0, T.s4, 0, T.s3)
        side.setSpacing(T.s2)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(T.s4, 0, T.s4, T.s2)
        brand_row.setSpacing(T.s2)
        logo = QLabel()
        logo.setObjectName("brandMark")
        logo.setPixmap(mark(44))
        logo.setScaledContents(True)
        logo.setFixedSize(22, 22)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        brand_row.addWidget(logo)
        brand_row.addWidget(brand)
        brand_row.addStretch(1)
        side.addLayout(brand_row)
        if ctx.demo:
            badge = QLabel("Demo mode · synthetic data")
            badge.setObjectName("modeBadge")
            badge.setToolTip("A separate database with generated demo.* accounts. "
                             "Your real data is never mixed in.")
            row = QHBoxLayout()
            row.setContentsMargins(T.s4, 0, T.s4, 0)
            row.addWidget(badge)
            row.addStretch(1)
            side.addLayout(row)
        side.addWidget(self.nav, 1)
        foot = QLabel(f"v{__version__} · local only")
        foot.setObjectName("sidebarFooter")
        foot.setToolTip(f"Data folder: {ctx.paths.root}")
        foot.setContentsMargins(T.s4 + 2, 0, T.s4, 0)
        side.addWidget(foot)
        side_w = QWidget()
        side_w.setObjectName("sidebar")
        side_w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        side_w.setLayout(side)
        side_w.setFixedWidth(T.sidebar_width)

        central = QWidget()
        central.setObjectName("content")
        central.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lay = QHBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(side_w)
        lay.addWidget(self.stack, 1)
        self.setCentralWidget(central)
        self.toast = Toast(central)
        self.statusBar().showMessage(f"Data: {ctx.paths.root}", 0)
        self.go("dashboard")

    # ------------------------------------------------------------ navigation
    def _on_nav_item(self, item: QListWidgetItem | None, _prev: object = None) -> None:
        key = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if key not in self.pages:
            return
        self.stack.setCurrentIndex(self._keys.index(key))
        self.pages[key].ensure_fresh()

    def go(self, key: str) -> None:
        self.nav.setCurrentRow(self._row_of[key])

    def open_in_browser_review(self, account_id: int) -> None:
        self.go("browser")
        self.browser_page.focus_account(account_id)

    def notify(self, text: str, tone: str = "positive",
               action: tuple[str, Callable[[], None]] | None = None) -> None:
        """Non-intrusive feedback after an operation; *action* is e.g. ("Undo", fn)."""
        self.toast.show_message(text, tone, action)
        self.statusBar().showMessage(text, 8000)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self.toast.reposition()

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
            self.browser_page.set_browser_state("idle")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.browser_page.run_window is not None:
            self.browser_page.run_window.close()
        self.reset_browser()
        super().closeEvent(event)


__all__ = ["MainWindow", "Qt"]
