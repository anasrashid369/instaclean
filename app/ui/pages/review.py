from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import RecommendationCategory, ReviewAction, label
from app.core.errors import InstaCleanError
from app.ui.pages.accounts import ACTIVITY, QUALITY, RECOMMENDATION, REVIEW, USERNAME, details_html
from app.ui.pages.base import Page
from app.ui.widgets import Column, TablePanel, confirm, show_error

MANUAL_NOTICE = (
    "<b>InstaClean never unfollows anyone.</b> Approving only adds an account to your "
    "to-do list. Open the profile, unfollow it yourself on Instagram, then confirm here."
)


def confirm_manual_unfollow(parent: QWidget, usernames: list[str]) -> bool:
    names = ", ".join("@" + u for u in usernames[:10]) + (" …" if len(usernames) > 10 else "")
    return confirm(
        parent, "Confirm manual unfollow",
        f"Confirm that you have ALREADY unfollowed {names} yourself on Instagram.\n\n"
        "InstaClean does not unfollow accounts; this only records it in your cleanup history.",
    )


class ReviewPage(Page):
    title = "Review Center"
    subtitle = "Decide on each recommendation. Protected accounts never appear here."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        notice = QLabel(MANUAL_NOTICE)
        notice.setObjectName("notice")
        notice.setWordWrap(True)
        self.layout_.addWidget(notice)
        self.tabs = QTabWidget()
        self.layout_.addWidget(self.tabs, 1)

        prio = Column("Priority", lambda r: r.priority, width=60)
        cats = [c for c in RecommendationCategory if c.value in (
            "non_follower", "potentially_inactive", "non_follower_and_inactive",
            "potentially_suspicious")]
        self.queue = TablePanel(
            [USERNAME, RECOMMENDATION, ACTIVITY, QUALITY, prio, REVIEW],
            filters=[("All categories", None)] +
                    [(label(c), (lambda r, v=c.value: r.category == v)) for c in cats],
            empty_text="The review queue is empty. Import data, or record observations to "
                       "generate recommendations.")
        self.queue_detail = QTextBrowser()
        qbtns = self._buttons([
            ("Approve", lambda: self._act(self.queue, ReviewAction.APPROVE), "primary"),
            ("Reject (keep)", lambda: self._act(self.queue, ReviewAction.REJECT), None),
            ("Skip for now", lambda: self._act(self.queue, ReviewAction.SKIP), None),
            ("Protect…", lambda: self._protect(self.queue), None),
            ("Open in browser", lambda: self._browse(self.queue), None),
        ])
        self.tabs.addTab(self._split(self.queue, self.queue_detail, qbtns), "Queue")

        self.approved = TablePanel(
            [USERNAME, RECOMMENDATION, ACTIVITY, QUALITY],
            empty_text="Nothing approved. Approved accounts wait here until you confirm you "
                       "unfollowed them manually.")
        self.approved_detail = QTextBrowser()
        abtns = self._buttons([
            ("Open in browser", lambda: self._browse(self.approved), None),
            ("I unfollowed manually — confirm", self._complete, "primary"),
            ("Cancel approval", lambda: self._act(self.approved, ReviewAction.RESET), None),
            ("Reject (keep)", lambda: self._act(self.approved, ReviewAction.REJECT), None),
        ])
        self.tabs.addTab(self._split(self.approved, self.approved_detail, abtns),
                         "Approved — awaiting manual unfollow")

        self.decided = TablePanel(
            [USERNAME, REVIEW, RECOMMENDATION, ACTIVITY],
            filters=[("Rejected & skipped", lambda r: r.review_state in ("rejected", "skipped")),
                     ("Rejected", lambda r: r.review_state == "rejected"),
                     ("Skipped", lambda r: r.review_state == "skipped")],
            empty_text="No decisions yet.")
        dbtns = self._buttons([
            ("Return to queue", lambda: self._act(self.decided, ReviewAction.RESET), None)])
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(self.decided, 1)
        lay.addLayout(dbtns)
        self.tabs.addTab(w, "Decided")

        self.queue.selection_changed.connect(
            lambda: self._detail(self.queue, self.queue_detail))
        self.approved.selection_changed.connect(
            lambda: self._detail(self.approved, self.approved_detail))

    @staticmethod
    def _buttons(spec) -> QHBoxLayout:  # type: ignore[no-untyped-def]
        row = QHBoxLayout()
        for text, fn, obj in spec:
            b = QPushButton(text)
            if obj:
                b.setObjectName(obj)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        return row

    @staticmethod
    def _split(panel: TablePanel, detail: QTextBrowser, buttons: QHBoxLayout) -> QWidget:
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(panel)
        split.addWidget(detail)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(split, 1)
        lay.addLayout(buttons)
        return w

    def _detail(self, panel: TablePanel, detail: QTextBrowser) -> None:
        sel = panel.selected_rows()
        detail.setHtml(details_html(sel[0]) if sel else "")

    def refresh(self) -> None:
        q = self.ctx.reviews.queue_account_ids()
        self.queue.set_rows(self.ctx.queries.accounts(q))
        self.approved.set_rows(self.ctx.queries.accounts(self.ctx.reviews.approved_account_ids()))
        self.decided.set_rows([r for r in self.ctx.queries.accounts()
                               if r.review_state in ("rejected", "skipped")])
        self.tabs.setTabText(0, f"Queue ({len(q)})")
        self.tabs.setTabText(1, f"Approved — awaiting manual unfollow "
                                f"({self.approved.model.rowCount()})")
        if not self.queue.selected_rows():
            self.queue.select_first()

    def _act(self, panel: TablePanel, action: ReviewAction) -> None:
        rows = panel.selected_rows()
        if not rows:
            return
        errors = []
        for r in rows:
            try:
                self.ctx.reviews.apply(r.id, action)
            except InstaCleanError as exc:
                errors.append(f"@{r.username}: {exc}")
        if errors:
            show_error(self, "Some actions were refused", "\n".join(errors))
        self.win.data_changed()
        panel.select_first()

    def _protect(self, panel: TablePanel) -> None:
        rows = panel.selected_rows()
        if not rows:
            return
        reason, ok = QInputDialog.getText(self, "Protect account",
                                          "Reason (optional):", text="Protected during review")
        if not ok:
            return
        for r in rows:
            self.ctx.reviews.apply(r.id, ReviewAction.PROTECT, protect_reason=reason or None)
        self.win.data_changed()

    def _complete(self) -> None:
        rows = self.approved.selected_rows()
        if not rows or not confirm_manual_unfollow(self, [r.username for r in rows]):
            return
        errors = []
        for r in rows:
            try:
                self.ctx.reviews.apply(r.id, ReviewAction.COMPLETE, confirm_manual_unfollow=True)
            except InstaCleanError as exc:
                errors.append(f"@{r.username}: {exc}")
        if errors:
            show_error(self, "Some confirmations were refused", "\n".join(errors))
        self.win.data_changed()

    def _browse(self, panel: TablePanel) -> None:
        rows = panel.selected_rows()
        if rows:
            self.win.go("browser")
            self.win.browser_page.focus_account(rows[0].id)
