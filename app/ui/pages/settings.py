from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QSpinBox,
)

from app.core.config import AppSettings
from app.core.errors import InstaCleanError
from app.database.maintenance import backup_database, delete_all_data, restore_database
from app.ui.pages.base import Page
from app.ui.widgets import confirm, show_error


class SettingsPage(Page):
    title = "Settings"
    subtitle = "Analysis thresholds, browser options and your local data."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        analysis = QGroupBox("Analysis")
        f = QFormLayout(analysis)
        self.threshold = QSpinBox()
        self.threshold.setRange(1, 3650)
        self.threshold.setSuffix(" days")
        self.freshness = QSpinBox()
        self.freshness.setRange(1, 365)
        self.freshness.setSuffix(" days")
        f.addRow("Inactivity threshold", self.threshold)
        f.addRow("Observation freshness window", self.freshness)
        hint = QLabel("Content newer than the threshold counts as recent activity. To call an "
                      "account potentially inactive, Posts and Reels must have been checked "
                      "within the freshness window.")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        f.addRow(hint)
        self.layout_.addWidget(analysis)

        browser = QGroupBox("Browser")
        b = QFormLayout(browser)
        self.channel = QComboBox()
        self.channel.addItem("Microsoft Edge (installed)", "msedge")
        self.channel.addItem("Google Chrome (installed)", "chrome")
        self.channel.addItem("Playwright Chromium (requires download)", "chromium")
        self.persistent = QCheckBox("Remember my Instagram login in InstaClean's own browser "
                                    "profile (stored locally; never read by InstaClean)")
        self.soft_limit = QSpinBox()
        self.soft_limit.setRange(1, 1000)
        self.soft_limit.setSuffix(" per day")
        self.soft_limit.setToolTip("Run mode warns (it never blocks) once you have confirmed "
                                   "this many manual unfollows today.")
        b.addRow("Browser", self.channel)
        b.addRow(self.persistent)
        b.addRow("Run mode pace warning", self.soft_limit)
        self.layout_.addWidget(browser)

        save = QPushButton("Save settings")
        save.setObjectName("primary")
        save.clicked.connect(self._save)
        row = QHBoxLayout()
        row.addWidget(save)
        row.addStretch(1)
        self.layout_.addLayout(row)

        data = QGroupBox("Your data")
        d = QFormLayout(data)
        self.location = QLabel()
        self.location.setWordWrap(True)
        d.addRow("Data folder", self.location)
        btns = QHBoxLayout()
        for text, fn in (("Open data folder", self._open_folder), ("Back up now", self._backup),
                         ("Restore from backup…", self._restore),
                         ("Delete all data…", self._delete_all)):
            btn = QPushButton(text)
            if text.startswith("Delete"):
                btn.setObjectName("danger")
            btn.clicked.connect(fn)
            btns.addWidget(btn)
        if self.ctx.demo:
            reseed = QPushButton("Regenerate demo data")
            reseed.clicked.connect(self._reseed)
            btns.addWidget(reseed)
        btns.addStretch(1)
        d.addRow(btns)
        privacy = QLabel("InstaClean is local-first: no account, no telemetry, no network calls "
                         "except the pages you open in the review browser.")
        privacy.setObjectName("muted")
        privacy.setWordWrap(True)
        d.addRow(privacy)
        self.layout_.addWidget(data)
        self.layout_.addStretch(1)

    def refresh(self) -> None:
        s = self.ctx.settings
        self.threshold.setValue(s.inactivity_threshold_days)
        self.freshness.setValue(s.observation_freshness_days)
        self.channel.setCurrentIndex(max(self.channel.findData(s.browser_channel), 0))
        self.persistent.setChecked(s.browser_persistent_profile)
        self.soft_limit.setValue(s.daily_unfollow_soft_limit)
        self.location.setText(str(self.ctx.paths.root) + ("  (DEMO)" if self.ctx.demo else ""))

    def _save(self) -> None:
        new = AppSettings(
            inactivity_threshold_days=self.threshold.value(),
            observation_freshness_days=self.freshness.value(),
            browser_channel=self.channel.currentData(),
            browser_persistent_profile=self.persistent.isChecked(),
            daily_unfollow_soft_limit=self.soft_limit.value(),
        )
        browser_changed = (new.browser_channel, new.browser_persistent_profile) != (
            self.ctx.settings.browser_channel, self.ctx.settings.browser_persistent_profile)
        self.ctx.save_settings(new)
        if browser_changed:
            self.win.reset_browser()
        self.win.status("Settings saved; assessments recomputed.")
        self.win.data_changed()

    def _open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.ctx.paths.root)))

    def _backup(self) -> None:
        try:
            p = backup_database(self.ctx.db, self.ctx.paths.backups)
        except (InstaCleanError, OSError) as exc:
            show_error(self, "Backup failed", exc)
            return
        self.win.status(f"Backup written: {p.name}")

    def _restore(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Restore backup", str(self.ctx.paths.backups),
                                           "InstaClean backups (*.sqlite3)")
        if not p or not confirm(self, "Restore backup",
                                "Replace ALL current data with this backup? A safety backup of "
                                "the current data is taken first."):
            return
        try:
            safety = restore_database(self.ctx.db, Path(p), self.ctx.paths.backups)
        except (InstaCleanError, OSError) as exc:
            show_error(self, "Restore failed", exc)
            return
        self.win.status(f"Restored. Previous data saved as {safety.name}")
        self.win.data_changed()

    def _delete_all(self) -> None:
        text, ok = QInputDialog.getText(
            self, "Delete all data",
            "This permanently deletes every imported account, observation, review, protected "
            "account and import record, and the browser profile.\nBackups are kept.\n\n"
            "Type DELETE to confirm:")
        if not ok or text.strip() != "DELETE":
            return
        self.win.reset_browser()
        delete_all_data(self.ctx.db, browser_profile=self.ctx.paths.browser_profile)
        self.win.status("All data deleted.")
        self.win.data_changed()

    def _reseed(self) -> None:
        from app.services.demo import seed_demo

        if not confirm(self, "Demo data", "Replace demo data with a fresh synthetic dataset?"):
            return
        delete_all_data(self.ctx.db)
        seed_demo(self.ctx)
        self.win.data_changed()
