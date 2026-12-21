from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QVBoxLayout, QWidget

from app.ui.widgets import page_header

if TYPE_CHECKING:
    from app.ui.main_window import MainWindow


class Page(QWidget):
    title = ""
    subtitle = ""

    def __init__(self, win: MainWindow) -> None:
        super().__init__()
        self.win = win
        self.ctx = win.ctx
        self.dirty = True
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(24, 18, 24, 18)
        self.layout_.addWidget(page_header(self.title, self.subtitle))

    def refresh(self) -> None:
        """Reload data from the services."""

    def ensure_fresh(self) -> None:
        if self.dirty:
            self.refresh()
            self.dirty = False
