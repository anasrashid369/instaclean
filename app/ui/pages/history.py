from __future__ import annotations

from PySide6.QtWidgets import QTabWidget

from app.core.enums import label
from app.services.export_service import write_csv
from app.ui.pages.base import Page
from app.ui.widgets import Column, TablePanel, ask_save_csv, fmt_datetime


class HistoryPage(Page):
    title = "Cleanup History"
    subtitle = "Accounts you confirmed you unfollowed manually, plus the full review log."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        tabs = QTabWidget()
        self.cleanups = TablePanel([
            Column("Completed", lambda r: r.completed_at, fmt_datetime, width=140),
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=200),
            Column("Reason category", lambda r: r.category, label, width=170),
            Column("Approved", lambda r: r.approved_at, fmt_datetime, width=140),
            Column("Note", lambda r: r.note, width=160),
            Column("Why it was recommended", lambda r: " · ".join(
                x.strip(" •") for x in r.reasons[:3]),
                tooltip=lambda r: "\n".join(r.reasons)),
        ], empty_title="No cleanups yet",
            empty_text="No cleanups recorded yet. Approve accounts in the Review Center, "
                      "unfollow them manually, then confirm.", on_export=self._export_cleanups)
        self.log = TablePanel([
            Column("When", lambda r: r.created_at, fmt_datetime, width=140),
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=200),
            Column("Action", lambda r: r.action, lambda v: v.capitalize(), width=110,
                   tone=lambda r: {"complete": "positive", "approve": "info",
                                   "protect": "info"}.get(r.action, "neutral")),
            Column("From", lambda r: r.previous_state, label, width=170),
            Column("To", lambda r: r.new_state, label, width=170),
            Column("Category", lambda r: r.category, label, width=150),
            Column("Note", lambda r: r.note),
        ], filters=[("All actions", None)] + [(a.capitalize(), (lambda r, v=a: r.action == v))
                                              for a in ("approve", "reject", "skip", "protect",
                                                        "complete", "reset")],
            empty_title="No review actions yet",
            empty_text="Approve, keep, skip and protect decisions are logged here.",
            on_export=self._export_log)
        tabs.addTab(self.cleanups, "Cleanup history")
        tabs.addTab(self.log, "Review log")
        self.layout_.addWidget(tabs, 1)

    def refresh(self) -> None:
        self.cleanups.set_rows(self.ctx.reviews.cleanup_history())
        self.log.set_rows(self.ctx.reviews.review_history())

    def _export_cleanups(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, "cleanup_history.csv")
        if path:
            write_csv(path, ["completed_at", "username", "category", "approved_at", "note",
                             "reasons"],
                      ([r.completed_at, r.username, r.category, r.approved_at, r.note, r.reasons]
                       for r in self.cleanups.visible_rows()))

    def _export_log(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, "review_log.csv")
        if path:
            write_csv(path, ["created_at", "username", "action", "from", "to", "category",
                             "note"],
                      ([r.created_at, r.username, r.action, r.previous_state, r.new_state,
                        r.category, r.note] for r in self.log.visible_rows()))
