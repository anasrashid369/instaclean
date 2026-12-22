from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.services.import_service import ImportReport
from app.ui.pages.base import Page
from app.ui.widgets import Column, TablePanel, fmt_datetime, run_background, show_error

HELP = (
    "In Instagram: <i>Accounts Center → Your information and permissions → Download your "
    "information</i>. Choose <b>Followers and following</b> (or all data), format <b>JSON</b> "
    "(HTML also works). Then select the downloaded ZIP below — it is read in place, never "
    "uploaded or extracted. Re-importing a newer export updates your relationship snapshot."
)


class ImportPage(Page):
    title = "Import Data"
    subtitle = "Import Instagram's official data export (ZIP, extracted folder, JSON or HTML)."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        helptext = QLabel(HELP)
        helptext.setWordWrap(True)
        self.layout_.addWidget(helptext)

        row = QHBoxLayout()
        self.buttons = []
        for text, handler in (("Import ZIP archive…", self._pick_zip),
                              ("Import extracted folder…", self._pick_dir),
                              ("Import JSON / HTML files…", self._pick_files)):
            b = QPushButton(text)
            b.clicked.connect(handler)
            row.addWidget(b)
            self.buttons.append(b)
        self.buttons[0].setObjectName("primary")
        row.addStretch(1)
        self.layout_.addLayout(row)

        self.result_box = QGroupBox("Last result")
        self.result = QLabel("No import run in this session.")
        self.result.setWordWrap(True)
        QVBoxLayout(self.result_box).addWidget(self.result)
        self.layout_.addWidget(self.result_box)

        self.history = TablePanel([
            Column("When", lambda r: r.started_at, fmt_datetime, width=140),
            Column("Source", lambda r: r.source_name, width=220),
            Column("Type", lambda r: r.source_type, width=70),
            Column("Status", lambda r: r.status, width=70),
            Column("Following", lambda r: r.following, width=80),
            Column("Followers", lambda r: r.followers, width=80),
            Column("New", lambda r: r.new_accounts, width=60),
            Column("Duplicates", lambda r: r.duplicates_removed, width=80),
            Column("Invalid", lambda r: r.invalid_records, width=60),
            Column("Notes", lambda r: r.error or "; ".join(r.warnings),
                   tooltip=lambda r: r.error or "\n".join(r.warnings)),
        ], empty_text="No imports yet.", search_fields=lambda r: r.source_name)
        self.history.search.setPlaceholderText("Search source…")
        self.layout_.addWidget(QLabel("<b>Import history</b>"))
        self.layout_.addWidget(self.history, 1)

    def refresh(self) -> None:
        self.history.set_rows(self.ctx.queries.import_history())

    def _pick_zip(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Select Instagram export", "",
                                           "ZIP archives (*.zip)")
        if p:
            self.start([Path(p)])

    def _pick_dir(self) -> None:
        p = QFileDialog.getExistingDirectory(self, "Select extracted export folder")
        if p:
            self.start([Path(p)])

    def _pick_files(self) -> None:
        ps, _ = QFileDialog.getOpenFileNames(self, "Select followers/following files", "",
                                             "Export files (*.json *.html *.htm)")
        if ps:
            self.start([Path(p) for p in ps])

    def start(self, paths: list[Path]) -> None:
        for b in self.buttons:
            b.setEnabled(False)
        self.result.setText("Importing…")
        run_background(self, lambda: self.ctx.importer.import_paths(paths), self._done,
                       self._failed)

    def _done(self, report: ImportReport) -> None:
        for b in self.buttons:
            b.setEnabled(True)
        if report.ok:
            lines = [
                f"<b>Imported successfully.</b> Following: {report.following} · Followers: "
                f"{report.followers} · Not following back: {report.non_followers}",
                f"New accounts: {report.new_accounts} · Duplicates removed: "
                f"{report.duplicates_removed} · Invalid records: {report.invalid_records}",
            ]
            if report.pending_requests is not None:
                lines.append(f"Follow requests you sent that are still pending: "
                             f"{report.pending_requests} (see Pending Requests)")
            lines.append("<span style='color:#6b7280'>Note: Instagram's file can still list "
                         "accounts that were later deactivated or deleted, so Following may be "
                         "higher than the count on your profile.</span>")
            lines += [f"⚠ {w}" for w in report.warnings]
            self.result.setText("<br>".join(lines))
        else:
            self.result.setText(f"<b>Import failed:</b> {report.error}")
        self.win.data_changed()

    def _failed(self, exc: BaseException) -> None:
        for b in self.buttons:
            b.setEnabled(True)
        self.result.setText("Import failed unexpectedly.")
        show_error(self, "Import failed", exc)
        self.win.data_changed()
