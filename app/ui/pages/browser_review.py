"""Browser-assisted review: step through accounts, inspect them in a visible browser window,
record what you saw, decide — and unfollow manually on Instagram yourself."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.browser.controller import ReviewNavigator
from app.core.enums import ObservationSource, ReviewAction, ReviewState
from app.core.errors import InstaCleanError
from app.services.cleanup_run import CleanupRun, RunSummary
from app.ui.observation_form import ObservationForm
from app.ui.pages.accounts import details_html
from app.ui.pages.base import Page
from app.ui.pages.review import MANUAL_NOTICE, confirm_manual_unfollow
from app.ui.run_mode import RUN_INTRO, RunModeWindow, start_of_local_day
from app.ui.widgets import confirm, show_error, watch_future

SOURCES = [("Review queue", "queue"), ("Approved — awaiting manual unfollow", "approved"),
           ("All non-followers", "non_followers"), ("All accounts you follow", "following")]


class BrowserReviewPage(Page):
    title = "Browser Review"
    subtitle = ("Opens profiles in a visible browser window that you control. InstaClean only "
                "navigates — it never clicks, scrapes, or unfollows.")

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.nav = ReviewNavigator()

        top = QHBoxLayout()
        self.source = QComboBox()
        for text, key in SOURCES:
            self.source.addItem(text, key)
        self.source.currentIndexChanged.connect(lambda _i: self.reload(keep=False))
        self.launch_btn = QPushButton("Launch browser")
        self.launch_btn.clicked.connect(self.launch)
        self.auto_open = QCheckBox("Auto-open profiles")
        self.auto_open.setToolTip("Open the profile in the browser whenever you move to "
                                  "another account")
        self.auto_open.setChecked(True)
        self.browser_status = QLabel("Browser not started")
        self.browser_status.setObjectName("muted")
        self.run_btn = QPushButton("▶ Run mode (approved list)")
        self.run_btn.setObjectName("primary")
        self.run_btn.setToolTip("Step through approved accounts quickly: you unfollow on "
                                "Instagram, press Space, and the next profile opens.")
        self.run_btn.clicked.connect(self.start_run)
        self.run_window: RunModeWindow | None = None
        top.addWidget(QLabel("Accounts:"))
        top.addWidget(self.source)
        top.addWidget(self.launch_btn)
        top.addWidget(self.run_btn)
        top.addWidget(self.auto_open)
        top.addStretch(1)
        self.layout_.addLayout(top)
        self.browser_status.setWordWrap(True)
        self.layout_.addWidget(self.browser_status)

        notice = QLabel(MANUAL_NOTICE + (" <i>Demo mode: profiles open as local synthetic "
                                         "pages, never instagram.com.</i>" if self.ctx.demo
                                         else ""))
        notice.setObjectName("notice")
        notice.setWordWrap(True)
        self.layout_.addWidget(notice)

        body = QHBoxLayout()
        left = QVBoxLayout()
        navrow = QHBoxLayout()
        self.prev_btn = QPushButton("◀ Previous")
        self.open_btn = QPushButton("Open profile")
        self.open_btn.setObjectName("primary")
        self.next_btn = QPushButton("Next ▶")
        self.position = QLabel("0 / 0")
        self.prev_btn.clicked.connect(lambda: self._move(self.nav.previous()))
        self.next_btn.clicked.connect(lambda: self._move(self.nav.next()))
        self.open_btn.clicked.connect(self.open_current)
        for w in (self.prev_btn, self.open_btn, self.next_btn, self.position):
            navrow.addWidget(w)
        navrow.addStretch(1)
        left.addLayout(navrow)
        self.detail = QTextBrowser()
        left.addWidget(self.detail, 1)

        decide = QGroupBox("Decision")
        drow = QHBoxLayout(decide)
        self.decision_buttons: dict[str, QPushButton] = {}
        for key, text in (("approve", "Approve"), ("reject", "Reject (keep)"), ("skip", "Skip"),
                          ("protect", "Protect"), ("complete", "I unfollowed manually ✓")):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, k=key: self.decide(k))
            drow.addWidget(b)
            self.decision_buttons[key] = b
        left.addWidget(decide)
        body.addLayout(left, 1)

        right = QVBoxLayout()
        self.form = ObservationForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.addWidget(self.form)
        hl.addStretch(1)
        scroll.setWidget(holder)
        right.addWidget(scroll, 1)
        save_row = QHBoxLayout()
        save = QPushButton("Save observation")
        save.setObjectName("primary")
        save.clicked.connect(self.save_observation)
        self.save_next = QPushButton("Save && next")
        self.save_next.clicked.connect(lambda: self.save_observation(advance=True))
        self.form_status = QLabel()
        self.form_status.setObjectName("muted")
        save_row.addWidget(save)
        save_row.addWidget(self.save_next)
        save_row.addWidget(self.form_status, 1)
        right.addLayout(save_row)
        body.addLayout(right, 1)
        self.layout_.addLayout(body, 1)
        keys = QLabel("Keys: Alt+← / Alt+→ previous / next · Ctrl+O open profile · Alt+1–4 "
                      "quick fill · Ctrl+S save · Ctrl+Enter save & next")
        keys.setObjectName("muted")
        self.layout_.addWidget(keys)
        # QShortcut only fires while this page is visible (its parent must be shown).
        for seq, fn in (("Alt+Left", self.prev_btn.click), ("Alt+Right", self.next_btn.click),
                        ("Ctrl+O", self.open_btn.click), ("Ctrl+S", self.save_observation),
                        ("Ctrl+Return", self.save_next.click),
                        ("Ctrl+Enter", self.save_next.click)):
            QShortcut(QKeySequence(seq), self).activated.connect(fn)

    # ------------------------------------------------------------- data
    def _ids_for_source(self) -> list[int]:
        key = self.source.currentData()
        if key == "queue":
            return self.ctx.reviews.queue_account_ids()
        if key == "approved":
            return self.ctx.reviews.approved_account_ids()
        rows = self.ctx.queries.accounts(following_only=True)
        if key == "non_followers":
            rows = [r for r in rows if not r.is_follower]
        return [r.id for r in rows]

    def reload(self, keep: bool = True) -> None:
        self.nav.load(self._ids_for_source(), keep_current=self.nav.current if keep else None)
        if not keep:
            self.nav.index = 0
        self._render()

    def refresh(self) -> None:
        self.reload(keep=True)

    def focus_account(self, account_id: int) -> None:
        ids = self._ids_for_source()
        if account_id not in ids:
            self.source.blockSignals(True)
            self.source.setCurrentIndex(3)  # all following
            self.source.blockSignals(False)
            ids = self._ids_for_source()
        self.nav.load(ids, keep_current=account_id)
        self.dirty = False
        self._render()
        self.open_current()

    def _render(self) -> None:
        pos, total = self.nav.position()
        self.position.setText(f"{pos} / {total}")
        aid = self.nav.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        for b in (self.prev_btn, self.next_btn, self.open_btn, self.save_next):
            b.setEnabled(row is not None)
        if row is None:
            self.detail.setHtml("<p>No accounts in this list.</p>")
            for b in self.decision_buttons.values():
                b.setEnabled(False)
            return
        self.detail.setHtml(details_html(row))
        state = ReviewState(row.review_state)
        self.decision_buttons["approve"].setEnabled(
            row.actionable and not row.protected and state != ReviewState.APPROVED
            and state != ReviewState.COMPLETED)
        self.decision_buttons["reject"].setEnabled(
            state in (ReviewState.PENDING, ReviewState.SKIPPED, ReviewState.APPROVED))
        self.decision_buttons["skip"].setEnabled(state in (ReviewState.PENDING,
                                                           ReviewState.SKIPPED))
        self.decision_buttons["protect"].setEnabled(not row.protected)
        self.decision_buttons["complete"].setEnabled(
            state == ReviewState.APPROVED and not row.protected)

    def _move(self, _aid: int | None) -> None:
        self.form.reset()
        self.form_status.clear()
        self._render()
        if self.auto_open.isChecked() and self.browser_status.property("running"):
            self.open_current()

    # ------------------------------------------------------------- browser
    def launch(self) -> None:
        self.browser_status.setText("Launching browser…")
        watch_future(self, self.win.browser().launch(), self._launched, self._browser_error)

    def mark_browser_running(self) -> None:
        self._launched(self.win.browser().active_channel or "browser")

    # ------------------------------------------------------------- run mode
    def start_run(self) -> None:
        if self.run_window is not None:
            self.run_window.raise_()
            self.run_window.activateWindow()
            return
        ids = self.ctx.reviews.approved_account_ids()
        if not ids:
            QMessageBox.information(
                self, "Run mode", "There are no approved accounts. Approve accounts in the "
                "Review Center (or here) first.")
            return
        s = self.ctx.settings
        today = self.ctx.reviews.completed_count_since(start_of_local_day())
        if not confirm(self, "Start Run mode", RUN_INTRO.format(
                today=today, limit=s.daily_unfollow_soft_limit, n=len(ids))):
            return
        run = CleanupRun(ids, confirmed_today_before=today,
                         soft_daily_limit=s.daily_unfollow_soft_limit)
        self.run_window = RunModeWindow(self.win, run)
        self.run_window.finished.connect(self._run_finished)
        self.run_btn.setEnabled(False)
        self.run_window.start()

    def _run_finished(self, summary: RunSummary) -> None:
        self.run_window = None
        self.run_btn.setEnabled(True)
        self.run_status = f"Run mode finished: {summary.text()}."
        self.browser_status.setText(self.run_status)
        self.win.status(self.run_status)
        self.win.data_changed()

    def _launched(self, channel: str) -> None:
        self.browser_status.setProperty("running", True)
        self.browser_status.setText(f"Browser running ({channel})")

    def _browser_error(self, exc: BaseException) -> None:
        self.browser_status.setProperty("running", False)
        self.browser_status.setText("Browser error")
        show_error(self, "Browser", exc)

    def open_current(self) -> None:
        aid = self.nav.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        if row is None:
            return
        self.browser_status.setText(f"Opening @{row.username}…")
        try:
            fut = self.win.browser().open_profile(row.username)
        except (InstaCleanError, ValueError) as exc:
            self._browser_error(exc)
            return
        watch_future(self, fut, lambda _url: self._launched(
            self.win.browser().active_channel or "browser"), self._browser_error)

    # ------------------------------------------------------------- actions
    def save_observation(self, advance: bool = False) -> None:
        aid = self.nav.current
        if aid is None:
            return
        try:
            acts, prof = self.form.build(ObservationSource.BROWSER_REVIEW)
            self.ctx.observations.record_inspection(aid, acts, prof)
        except (ValueError, InstaCleanError) as exc:
            self.form_status.setText(f"Not saved: {exc}")
            return
        self.form_status.setText("Observation saved; assessment updated.")
        self.form.reset()
        self.win.data_changed(skip=self)
        self.reload(keep=True)
        if advance:
            self._move(self.nav.next())

    def decide(self, key: str) -> None:
        aid = self.nav.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        if row is None:
            return
        try:
            if key == "complete":
                if not confirm_manual_unfollow(self, [row.username]):
                    return
                self.ctx.reviews.apply(aid, ReviewAction.COMPLETE, confirm_manual_unfollow=True,
                                       note="confirmed from browser review")
            elif key == "protect":
                self.ctx.reviews.apply(aid, ReviewAction.PROTECT,
                                       protect_reason="Protected during browser review")
            else:
                self.ctx.reviews.apply(aid, ReviewAction(key))
        except InstaCleanError as exc:
            show_error(self, "Action refused", exc)
            return
        self.win.data_changed(skip=self)
        before = self.nav.index
        self.nav.load(self._ids_for_source())
        if aid in self.nav.ids:  # still in list (e.g. approved list) → advance
            self.nav.index = min(self.nav.ids.index(aid) + 1, len(self.nav.ids) - 1)
        else:
            self.nav.index = min(before, max(len(self.nav.ids) - 1, 0))
        self._move(self.nav.current)
