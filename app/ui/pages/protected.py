from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QPushButton,
)

from app.core.normalize import normalize_username
from app.services.whitelist_service import ProtectedEntry
from app.ui.pages.base import Page
from app.ui.theme import T, icon
from app.ui.widgets import (
    Column,
    MenuItem,
    TablePanel,
    ask_save_csv,
    confirm,
    fmt_date,
    install_search_shortcut,
    show_error,
)


class ProtectedPage(Page):
    title = "Protected Accounts"
    subtitle = ("Your permanent whitelist. Protected accounts never enter the review queue, "
                "whatever the rules say.")

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        paste = QPushButton("Paste list…")
        paste.setIcon(icon("copy", T.text_2))
        paste.setToolTip("Paste usernames, one per line (optionally username,reason,note)")
        paste.clicked.connect(self._bulk_paste)
        imp = QPushButton("Import file…")
        imp.setIcon(icon("file-archive", T.text_2))
        imp.setToolTip("Import a .txt or .csv list of usernames")
        imp.clicked.connect(self._bulk_file)
        self.add_header_action(paste)
        self.add_header_action(imp)

        form = QHBoxLayout()
        form.setSpacing(T.s2)
        self.username = QLineEdit(placeholderText="username, @handle or profile URL")
        self.reason = QLineEdit(placeholderText="Reason (e.g. family, close friend)")
        self.note = QLineEdit(placeholderText="Note (optional)")
        self.add_btn = QPushButton("Protect")
        self.add_btn.setObjectName("primary")
        self.add_btn.setIcon(icon("shield-check", T.on_accent))
        self.add_btn.setToolTip("Add to the whitelist (Enter)")
        self.add_btn.setEnabled(False)
        self.add_btn.clicked.connect(self._add)
        self.username.textChanged.connect(
            lambda t: self.add_btn.setEnabled(bool(t.strip())))
        for field in (self.username, self.reason, self.note):
            field.returnPressed.connect(self._add)
        for w, s in ((self.username, 3), (self.reason, 2), (self.note, 2), (self.add_btn, 0)):
            form.addWidget(w, s)
        self.layout_.addLayout(form)

        self.panel = TablePanel([
            Column("Username", lambda r: r.username, lambda v: f"@{v}", width=200),
            Column("Reason", lambda r: r.reason, width=200),
            Column("Note", lambda r: r.note, width=240),
            Column("Added", lambda r: r.created_at, fmt_date, width=110),
            Column("In imported data", lambda r: r.known_account,
                   lambda v: "Yes" if v else "Not yet", width=130,
                   tone=lambda r: "positive" if r.known_account else "none",
                   header_tip="Protection also works for usernames you haven't imported yet"),
        ], empty_title="No protected accounts",
            empty_text="Add a username above, or paste or import a list. Protected accounts "
                       "are never recommended for cleanup.",
            on_export=self._export,
            search_fields=lambda r: f"{r.username} {r.reason or ''} {r.note or ''}")
        self.panel.search.setPlaceholderText("Search username, reason or note…")
        self.panel.count_noun = "protected"
        self.panel.menu_provider = self._menu
        self.panel.activated.connect(lambda _r: self._edit())
        self.layout_.addWidget(self.panel, 1)

        row = QHBoxLayout()
        self.edit_btn = QPushButton("Edit reason && note…")
        self.edit_btn.setToolTip("Edit the selected entry (double-click a row)")
        self.edit_btn.clicked.connect(self._edit)
        self.remove_btn = QPushButton("Remove protection…")
        self.remove_btn.setObjectName("danger")
        self.remove_btn.setIcon(icon("trash-2", T.danger))
        self.remove_btn.setToolTip("Remove the selected accounts from the whitelist (Delete)")
        self.remove_btn.clicked.connect(self._remove)
        row.addWidget(self.edit_btn)
        row.addWidget(self.remove_btn)
        row.addStretch(1)
        self.layout_.addLayout(row)
        self.panel.selection_changed.connect(self._sync_buttons)
        QShortcut(QKeySequence.StandardKey.Delete, self.panel.table, activated=self._remove)
        install_search_shortcut(self, self.panel.search)
        self._sync_buttons()

    def refresh(self) -> None:
        self.panel.set_rows(self.ctx.whitelist.list())
        self._sync_buttons()

    def _sync_buttons(self) -> None:
        n = len(self.panel.selected_rows())
        self.edit_btn.setEnabled(n == 1)
        self.remove_btn.setEnabled(n > 0)
        self.remove_btn.setText(f"Remove protection ({n})…" if n > 1 else "Remove protection…")

    def _menu(self, rows: list[ProtectedEntry]) -> list[MenuItem]:
        names = [f"@{r.username}" for r in rows]
        return [
            ("Edit reason && note…", None, self._edit, len(rows) == 1),
            ("Copy username" + ("s" if len(rows) > 1 else ""), "copy",
             lambda: QGuiApplication.clipboard().setText("\n".join(names)), True),
            None,
            (f"Remove protection ({len(rows)})…" if len(rows) > 1 else "Remove protection…",
             "trash-2", self._remove, True),
        ]

    def _add(self) -> None:
        if not self.username.text().strip():
            return
        try:
            self.ctx.whitelist.add(self.username.text(), self.reason.text() or None,
                                   self.note.text() or None)
        except ValueError as exc:
            show_error(self, "Invalid username", exc)
            return
        name = normalize_username(self.username.text())
        self.username.clear()
        self.note.clear()
        self.username.setFocus()
        self.win.data_changed()
        self.win.notify(f"Protected @{name}")

    def _remove(self) -> None:
        rows: list[ProtectedEntry] = self.panel.selected_rows()
        if not rows:
            return
        what = f"@{rows[0].username}" if len(rows) == 1 else f"{len(rows)} accounts"
        if not confirm(self, "Remove protection",
                       f"Remove protection from {what}? They may then appear in cleanup "
                       "recommendations again."):
            return
        for r in rows:
            self.ctx.whitelist.remove(r.username)
        self.win.data_changed()

        def undo() -> None:
            for r in rows:
                self.ctx.whitelist.add(r.username, r.reason, r.note)
            self.win.data_changed()
            self.win.notify(f"Protection restored for {what}", "info")

        self.win.notify(f"Removed protection from {what}", "neutral", ("Undo", undo))

    def _edit(self) -> None:
        rows: list[ProtectedEntry] = self.panel.selected_rows()
        if len(rows) != 1:
            return
        r = rows[0]
        reason, ok = QInputDialog.getText(self, "Edit protected account",
                                          f"Reason for @{r.username}:", text=r.reason or "")
        if not ok:
            return
        note, ok = QInputDialog.getText(self, "Edit protected account",
                                        f"Note for @{r.username}:", text=r.note or "")
        if not ok:
            return
        # The service ignores None, so pass "" to clear a field the user emptied.
        self.ctx.whitelist.add(r.username, reason, note)
        self.win.data_changed()
        self.win.notify(f"Updated @{r.username}", "info")

    def _report(self, res) -> None:  # type: ignore[no-untyped-def]
        msg = f"Added {res.added:,}, updated {res.updated:,}."
        if res.invalid:
            msg += f" Skipped {len(res.invalid):,} invalid: " + ", ".join(res.invalid[:5])
            if len(res.invalid) > 5:
                msg += "…"
        self.win.data_changed()
        self.win.notify(msg, "warning" if res.invalid else "positive")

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
            self.win.notify(f"Exported {n:,} protected accounts to {path.name}", "info")
