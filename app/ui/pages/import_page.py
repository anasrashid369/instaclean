from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
)

from app.services.import_service import ImportReport
from app.ui.pages.base import Page
from app.ui.theme import TONES, T, icon
from app.ui.widgets import Column, TablePanel, fmt_datetime, run_background, show_error

STEPS = (
    "In Instagram, open <b>Accounts Center → Your information and permissions → Download your "
    "information</b>.",
    "Choose <b>Followers and following</b>, format <b>JSON</b> (HTML also works), date range "
    "<b>All time</b>.",
    "When Instagram's email arrives, download the ZIP and select it below. It is read in place: "
    "never uploaded, never extracted.",
)


class ImportPage(Page):
    title = "Import Data"
    subtitle = "Import Instagram's official data export. Re-import a newer one at any time."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        steps = QFrame()
        steps.setObjectName("panel")
        sl = QVBoxLayout(steps)
        sl.setContentsMargins(T.s4, T.s3, T.s4, T.s4)
        sl.setSpacing(6)
        head = QLabel("Get your data")
        head.setObjectName("cardTitle")
        sl.addWidget(head)
        for i, text in enumerate(STEPS, 1):
            row = QHBoxLayout()
            num = QLabel(str(i))
            num.setObjectName("kbd")
            num.setFixedWidth(22)
            num.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setObjectName("muted")
            row.addWidget(num, 0, Qt.AlignmentFlag.AlignTop)
            row.addWidget(lbl, 1)
            sl.addLayout(row)
        btns = QHBoxLayout()
        btns.setSpacing(T.s2)
        self.buttons = []
        for text, icon_name, handler in (("Import ZIP archive…", "file-archive", self._pick_zip),
                                         ("Extracted folder…", "folder-open", self._pick_dir),
                                         ("JSON / HTML files…", "download", self._pick_files)):
            b = QPushButton(text)
            b.clicked.connect(handler)
            btns.addWidget(b)
            self.buttons.append(b)
            b.setIcon(icon(icon_name, T.on_accent if not self.buttons[:-1] else T.text_2))
        self.buttons[0].setObjectName("primary")
        btns.addStretch(1)
        sl.addSpacing(T.s2)
        sl.addLayout(btns)
        self.layout_.addWidget(steps)

        self.result_box = QFrame()
        self.result_box.setObjectName("panel")
        rl = QHBoxLayout(self.result_box)
        rl.setContentsMargins(T.s4, T.s3, T.s4, T.s3)
        self.result_icon = QLabel()
        rl.addWidget(self.result_icon, 0, Qt.AlignmentFlag.AlignTop)
        col = QVBoxLayout()
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setTextFormat(Qt.TextFormat.RichText)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # indeterminate while the import runs
        self.progress.setFixedHeight(4)
        self.progress.hide()
        col.addWidget(self.result)
        col.addWidget(self.progress)
        rl.addLayout(col, 1)
        self.result_box.hide()
        self.layout_.addWidget(self.result_box)

        status_tone = {"success": "positive", "failed": "danger", "running": "info"}
        self.history = TablePanel([
            Column("When", lambda r: r.started_at, fmt_datetime, width=140),
            Column("Source", lambda r: r.source_name, width=230),
            Column("Status", lambda r: r.status, lambda v: v.capitalize(), width=110,
                   tone=lambda r: status_tone.get(r.status, "none")),
            Column("Following", lambda r: r.following, lambda v: f"{v:,}", width=90,
                   align_right=True),
            Column("Followers", lambda r: r.followers, lambda v: f"{v:,}", width=90,
                   align_right=True),
            Column("New", lambda r: r.new_accounts, lambda v: f"{v:,}", width=70,
                   align_right=True, header_tip="Accounts seen for the first time"),
            Column("Duplicates", lambda r: r.duplicates_removed, width=90, align_right=True),
            Column("Invalid", lambda r: r.invalid_records, width=70, align_right=True,
                   header_tip="Records without a valid username"),
            Column("Notes", lambda r: r.error or "; ".join(r.warnings),
                   tooltip=lambda r: r.error or "\n".join(r.warnings)),
        ], empty_title="No imports yet", empty_text="Your import history appears here.",
            search_fields=lambda r: r.source_name)
        self.history.count_noun = "imports"
        self.history.search.setPlaceholderText("Search source…")
        hist = QLabel("Import history")
        hist.setObjectName("cardTitle")
        self.layout_.addWidget(hist)
        self.layout_.addWidget(self.history, 1)

    def _show_result(self, tone: str, html_text: str, busy: bool = False) -> None:
        name = {"positive": "circle-check", "danger": "triangle-alert",
                "warning": "triangle-alert"}.get(tone, "info")
        self.result_icon.setPixmap(icon(name, TONES[tone], 18).pixmap(18, 18))
        self.result.setText(html_text)
        self.progress.setVisible(busy)
        self.result_box.show()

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
        self._show_result("info", "Importing… reading the export on this computer.", busy=True)
        run_background(self, lambda: self.ctx.importer.import_paths(paths), self._done,
                       self._failed)

    def _done(self, report: ImportReport) -> None:
        for b in self.buttons:
            b.setEnabled(True)
        if report.ok:
            lines = [
                f"<b>Imported successfully.</b> Following {report.following:,} · Followers "
                f"{report.followers:,} · Not following back {report.non_followers:,}",
                f"<span style='color:{T.text_2}'>New accounts {report.new_accounts:,} · "
                f"duplicates removed {report.duplicates_removed:,} · invalid records "
                f"{report.invalid_records:,}</span>",
            ]
            if report.pending_requests is not None:
                lines.append(f"<span style='color:{T.text_2}'>Follow requests you sent that "
                             f"are still pending: {report.pending_requests:,} (Pending "
                             "Requests)</span>")
            lines.append(f"<span style='color:{T.muted}'>Instagram's file can still list "
                         "accounts that were later deactivated, so Following may be higher "
                         "than the count on your profile.</span>")
            lines += [f"<span style='color:{T.warning}'>{html.escape(w)}</span>"
                      for w in report.warnings]
            self._show_result("warning" if report.warnings else "positive", "<br>".join(lines))
            self.win.notify(f"Imported {report.following:,} following and "
                            f"{report.followers:,} followers.")
        else:
            self._show_result(
                "danger", f"<b>Import failed.</b> {html.escape(report.error or '')}<br>"
                f"<span style='color:{T.text_2}'>Select the ZIP Instagram sent you (or its "
                "extracted folder). It must contain the followers and following files in "
                "JSON or HTML format.</span>")
        self.win.data_changed()

    def _failed(self, exc: BaseException) -> None:
        for b in self.buttons:
            b.setEnabled(True)
        self._show_result("danger", "<b>Import failed unexpectedly.</b> Nothing was changed. "
                          "Details are in the log file in your data folder.")
        show_error(self, "Import failed", exc)
        self.win.data_changed()
