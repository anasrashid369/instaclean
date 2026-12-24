from __future__ import annotations

from PySide6.QtWidgets import QLabel

from app.services.changes_service import ChangeRow, ChangeSet, ListChange
from app.services.export_service import write_csv
from app.ui.pages.base import Page
from app.ui.widgets import Column, TablePanel, ask_save_csv, fmt_datetime

CHANGE_LABELS = {
    "new_follower": "Started following you",
    "lost_follower": "No longer follows you",
    "you_followed": "You followed",
    "you_unfollowed": "You unfollowed",
}


CHANGE_TONE = {"new_follower": "positive", "lost_follower": "warning",
               "you_followed": "info", "you_unfollowed": "neutral"}


def _describe(lc: ListChange, noun: str) -> str:
    if lc.after is None:
        return f"{noun}: no import yet."
    if lc.before is None:
        return (f"{noun}: only one import so far ({fmt_datetime(lc.after.started_at)}). Import a "
                "newer download to see what changed.")
    return (f"{noun}: {fmt_datetime(lc.before.started_at)} → {fmt_datetime(lc.after.started_at)}"
            f" · +{len(lc.added)} / −{len(lc.removed)}")


class ChangesPage(Page):
    title = "Changes"
    subtitle = ("What changed between your two most recent imports (in the order you imported "
                "them). Request a new data download every week or two to keep this current.")

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.info = QLabel()
        self.info.setObjectName("meta")
        self.info.setWordWrap(True)
        self.layout_.addWidget(self.info)
        self._unfollowed_by_you: set[str] = set()
        self.table = TablePanel([
            Column("Change", lambda r: r.change, lambda v: CHANGE_LABELS.get(v, v), width=210,
                   tone=lambda r: CHANGE_TONE.get(r.change, "none")),
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=230),
            Column("Seen in import of", lambda r: r.after, fmt_datetime, width=150),
            Column("Note", self._note),
        ], filters=[("All changes", None)] + [
            (label, (lambda r, k=key: r.change == k)) for key, label in CHANGE_LABELS.items()],
            empty_title="No changes yet",
            empty_text="No changes to show yet. Changes appear after your second import.",
            on_export=self._export)
        self.layout_.addWidget(self.table, 1)
        self.table.count_noun = "changes"

    def _note(self, r: ChangeRow) -> str:
        if r.change == "lost_follower":
            return "They unfollowed you, or their account was deactivated or deleted"
        if r.change == "you_unfollowed":
            return ("Recorded in Cleanup History" if r.username in self._unfollowed_by_you
                    else "You unfollowed them, or their account was deactivated or deleted")
        return ""

    def refresh(self) -> None:
        cs: ChangeSet = self.ctx.changes.latest()
        self._unfollowed_by_you = {h.username for h in self.ctx.reviews.cleanup_history()}
        self.info.setText(_describe(cs.followers, "Followers") + "<br>"
                          + _describe(cs.following, "Following"))
        rows = cs.rows()
        rows.sort(key=lambda r: (list(CHANGE_LABELS).index(r.change), r.username))
        self.table.set_rows(rows, keep_selection=False)

    def _export(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, "changes.csv")
        if path:
            write_csv(path, ["change", "username", "import_date", "note"],
                      ([CHANGE_LABELS[r.change], r.username, r.after, self._note(r)]
                       for r in self.table.visible_rows()))
