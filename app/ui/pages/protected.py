from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QPushButton,
)

from app.ui.pages.base import Page
from app.ui.widgets import Column, TablePanel, ask_save_csv, confirm, fmt_date, show_error


class ProtectedPage(Page):
    title = "Protected Accounts"
    subtitle = ("Your permanent whitelist. Protection overrides every recommendation rule — "
                "protected accounts can never enter the review queue.")

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        form = QHBoxLayout()
        self.username = QLineEdit(placeholderText="username, @handle or profile URL")
        self.reason = QLineEdit(placeholderText="Reason (e.g. family, close friend)")
        self.note = QLineEdit(placeholderText="Note (optional)")
        add = QPushButton("Protect")
        add.setObjectName("primary")
        add.clicked.connect(self._add)
        self.username.returnPressed.connect(self._add)
        for w, s in ((self.username, 2), (self.reason, 2), (self.note, 2), (add, 0)):
            form.addWidget(w, s)
        self.layout_.addLayout(form)

        self.panel = TablePanel([
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=200),
            Column("Reason", lambda r: r.reason, width=200),
            Column("Note", lambda r: r.note, width=220),
            Column("Added", lambda r: r.created_at, fmt_date, width=100),
            Column("In imported data", lambda r: r.known_account, width=110),
        ], empty_text="No protected accounts yet. Add usernames above or bulk-import a list.",
            on_export=self._export,
            search_fields=lambda r: f"{r.username} {r.reason or ''} {r.note or ''}")
        self.panel.search.setPlaceholderText("Search username, reason or note…")
        self.layout_.addWidget(self.panel, 1)

        row = QHBoxLayout()
        for text, fn in (("Remove selected", self._remove), ("Edit reason…", self._edit),
                         ("Bulk import file…", self._bulk_file), ("Paste list…", self._bulk_paste)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        self.layout_.addLayout(row)

    def refresh(self) -> None:
        self.panel.set_rows(self.ctx.whitelist.list())

    def _add(self) -> None:
        try:
            self.ctx.whitelist.add(self.username.text(), self.reason.text() or None,
                                   self.note.text() or None)
        except ValueError as exc:
            show_error(self, "Invalid username", exc)
            return
        self.username.clear()
        self.note.clear()
        self.win.data_changed()

    def _remove(self) -> None:
        rows = self.panel.selected_rows()
        if rows and confirm(self, "Remove protection",
                            f"Remove protection from {len(rows)} account(s)? They may then "
                            "appear in cleanup recommendations."):
            for r in rows:
                self.ctx.whitelist.remove(r.username)
            self.win.data_changed()

    def _edit(self) -> None:
        rows = self.panel.selected_rows()
        if not rows:
            return
        reason, ok = QInputDialog.getText(self, "Edit reason", f"Reason for @{rows[0].username}:",
                                          text=rows[0].reason or "")
        if ok:
            self.ctx.whitelist.add(rows[0].username, reason)
            self.win.data_changed()

    def _report(self, res) -> None:  # type: ignore[no-untyped-def]
        msg = f"Added {res.added}, updated {res.updated}."
        if res.invalid:
            msg += f" Skipped {len(res.invalid)} invalid: " + ", ".join(res.invalid[:10])
        self.win.status(msg)
        self.win.data_changed()

    def _bulk_file(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Import protected list", "",
                                           "Text or CSV (*.txt *.csv)")
        if p:
            try:
                self._report(self.ctx.whitelist.bulk_import_file(Path(p)))
            except (OSError, ValueError, UnicodeDecodeError) as exc:
                show_error(self, "Import failed", exc)

    def _bulk_paste(self) -> None:
        text, ok = QInputDialog.getMultiLineText(
            self, "Paste usernames", "One per line (optionally: username,reason,note):")
        if ok and text.strip():
            self._report(self.ctx.whitelist.bulk_import_text(text))

    def _export(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, "protected_accounts.csv")
        if path:
            n = self.ctx.whitelist.export_csv(path)
            self.win.status(f"Exported {n} protected accounts to {path.name}")
