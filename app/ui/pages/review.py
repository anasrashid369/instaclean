from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import RecommendationCategory, ReviewAction, label
from app.core.errors import InstaCleanError
from app.ui.account_detail import AccountDetail
from app.ui.pages.accounts import (
    ACTIVITY,
    FOLLOWS_BACK,
    QUALITY,
    RECOMMENDATION,
    REVIEW,
    USERNAME,
    account_menu,
)
from app.ui.pages.base import Page
from app.ui.theme import T, icon
from app.ui.widgets import Column, TablePanel, confirm, install_search_shortcut, show_error

MANUAL_NOTICE = (
    "<b>InstaClean never unfollows anyone.</b> Approving adds an account to your to-do list. "
    "You unfollow it yourself on Instagram, then confirm it here."
)

_DONE = {ReviewAction.APPROVE: "Approved", ReviewAction.REJECT: "Kept",
         ReviewAction.SKIP: "Skipped", ReviewAction.RESET: "Returned to the queue:"}


def confirm_manual_unfollow(parent: QWidget, usernames: list[str]) -> bool:
    names = ", ".join("@" + u for u in usernames[:10]) + (" …" if len(usernames) > 10 else "")
    return confirm(
        parent, "Confirm manual unfollow",
        f"Confirm that you have ALREADY unfollowed {names} yourself on Instagram.\n\n"
        "InstaClean does not unfollow accounts; this only records it in your cleanup history.",
    )


