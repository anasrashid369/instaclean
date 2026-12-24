from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from app.ui.theme import T
from app.ui.widgets import page_header

if TYPE_CHECKING:
    from app.ui.main_window import MainWindow


class Page(QWidget):
    """Every screen: title, one-line context, optional header actions, then content."""

    title = ""
    subtitle = ""

    def __init__(self, win: MainWindow) -> None:
        super().__init__()
        self.win = win
        self.ctx = win.ctx
        self.dirty = True
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(T.s5 + 4, T.s5, T.s5 + 4, T.s4)
        self.layout_.setSpacing(T.s3)
        self.header = page_header(self.title, self.subtitle)
        self.layout_.addWidget(self.header)

    def add_header_action(self, w: QWidget) -> QWidget:
        self.header.layout().addWidget(w, 0, Qt.AlignmentFlag.AlignTop)
        return w

    def refresh(self) -> None:
        """Reload data from the services."""

    def ensure_fresh(self) -> None:
        if self.dirty:
            self.refresh()
            self.dirty = False
