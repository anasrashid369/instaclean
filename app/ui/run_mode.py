"""Run mode window: a small always-on-top panel that floats over the review browser.

The loop is: InstaClean opens a profile → **you** click Following → Unfollow on Instagram →
you press Space here → InstaClean records the manual unfollow and opens the next profile.
InstaClean never clicks anything on Instagram; the confirmation is always your keypress.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.browser.controller import NavResult
from app.core.enums import ReviewAction, ReviewState, label
from app.core.errors import InstaCleanError
from app.services.cleanup_run import CleanupRun, RunOutcome, RunSummary
from app.ui.widgets import watch_future

if TYPE_CHECKING:
    from app.ui.main_window import MainWindow

MAX_CONSECUTIVE_FAILURES = 3

RUN_INTRO = (
    "Run mode steps through your approved list one profile at a time.\n\n"
    "For each profile:\n"
    "  1. InstaClean opens it in the review browser.\n"
    "  2. YOU click Following → Unfollow on Instagram.\n"
    "  3. You press Space (or click ✓) in the Run mode panel. This records that you\n"
    "     unfollowed manually, and the next profile opens.\n\n"
    "S skips, P protects, F marks a profile that would not open, Esc stops.\n"
    "InstaClean never clicks, types or unfollows anything on Instagram.\n\n"
    "Unfollowed today so far: {today} (soft daily limit: {limit}).\n\n"
    "Start Run mode for {n} approved account(s)?"
)


def start_of_local_day(now: datetime | None = None) -> datetime:
    local = (now or datetime.now().astimezone()).astimezone()
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


class RunModeWindow(QWidget):
    finished = Signal(object)  # RunSummary

    def __init__(self, win: MainWindow, run: CleanupRun) -> None:
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.WindowStaysOnTopHint)
        self.win, self.ctx, self.run = win, win.ctx, run
        self._token = 0
        self._loading = False
        self._paused = False
        self._failures_in_row = 0
        self._ended = False
        self.setWindowTitle("InstaClean — Run mode")
        self.setObjectName("runWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setMinimumWidth(460)

        lay = QVBoxLayout(self)
        head = QHBoxLayout()
        self.position = QLabel()
        self.position.setObjectName("muted")
        self.timer_label = QLabel()
        self.timer_label.setObjectName("muted")
        head.addWidget(self.position)
        head.addStretch(1)
        head.addWidget(self.timer_label)
        lay.addLayout(head)

        self.username = QLabel()
        self.username.setObjectName("runUsername")
        self.username.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.username)
        self.reason = QLabel()
        self.reason.setWordWrap(True)
        self.reason.setObjectName("muted")
        lay.addWidget(self.reason)
        self.state = QLabel()
        self.state.setWordWrap(True)
        lay.addWidget(self.state)

        self.buttons: dict[str, QPushButton] = {}
        grid = QGridLayout()
        specs: list[tuple[str, str, str, Callable[[], None], int, int, int]] = [
            ("confirm", "✓  I unfollowed it — next   [Space]", "Space", self.confirm, 0, 0, 2),
            ("skip", "Skip   [S]", "S", self.skip, 1, 0, 1),
            ("protect", "Protect   [P]", "P", self.protect, 1, 1, 1),
            ("failed", "Couldn't open — skip   [F]", "F", self.mark_failed, 2, 0, 1),
            ("reopen", "Reopen profile   [R]", "R", self.reopen, 2, 1, 1),
            ("stop", "Stop   [Esc]", "Esc", self.close, 3, 0, 2),
        ]
        for key, text, shortcut, fn, r, c, span in specs:
            b = QPushButton(text)
            # Buttons never take focus, so Space can't accidentally press whichever one has it.
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(fn)
            grid.addWidget(b, r, c, 1, span)
            self.buttons[key] = b
            sc = QShortcut(QKeySequence(shortcut), self)
            sc.setContext(Qt.ShortcutContext.WindowShortcut)
            sc.activated.connect(lambda b=b: b.isEnabled() and b.click())
        self.buttons["confirm"].setObjectName("primary")
        self.buttons["confirm"].setMinimumHeight(44)
        self.buttons["stop"].setObjectName("danger")
        lay.addLayout(grid)

        self.stats = QLabel()
        self.stats.setObjectName("muted")
        lay.addWidget(self.stats)
        self.pace = QLabel()
        self.pace.setObjectName("notice")
        self.pace.setWordWrap(True)
        self.pace.hide()
        lay.addWidget(self.pace)
        self.last_event = QLabel()
        self.last_event.setObjectName("muted")
        self.last_event.setWordWrap(True)
        lay.addWidget(self.last_event)

        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self._update_stats)
        self._tick.start()

    # ------------------------------------------------------------ lifecycle
    def start(self) -> None:
        self.show()
        self.raise_()
        self._open_current()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._end()
        super().closeEvent(event)

    def _end(self) -> None:
        if self._ended:
            return
        self._ended = True
        self._tick.stop()
        self._token += 1  # ignore any navigation still in flight
        self.finished.emit(self.run.summary())

    # ------------------------------------------------------------ navigation
    def _open_current(self) -> None:
        self._paused = False
        if self.run.finished:
            self._render()
            self.state.setText("<b>Done.</b> Every account in this run has been handled.")
            self.close()
            return
        row = self.ctx.queries.account(self.run.current)  # type: ignore[arg-type]
        if row is None or row.review_state != ReviewState.APPROVED.value or row.protected:
            # Changed elsewhere since the run started: never act on a stale decision.
            self.last_event.setText("Skipped an account whose state changed since the run "
                                    "started.")
            self.run.record(RunOutcome.SKIPPED)
            self._open_current()
            return
        self._loading = True
        self._token += 1
        token = self._token
        self._render()
        self.state.setText(f"Opening @{row.username}…")
        try:
            fut = self.win.browser().open_profile_checked(row.username)
        except (InstaCleanError, ValueError) as exc:
            self._nav_failed(token, exc)
            return
        watch_future(self, fut, lambda res: self._nav_done(token, res),
                     lambda exc: self._nav_failed(token, exc))

    def _nav_done(self, token: int, res: NavResult) -> None:
        if token != self._token:
            return
        self._loading = False
        self.win.browser_page.mark_browser_running()
        if res.login_wall:
            self._pause("Instagram is asking you to log in or complete a check. Do that "
                        "yourself in the browser window, then press Reopen (R).")
            return
        if res.http_error:
            self._auto_fail(f"the profile page returned HTTP {res.status} (deleted or renamed?)")
            return
        self._failures_in_row = 0
        self.state.setText("Unfollow it on Instagram yourself (Following → Unfollow), then "
                           "press <b>Space</b>.")
        self._render()

    def _nav_failed(self, token: int, exc: BaseException) -> None:
        if token != self._token:
            return
        self._loading = False
        self._auto_fail(f"it could not be opened ({exc})")

    def _auto_fail(self, why: str) -> None:
        username = self._current_username()
        self._failures_in_row += 1
        if self._failures_in_row >= MAX_CONSECUTIVE_FAILURES:
            self._pause(f"{self._failures_in_row} profiles in a row failed to open; the last "
                        f"one because {why}. Check the browser window and your connection, then "
                        "press Reopen (R) to retry, or F to skip.")
            return
        self.run.record(RunOutcome.FAILED)
        self.last_event.setText(f"@{username} was skipped because {why}. It stays approved.")
        self._open_current()

    def _pause(self, message: str) -> None:
        self._paused = True
        self.state.setText(f"<b>Paused.</b> {message}")
        self._render()

    # ------------------------------------------------------------ actions
    def confirm(self) -> None:
        aid = self.run.current
        if aid is None or self._loading or self._paused:
            return
        username = self._current_username()
        try:
            self.ctx.reviews.apply(aid, ReviewAction.COMPLETE, confirm_manual_unfollow=True,
                                   note="confirmed in run mode")
        except InstaCleanError as exc:
            self.last_event.setText(f"@{username} not recorded: {exc}")
            self.run.record(RunOutcome.SKIPPED)
        else:
            self.run.record(RunOutcome.CONFIRMED)
            self.last_event.setText(f"Recorded: you unfollowed @{username}.")
        self.win.data_changed()
        if self.run.needs_limit_prompt():
            self.run.limit_acknowledged = True
            keep_going = QMessageBox.question(
                self, "Daily pace",
                f"You have confirmed {self.run.confirmed_today} manual unfollows today, which "
                f"reaches your soft limit of {self.run.soft_daily_limit}.\n\nInstagram limits "
                "how many accounts you can unfollow in a short period and may temporarily "
                "block the action. Many people spread a large cleanup over several days.\n\n"
                "Continue anyway?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            ) == QMessageBox.StandardButton.Yes
            if not keep_going:
                self.close()
                return
        self._open_current()

    def skip(self) -> None:
        if self.run.current is None:
            return
        self.last_event.setText(f"Skipped @{self._current_username()}; it stays approved.")
        self.run.record(RunOutcome.SKIPPED)
        self._open_current()

    def protect(self) -> None:
        aid = self.run.current
        if aid is None:
            return
        username = self._current_username()
        try:
            self.ctx.reviews.apply(aid, ReviewAction.PROTECT,
                                   protect_reason="Protected during run mode")
        except InstaCleanError as exc:
            self.last_event.setText(f"@{username} could not be protected: {exc}")
            return
        self.run.record(RunOutcome.PROTECTED)
        self.last_event.setText(f"Protected @{username}; it will never be recommended again.")
        self.win.data_changed()
        self._open_current()

    def mark_failed(self) -> None:
        if self.run.current is None:
            return
        self._failures_in_row = 0
        self.last_event.setText(f"Marked @{self._current_username()} as not opened; it stays "
                                "approved.")
        self.run.record(RunOutcome.FAILED)
        self._open_current()

    def reopen(self) -> None:
        if self.run.current is not None:
            self._failures_in_row = 0
            self._open_current()

    # ------------------------------------------------------------ rendering
    def _current_username(self) -> str:
        aid = self.run.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        return row.username if row else "?"

    def _render(self) -> None:
        aid = self.run.current
        row = self.ctx.queries.account(aid) if aid is not None else None
        self.position.setText(f"Account {self.run.position} of {self.run.total}")
        self.username.setText(f"@{row.username}" if row else "—")
        if row is not None:
            reasons = " ".join(r.strip() for r in row.recommendation_reasons[:2])
            self.reason.setText(label(row.category) + (f" — {reasons}" if reasons else ""))
        else:
            self.reason.clear()
        ready = row is not None and not self._loading
        self.buttons["confirm"].setEnabled(ready and not self._paused)
        self.buttons["skip"].setEnabled(row is not None)
        self.buttons["protect"].setEnabled(ready)
        self.buttons["failed"].setEnabled(row is not None)
        self.buttons["reopen"].setEnabled(row is not None and not self._loading)
        self._update_stats()

    def _update_stats(self) -> None:
        r = self.run
        mins, secs = divmod(int(r.elapsed().total_seconds()), 60)
        self.timer_label.setText(f"{mins}:{secs:02d}")
        spa = r.seconds_per_account()
        self.stats.setText(
            f"Unfollowed {r.count(RunOutcome.CONFIRMED)} · skipped "
            f"{r.count(RunOutcome.SKIPPED)} · protected {r.count(RunOutcome.PROTECTED)} · "
            f"not opened {r.count(RunOutcome.FAILED)}"
            + (f" · {spa:.1f} s/account" if spa else "")
            + f" · today {r.confirmed_today}/{r.soft_daily_limit}")
        if r.over_soft_limit:
            self.pace.setText("You've reached today's soft limit. Instagram may temporarily "
                              "block unfollowing if you go much faster or further.")
            self.pace.show()


__all__ = ["RUN_INTRO", "RunModeWindow", "RunSummary", "start_of_local_day"]