def _action_bar(spec: list[tuple[str, str | None, Callable[[], None], str | None, str]]
                ) -> tuple[QHBoxLayout, dict[str, QPushButton]]:
    """(text, icon, handler, objectName, shortcut-hint) → a row of buttons."""
    row = QHBoxLayout()
    row.setSpacing(T.s2)
    buttons: dict[str, QPushButton] = {}
    for text, icon_name, fn, obj, keys in spec:
        b = QPushButton(text)
        if icon_name:
            b.setIcon(icon(icon_name, T.on_accent if obj == "primary" else T.text_2))
        if obj:
            b.setObjectName(obj)
        if keys:
            b.setToolTip(f"{text}  ({keys})")
        b.clicked.connect(fn)
        row.addWidget(b)
        buttons[text] = b
    row.addStretch(1)
    return row, buttons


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
        self.tabs.setDocumentMode(True)
        self.layout_.addWidget(self.tabs, 1)

        prio = Column("Priority", lambda r: r.priority, width=80, align_right=True,
                      header_tip="Higher = stronger case for cleanup (deterministic rules)")
        cats = [c for c in RecommendationCategory if c.value in (
            "non_follower", "potentially_inactive", "non_follower_and_inactive",
            "potentially_suspicious")]
        self.queue = TablePanel(
            [USERNAME, RECOMMENDATION, ACTIVITY, FOLLOWS_BACK, QUALITY, prio],
            filters=[("All categories", None)] +
                    [(label(c), (lambda r, v=c.value: r.category == v)) for c in cats],
            empty_title="No accounts awaiting review",
            empty_text="Nothing in the queue right now. New recommendations appear after an "
                       "import or when you record observations.")
        self.queue_detail = AccountDetail(self.ctx)
        qbar, self.queue_buttons = _action_bar([
            ("Approve", "check", lambda: self._act(self.queue, ReviewAction.APPROVE), "primary",
             "A"),
            ("Keep", "x", lambda: self._act(self.queue, ReviewAction.REJECT), None, "K"),
            ("Skip", "chevron-right", lambda: self._act(self.queue, ReviewAction.SKIP), None, "S"),
            ("Protect…", "shield-check", lambda: self._protect(self.queue), None, "P"),
            ("Review profile", "globe", lambda: self._browse(self.queue), None, "O"),
        ])
        self.tabs.addTab(self._split(self.queue, self.queue_detail, qbar), "Queue")

        self.approved = TablePanel(
            [USERNAME, RECOMMENDATION, ACTIVITY, QUALITY],
            empty_title="Nothing approved",
            empty_text="Approved accounts wait here until you confirm you unfollowed them "
                       "yourself on Instagram.")
        self.approved_detail = AccountDetail(self.ctx)
        abar, approved_buttons = _action_bar([
            ("I unfollowed them on Instagram…", "circle-check", self._complete, "primary", ""),
            ("Review profile", "globe", lambda: self._browse(self.approved), None, ""),
            ("Cancel approval", "undo-2", lambda: self._act(self.approved, ReviewAction.RESET),
             None, ""),
            ("Keep", "x", lambda: self._act(self.approved, ReviewAction.REJECT), None, ""),
        ])
        self.tabs.addTab(self._split(self.approved, self.approved_detail, abar),
                         "Approved · to unfollow")

        self.decided = TablePanel(
            [USERNAME, REVIEW, RECOMMENDATION, ACTIVITY],
            filters=[("Kept & skipped", lambda r: r.review_state in ("rejected", "skipped")),
                     ("Kept", lambda r: r.review_state == "rejected"),
                     ("Skipped", lambda r: r.review_state == "skipped")],
            empty_title="No decisions yet",
            empty_text="Accounts you keep or skip are listed here, so you can revisit them.")
        dbar, decided_buttons = _action_bar([("Return to queue", "undo-2",
                                lambda: self._act(self.decided, ReviewAction.RESET), None, "")])
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, T.s3, 0, 0)
        lay.addWidget(self.decided, 1)
        lay.addLayout(dbar)
        self.tabs.addTab(w, "Decided")

        for panel in (self.queue, self.approved, self.decided):
            panel.menu_provider = lambda rows: account_menu(self, rows)
        self.queue.selection_changed.connect(
            lambda: self.queue_detail.show_row(self._first(self.queue)))
        self.approved.selection_changed.connect(
            lambda: self.approved_detail.show_row(self._first(self.approved)))
        # Action buttons act on the selection, so they are disabled without one.
        self._bars = ((self.queue, self.queue_buttons), (self.approved, approved_buttons),
                      (self.decided, decided_buttons))
        for panel, buttons in self._bars:
            panel.selection_changed.connect(
                lambda p=panel, b=buttons: self._sync_buttons(p, b))
            self._sync_buttons(panel, buttons)
        install_search_shortcut(self, self.queue.search)
        # Single-key shortcuts act on the queue only while its tab is showing.
        for key, fn in (("A", lambda: self._act(self.queue, ReviewAction.APPROVE)),
                        ("K", lambda: self._act(self.queue, ReviewAction.REJECT)),
                        ("S", lambda: self._act(self.queue, ReviewAction.SKIP)),
                        ("P", lambda: self._protect(self.queue)),
                        ("O", lambda: self._browse(self.queue))):
            sc = QShortcut(QKeySequence(key), self.queue.table)
            sc.setContext(Qt.ShortcutContext.WidgetShortcut)
            sc.activated.connect(fn)

    @staticmethod
    def _first(panel: TablePanel):  # type: ignore[no-untyped-def]
        rows = panel.selected_rows()
        return rows[0] if rows else None

    @staticmethod
    def _split(panel: TablePanel, detail: AccountDetail, bar: QHBoxLayout) -> QWidget:
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(panel)
        split.addWidget(detail)
        split.setStretchFactor(0, 1)
        split.setSizes([860, 400])
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, T.s3, 0, 0)
        lay.setSpacing(T.s3)
        lay.addWidget(split, 1)
        lay.addLayout(bar)
        return w

    def refresh(self) -> None:
        q = self.ctx.reviews.queue_account_ids()
        self.queue.set_rows(self.ctx.queries.accounts(q))
        self.approved.set_rows(self.ctx.queries.accounts(self.ctx.reviews.approved_account_ids()))
        self.decided.set_rows([r for r in self.ctx.queries.accounts()
                               if r.review_state in ("rejected", "skipped")])
        self.tabs.setTabText(0, f"Queue · {len(q):,}")
        self.tabs.setTabText(1, f"Approved · to unfollow · {self.approved.model.rowCount():,}")
        if not self.queue.selected_rows():
            self.queue.select_first()
        self.queue_detail.show_row(self._first(self.queue))
        self.approved_detail.show_row(self._first(self.approved))
        for panel, buttons in self._bars:
            self._sync_buttons(panel, buttons)

    @staticmethod
    def _sync_buttons(panel: TablePanel, buttons: dict[str, QPushButton]) -> None:
        has = bool(panel.selected_rows())
        for b in buttons.values():
            b.setEnabled(has)

    # ---------------------------------------------------------------- actions
    def _act(self, panel: TablePanel, action: ReviewAction) -> None:
        rows = panel.selected_rows()
        if not rows:
            return
        view_row = min((i.row() for i in panel.table.selectionModel().selectedRows()), default=0)
        errors, done = [], []
        for r in rows:
            try:
                self.ctx.reviews.apply(r.id, action)
                done.append(r)
            except InstaCleanError as exc:
                errors.append(f"@{r.username}: {exc}")
        if errors:
            show_error(self, "Some actions were refused", "\n".join(errors))
        self.win.data_changed()
        # keep the reviewer's place: the next row moves up into the same position
        n = panel.proxy.rowCount()
        if n:
            panel.table.selectRow(min(view_row, n - 1))
        if done:
            self._feedback(action, done)

    def _feedback(self, action: ReviewAction, rows: list) -> None:  # type: ignore[type-arg]
        who = f"@{rows[0].username}" if len(rows) == 1 else f"{len(rows)} accounts"
        verb = _DONE.get(action, action.value)
        tail = " Unfollow it yourself on Instagram, then confirm." \
            if action is ReviewAction.APPROVE else ""
        undoable = [r for r in rows if r.review_state == "pending"] \
            if action is not ReviewAction.RESET else []

        def undo() -> None:
            for r in undoable:
                with suppress(InstaCleanError):
                    self.ctx.reviews.apply(r.id, ReviewAction.RESET, note="undo")
            self.win.data_changed()
            self.win.notify("Undone: back in the queue.", "info")

        self.win.notify(f"{verb} {who}.{tail}", "positive",
                        ("Undo", undo) if undoable else None)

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
        who = f"@{rows[0].username}" if len(rows) == 1 else f"{len(rows)} accounts"
        self.win.notify(f"Protected {who}. It won't be recommended again.")

    def _complete(self) -> None:
        rows = self.approved.selected_rows()
        if not rows or not confirm_manual_unfollow(self, [r.username for r in rows]):
            return
        errors, done = [], 0
        for r in rows:
            try:
                self.ctx.reviews.apply(r.id, ReviewAction.COMPLETE, confirm_manual_unfollow=True)
                done += 1
            except InstaCleanError as exc:
                errors.append(f"@{r.username}: {exc}")
        if errors:
            show_error(self, "Some confirmations were refused", "\n".join(errors))
        self.win.data_changed()
        if done:
            self.win.notify(f"Recorded {done} manual unfollow{'s' if done > 1 else ''} in "
                            "Cleanup History.")

    def _browse(self, panel: TablePanel) -> None:
        rows = panel.selected_rows()
        if rows:
            self.win.open_in_browser_review(rows[0].id)
