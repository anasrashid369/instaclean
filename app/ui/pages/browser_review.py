"""Browser-assisted review: step through accounts, inspect them in a visible browser window,
record what you saw, decide — and unfollow manually on Instagram yourself."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from app.browser.controller import ReviewNavigator
from app.core.enums import ObservationSource, ReviewAction, ReviewState
from app.core.errors import InstaCleanError
from app.services.cleanup_run import CleanupRun, RunSummary
from app.ui.account_detail import AccountDetail
from app.ui.observation_form import ObservationForm
from app.ui.pages.base import Page
from app.ui.pages.review import MANUAL_NOTICE, confirm_manual_unfollow
from app.ui.run_mode import RUN_INTRO, RunModeWindow, start_of_local_day
from app.ui.theme import T, dot, icon
from app.ui.widgets import confirm, show_error, watch_future

SOURCES = [("Review queue", "queue"), ("Approved — awaiting manual unfollow", "approved"),
           ("All non-followers", "non_followers"), ("All accounts you follow", "following")]


DECISION_TIPS = {
    "approve": "Approve: add to your unfollow to-do list (you unfollow manually)",
    "reject": "Keep: decide to keep following this account",
    "skip": "Skip: decide later",
    "protect": "Protect: add to the whitelist so it is never suggested",
    "complete": "Record that you already unfollowed this account yourself on Instagram",
}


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
        self.run_btn = QPushButton("Run mode (approved list)")
        self.run_btn.setObjectName("primary")
        self.run_btn.setIcon(icon("play", T.on_accent))
        self.launch_btn.setIcon(icon("globe", T.text_2))
        self.run_btn.setToolTip("Step through approved accounts quickly: you unfollow on "
                                "Instagram, press Space, and the next profile opens.")
        self.run_btn.clicked.connect(self.start_run)
        self.run_window: RunModeWindow | None = None
        top.setSpacing(T.s2)
        src_label = QLabel("Accounts")
        src_label.setObjectName("muted")
        top.addWidget(src_label)
        top.addWidget(self.source)
        top.addWidget(self.launch_btn)
        top.addWidget(self.run_btn)
        top.addWidget(self.auto_open)
        top.addStretch(1)
        self.layout_.addLayout(top)
        self.browser_status.setWordWrap(True)
        self.browser_status.setObjectName("meta")
        self.browser_dot = QLabel()
        state_row = QHBoxLayout()
        state_row.setSpacing(T.s1)
        state_row.addWidget(self.browser_dot)
        state_row.addWidget(self.browser_status, 1)
        self.layout_.addLayout(state_row)
        self.set_browser_state("idle")

        notice = QLabel(MANUAL_NOTICE + (" <i>Demo mode: profiles open as local synthetic "
                                         "pages, never instagram.com.</i>" if self.ctx.demo
                                         else ""))
        notice.setObjectName("notice")
        notice.setWordWrap(True)
        self.layout_.addWidget(notice)

        body = QSplitter(Qt.Orientation.Horizontal)
        body.setChildrenCollapsible(False)
        left_w = QWidget()
        left = QVBoxLayout(left_w)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(T.s2)
        navrow = QHBoxLayout()
        self.prev_btn = QPushButton("Previous")
        self.prev_btn.setIcon(icon("chevron-left", T.text_2))
        self.prev_btn.setToolTip("Previous account (Alt+←)")
        self.open_btn = QPushButton("Open profile")
        self.open_btn.setObjectName("primary")
        self.open_btn.setIcon(icon("square-arrow-out-up-right", T.on_accent))
        self.open_btn.setToolTip("Open this profile in the review browser (Ctrl+O)")
        self.next_btn = QPushButton("Next")
        self.next_btn.setIcon(icon("chevron-right", T.text_2))
        self.next_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.next_btn.setToolTip("Next account (Alt+→)")
        self.position = QLabel("0 / 0")
        self.position.setObjectName("muted")
        self.prev_btn.clicked.connect(lambda: self._move(self.nav.previous()))
        self.next_btn.clicked.connect(lambda: self._move(self.nav.next()))
        self.open_btn.clicked.connect(self.open_current)
        for w in (self.prev_btn, self.open_btn, self.next_btn, self.position):
            navrow.addWidget(w)
        navrow.addStretch(1)
        left.addLayout(navrow)
        self.detail = AccountDetail(self.ctx)
        left.addWidget(self.detail, 1)

        drow = QHBoxLayout()
        drow.setSpacing(T.s2)
        self.decision_buttons: dict[str, QPushButton] = {}
        for key, text, icon_name in (("approve", "Approve", "check"), ("reject", "Keep", "x"),
                                     ("skip", "Skip", "chevron-right"),
                                     ("protect", "Protect", "shield-check"),
                                     ("complete", "I unfollowed it", "circle-check")):
            b = QPushButton(text)
            b.setIcon(icon(icon_name, T.text_2))
            b.setToolTip(DECISION_TIPS[key])
            b.clicked.connect(lambda _=False, k=key: self.decide(k))
            drow.addWidget(b)
            self.decision_buttons[key] = b
        drow.addStretch(1)
        left.addLayout(drow)
        body.addWidget(left_w)

        right_w = QWidget()
        right = QVBoxLayout(right_w)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(T.s2)
        self.form = ObservationForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        holder = QWidget()
        hl = QVBoxLayout(holder)
        hl.setContentsMargins(0, 0, T.s2, 0)
        hl.addWidget(self.form)
        hl.addStretch(1)
        scroll.setWidget(holder)
        right.addWidget(scroll, 1)
        save_row = QHBoxLayout()
        save = self.save_btn = QPushButton("Save observation")
        save.setObjectName("primary")
        save.setToolTip("Save (Ctrl+S)")
        save.clicked.connect(self.save_observation)
        self.save_next = QPushButton("Save && next")
        self.save_next.setToolTip("Save and move to the next account (Ctrl+Enter)")
        self.save_next.clicked.connect(lambda: self.save_observation(advance=True))
        self.form_status = QLabel()
        self.form_status.setObjectName("muted")
        save_row.addWidget(save)
        save_row.addWidget(self.save_next)
        save_row.addWidget(self.form_status, 1)
        right.addLayout(save_row)
        body.addWidget(right_w)
        # The form never clips: its column gets at least what the form needs, and the
        # account panel on the left gives way (it wraps text and scrolls).
        right_w.setMinimumWidth(self.form.minimumSizeHint().width() + 28)
        left_w.setMinimumWidth(max(300, drow.sizeHint().width()))
        body.setStretchFactor(0, 4)
        body.setStretchFactor(1, 5)
        self.layout_.addWidget(body, 1)
        keys = QLabel("Keys: Alt+← / Alt+→ previous / next · Ctrl+O open profile · Alt+1–4 "
                      "quick fill · Ctrl+S save · Ctrl+Enter save & next")
        keys.setObjectName("meta")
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
        for b in (self.prev_btn, self.next_btn, self.open_btn, self.save_btn, self.save_next):
            b.setEnabled(row is not None)
        if row is None:
            self.detail.show_row(None, "No accounts in this list. Import your data, or pick "
                                       "another list above.")
            for b in self.decision_buttons.values():
                b.setEnabled(False)
            return
        self.detail.show_row(row)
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
    #: state → (marker tone, default text). "running" also gates auto-open on other pages.
    BROWSER_STATES = {
        "idle": ("none", "Browser not started. It launches on first use, or press Launch "
                         "browser."),
        "launching": ("info", "Launching browser…"),
        "running": ("positive", "Browser running"),
        "opening": ("info", "Opening profile…"),
        "error": ("danger", "Browser error. Check that Microsoft Edge or Chrome is installed "
                            "(Settings → Browser), then launch again."),
    }

    def set_browser_state(self, state: str, text: str | None = None) -> None:
        tone, default = self.BROWSER_STATES[state]
        self.browser_dot.setPixmap(dot(tone))
        self.browser_status.setText(text or default)
        if state in ("running", "idle", "error"):
            self.browser_status.setProperty("running", state == "running")
        self.launch_btn.setEnabled(state != "launching")

    def launch(self) -> None:
        self.set_browser_state("launching")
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
        self.set_browser_state("running", f"Browser running · {self.run_status}")
        self.win.status(self.run_status)
        self.win.data_changed()

    def _launched(self, channel: str) -> None:
        self.set_browser_state("running", f"Browser running ({channel}). You stay in control: "
                                          "InstaClean only navigates.")

    def _browser_error(self, exc: BaseException) -> None:
        self.set_browser_state("error")
        show_error(self, "Browser", exc)

    def open_current(self) -> None:
        aid = self.nav.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        if row is None:
            return
        self.set_browser_state("opening", f"Opening @{row.username}…")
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
