from __future__ import annotations

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QPushButton

from app.core.errors import InstaCleanError
from app.services.export_service import write_csv
from app.services.pending_service import CANCELLED, PENDING, PendingRow
from app.ui.pages.base import Page
from app.ui.theme import T, icon
from app.ui.widgets import (
    Column,
    TablePanel,
    ask_save_csv,
    fmt_age,
    fmt_datetime,
    install_search_shortcut,
    watch_future,
)

_STATUS = {PENDING: "Pending", CANCELLED: "Marked cancelled"}


class PendingRequestsPage(Page):
    title = "Pending Requests"
    subtitle = ("Follow requests you sent to private accounts that have not accepted yet, newest "
                "first. Cancel a request on Instagram yourself, then mark it here.")

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.summary = QLabel()
        self.summary.setObjectName("meta")
        self.layout_.addWidget(self.summary)

        self.table = TablePanel([
            Column("Requested", lambda r: r.requested_at, fmt_datetime, width=150),
            Column("Waiting", lambda r: r.requested_at, fmt_age, width=110),
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=220),
            Column("Status", lambda r: r.status, lambda v: _STATUS.get(v, v), width=160,
                   tone=lambda r: "neutral" if r.status == CANCELLED else "none"),
            Column("Note", lambda r: "" if r.in_latest_export else
                   "No longer in your latest export (cancellation confirmed)"),
        ], filters=[
            ("Pending", lambda r: r.status == PENDING),
            ("Marked cancelled", lambda r: r.status == CANCELLED),
            ("All", None),
        ], empty_title="No pending requests",
            empty_text="No pending follow requests. Import an export that includes "
                      "'Followers and following' to see requests you sent.",
            on_export=self._export)
        self.table.activated.connect(lambda _row: self.open_selected())
        self.table.selection_changed.connect(self._update_buttons)
        self.layout_.addWidget(self.table, 1)
        self.table.count_noun = "requests"
        install_search_shortcut(self, self.table.search)

        self.open_btn = QPushButton("Open profile")
        self.open_btn.setIcon(icon("square-arrow-out-up-right", T.text_2))
        self.open_btn.setToolTip("Open the profile in the review browser (Ctrl+O)")
        self.open_btn.clicked.connect(self.open_selected)
        self.cancel_btn = QPushButton("Cancelled on Instagram && next")
        self.cancel_btn.setObjectName("primary")
        self.cancel_btn.setIcon(icon("check", T.on_accent))
        self.cancel_btn.setToolTip("You cancelled the request on Instagram: mark it and move on "
                                   "(Ctrl+Enter)")
        self.cancel_btn.clicked.connect(self.mark_cancelled_next)
        self.undo_btn = QPushButton("Undo mark")
        self.undo_btn.setIcon(icon("undo-2", T.text_2))
        self.undo_btn.clicked.connect(self.undo)
        self.auto_open = QCheckBox("Auto-open next profile")
        self.auto_open.setChecked(True)
        self.status_label = QLabel()
        self.status_label.setObjectName("muted")
        bar = QHBoxLayout()
        for w in (self.open_btn, self.cancel_btn, self.undo_btn, self.auto_open):
            bar.addWidget(w)
        bar.addStretch(1)
        bar.addWidget(self.status_label)
        self.layout_.addLayout(bar)

        for keys, fn in (("Ctrl+O", self.open_selected), ("Ctrl+Return", self.mark_cancelled_next),
                         ("Ctrl+Enter", self.mark_cancelled_next)):
            QShortcut(QKeySequence(keys), self, activated=fn)
        self._update_buttons()

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        self.table.set_rows(self.ctx.pending.list())
        self.refresh_summary_only()
        if not self.table.selected_rows():
            self.table.select_first()
        self._update_buttons()

    def _current(self) -> PendingRow | None:
        rows = self.table.selected_rows()
        return rows[0] if rows else None

    def _update_buttons(self) -> None:
        rows = self.table.selected_rows()
        self.open_btn.setEnabled(len(rows) == 1)
        self.cancel_btn.setEnabled(any(r.status == PENDING for r in rows))
        self.undo_btn.setEnabled(any(r.status == CANCELLED for r in rows))

    def _selected_view_row(self) -> int:
        idx = self.table.table.selectionModel().selectedRows()
        return min((i.row() for i in idx), default=0)

    # --------------------------------------------------------------- actions
    def open_selected(self) -> None:
        row = self._current()
        if row is None:
            return
        self.status_label.setText(f"Opening @{row.username}…")
        try:
            fut = self.win.browser().open_profile(row.username)
        except (InstaCleanError, ValueError) as exc:
            self.status_label.setText(f"Could not open: {exc}")
            return
        watch_future(self, fut, lambda _url: self._opened(row.username), self._open_failed)

    def _opened(self, username: str) -> None:
        self.status_label.setText(f"Showing @{username}")
        self.win.browser_page.mark_browser_running()

    def _open_failed(self, exc: BaseException) -> None:
        self.status_label.setText(f"Browser error: {exc}")

    def mark_cancelled_next(self) -> None:
        rows = [r for r in self.table.selected_rows() if r.status == PENDING]
        if not rows:
            return
        view_row = self._selected_view_row()
        n = self.ctx.pending.mark_cancelled(r.id for r in rows)
        self.table.set_rows(self.ctx.pending.list(), keep_selection=False)
        self.refresh_summary_only()
        visible = self.table.proxy.rowCount()
        if visible:
            # The marked row leaves the "Pending" view, so the same position is the next one.
            self.table.table.selectRow(min(view_row, visible - 1))
        self.status_label.setText(f"Marked {n} as cancelled.")
        self.win.notify(f"Marked {n} request{'s' if n != 1 else ''} as cancelled.", "positive",
                        ("Undo", lambda ids=[r.id for r in rows]: self._undo_ids(ids)))
        self._update_buttons()
        self.win.data_changed(skip=self)
        if self.auto_open.isChecked() and self.win.browser_page.browser_status.property(
                "running") and self._current() is not None:
            self.open_selected()

    def _undo_ids(self, ids: list[int]) -> None:
        self.ctx.pending.undo(ids)
        self.refresh()
        self.win.data_changed(skip=self)

    def undo(self) -> None:
        rows = [r for r in self.table.selected_rows() if r.status == CANCELLED]
        n = self.ctx.pending.undo(r.id for r in rows)
        self.refresh()
        self.status_label.setText(f"{n} back to pending.")

    def refresh_summary_only(self) -> None:
        pending, cancelled = self.ctx.pending.counts()
        self.summary.setText(
            f"{pending} pending · {cancelled} marked cancelled. Only you can cancel a request, on "
            "Instagram; InstaClean only keeps track.")

    def _export(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, "pending_requests.csv")
        if path:
            write_csv(path, ["requested_at", "username", "status", "cancelled_at"],
                      ([r.requested_at, r.username, r.status, r.cancelled_at]
                       for r in self.table.visible_rows()))
