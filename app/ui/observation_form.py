"""Form for recording what the user observed on a profile (manual or browser-assisted)."""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import ValidationError
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import Confidence, ContentType, ObservationSource, SuspicionFlag, label
from app.core.schemas import ActivityObservationInput, ProfileObservationInput

_NOT_CHECKED, _SEEN, _NONE = 0, 1, 2
_AGE_UNSET = -1

# Quick-fill templates for the most common things you see on a profile. They only pre-fill the
# form: where an age is needed it is left blank ("age?") so you must type what you actually saw.
TEMPLATES: list[tuple[str, str, str]] = [
    ("story_now", "Story up now",
     "An active Story ring means content from the last 24 hours."),
    ("grid_seen", "Post + Reel seen, no Story",
     "Checked the grid and Reels tab and saw dated items (enter their ages); no Story ring."),
    ("nothing", "Nothing visible",
     "Checked posts, Reels and Stories: nothing visible. Recorded as a check, not as "
     "inactivity."),
    ("private", "Private account",
     "Content is hidden, so no activity is recorded; marks the profile as private."),
]


class ObservationForm(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        act = QGroupBox("Activity evidence (only what you can actually see)")
        grid = QGridLayout(act)
        grid.addWidget(QLabel("<b>Content</b>"), 0, 0)
        grid.addWidget(QLabel("<b>What did you see?</b>"), 0, 1)
        grid.addWidget(QLabel("<b>Newest item age</b>"), 0, 2)
        self._rows: dict[ContentType, tuple[QComboBox, QSpinBox]] = {}
        hints = {
            ContentType.POST: "Newest post in the grid",
            ContentType.REEL: "Newest item in the Reels tab",
            ContentType.STORY: "Active Story ring (Stories last 24h)",
            ContentType.OTHER: "Other public activity (e.g. highlights, tagged)",
        }
        for r, ctype in enumerate(ContentType, start=1):
            combo = QComboBox()
            combo.addItems(["Not checked", "Seen", "None visible"])
            spin = QSpinBox()
            spin.setRange(_AGE_UNSET, 3650)
            spin.setSuffix(" days ago")
            spin.setSpecialValueText("age?")  # shown for -1: must be filled in when "Seen"
            spin.setValue(_AGE_UNSET)
            spin.setEnabled(False)
            combo.currentIndexChanged.connect(lambda i, s=spin: self._row_changed(i, s))
            name = QLabel(label(ctype))
            name.setToolTip(hints[ctype])
            grid.addWidget(name, r, 0)
            grid.addWidget(combo, r, 1)
            grid.addWidget(spin, r, 2)
            self._rows[ctype] = (combo, spin)
        self.confidence = QComboBox()
        self.confidence.addItem("High — exact date visible", Confidence.HIGH)
        self.confidence.addItem("Medium — approximate (e.g. \"3w\")", Confidence.MEDIUM)
        self.confidence.addItem("Low — unsure", Confidence.LOW)
        self.confidence.setCurrentIndex(1)
        grid.addWidget(QLabel("Date confidence"), 5, 0)
        grid.addWidget(self.confidence, 5, 1, 1, 2)
        note = QLabel("“None visible” is recorded as a check, never as proof of inactivity. "
                      "Leave a row on “Not checked” if you did not look.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        grid.addWidget(note, 6, 0, 1, 3)

        self.profile_box = QGroupBox("I reviewed the profile (bio, link, content quality)")
        self.profile_box.setCheckable(True)
        self.profile_box.setChecked(False)
        form = QFormLayout(self.profile_box)
        self.bio = QPlainTextEdit()
        self.bio.setPlaceholderText("Paste or type the bio (leave empty if the bio is empty)")
        self.bio.setFixedHeight(64)
        self.link = QLineEdit(placeholderText="https://…")
        self.photo = self._tri("Has profile photo")
        self.private = self._tri("Private account")
        self.followers, self.following, self.posts = (self._count() for _ in range(3))
        form.addRow("Bio", self.bio)
        form.addRow("Profile link", self.link)
        form.addRow("Profile photo", self.photo)
        form.addRow("Private", self.private)
        # one field per row: the form stays narrow enough for 1280-px windows
        for lbl, w in (("Followers", self.followers), ("Following", self.following),
                       ("Posts", self.posts)):
            form.addRow(lbl, w)
        self.flags: dict[SuspicionFlag, QCheckBox] = {}
        flag_box = QVBoxLayout()
        flag_box.setSpacing(2)
        for f in SuspicionFlag:
            cb = QCheckBox(label(f))
            self.flags[f] = cb
            flag_box.addWidget(cb)
        form.addRow("Observed", flag_box)

        self.note = QLineEdit(placeholderText="Optional note")
        quick_box = QGroupBox("Quick fill (pre-fills the form; you still enter ages)")
        quick = QGridLayout(quick_box)
        self.template_buttons: dict[str, QPushButton] = {}
        for i, (key, text, tip) in enumerate(TEMPLATES, start=1):
            b = QPushButton(text)
            b.setToolTip(f"{tip}  [Alt+{i}]")
            b.clicked.connect(lambda _=False, k=key: self.apply_template(k))
            quick.addWidget(b, (i - 1) // 2, (i - 1) % 2)
            self.template_buttons[key] = b
            sc = QShortcut(QKeySequence(f"Alt+{i}"), self)
            sc.activated.connect(b.click)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(quick_box)
        lay.addWidget(act)
        lay.addWidget(self.profile_box)
        lay.addWidget(self.note)

    @staticmethod
    def _row_changed(index: int, spin: QSpinBox) -> None:
        spin.setEnabled(index == _SEEN)
        if index == _SEEN and spin.value() == _AGE_UNSET:
            spin.setFocus()
            spin.selectAll()

    def apply_template(self, key: str) -> None:
        """Pre-fill the form. Never invents an age: 'Seen' rows other than a live Story are
        left at 'age?' and saving refuses until a value is entered."""
        self.reset()
        rows = self._rows
        if key == "story_now":
            rows[ContentType.STORY][1].setValue(0)
            rows[ContentType.STORY][0].setCurrentIndex(_SEEN)
            self.confidence.setCurrentIndex(0)  # a live Story is an exact fact
        elif key == "grid_seen":
            rows[ContentType.STORY][0].setCurrentIndex(_NONE)
            rows[ContentType.REEL][0].setCurrentIndex(_SEEN)
            rows[ContentType.POST][0].setCurrentIndex(_SEEN)  # last: keeps focus on Post age
        elif key == "nothing":
            for ctype in (ContentType.POST, ContentType.REEL, ContentType.STORY):
                rows[ctype][0].setCurrentIndex(_NONE)
        elif key == "private":
            self.profile_box.setChecked(True)
            self.private.setCurrentIndex(self.private.findData(True))
        else:
            raise ValueError(f"unknown template: {key}")

    @staticmethod
    def _tri(_name: str) -> QComboBox:
        c = QComboBox()
        c.addItem("Unknown", None)
        c.addItem("Yes", True)
        c.addItem("No", False)
        return c

    @staticmethod
    def _count() -> QSpinBox:
        s = QSpinBox()
        s.setRange(-1, 500_000_000)
        s.setSpecialValueText("Unknown")
        s.setValue(-1)
        return s

    def reset(self) -> None:
        for combo, spin in self._rows.values():
            combo.setCurrentIndex(_NOT_CHECKED)
            spin.setValue(_AGE_UNSET)
        self.confidence.setCurrentIndex(1)
        self.profile_box.setChecked(False)
        self.bio.clear()
        self.link.clear()
        self.photo.setCurrentIndex(0)
        self.private.setCurrentIndex(0)
        for s in (self.followers, self.following, self.posts):
            s.setValue(-1)
        for cb in self.flags.values():
            cb.setChecked(False)
        self.note.clear()

    def build(self, source: ObservationSource
              ) -> tuple[list[ActivityObservationInput], ProfileObservationInput | None]:
        """Raise ``ValueError`` with a readable message if the input is invalid/empty."""
        now = datetime.now(UTC)
        note = self.note.text().strip() or None
        conf = self.confidence.currentData()
        acts: list[ActivityObservationInput] = []
        try:
            for ctype, (combo, spin) in self._rows.items():
                if combo.currentIndex() == _SEEN:
                    if spin.value() == _AGE_UNSET:
                        raise ValueError(f"Enter how many days ago the newest {label(ctype)} "
                                         "you saw was posted (or choose another option).")
                    acts.append(ActivityObservationInput.seen_days_ago(
                        ctype, spin.value(), now=now, confidence=conf, source=source, note=note))
                elif combo.currentIndex() == _NONE:
                    acts.append(ActivityObservationInput.none_visible(
                        ctype, now=now, source=source, note=note))
            profile = None
            if self.profile_box.isChecked():
                def count(s: QSpinBox) -> int | None:
                    return None if s.value() < 0 else s.value()

                profile = ProfileObservationInput(
                    bio=self.bio.toPlainText().strip(),
                    external_url=self.link.text().strip() or None,
                    has_profile_photo=self.photo.currentData(),
                    is_private=self.private.currentData(),
                    follower_count=count(self.followers),
                    following_count=count(self.following), post_count=count(self.posts),
                    flags=frozenset(f for f, cb in self.flags.items() if cb.isChecked()),
                    observed_at=now,
                )
        except ValidationError as exc:
            raise ValueError("; ".join(e["msg"] for e in exc.errors())) from exc
        if not acts and profile is None:
            raise ValueError("Nothing to save: mark at least one content row or review the "
                             "profile.")
        return acts, profile


class ObservationDialog(QDialog):
    def __init__(self, username: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Record observation — @{username}")
        self.form = ObservationForm()
        self.result_data: tuple[list[ActivityObservationInput],
                                ProfileObservationInput | None] | None = None
        self.error = QLabel()
        self.error.setObjectName("error")
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        # The form is taller than a 768-px screen: it scrolls, and the buttons stay visible.
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(self.form)
        lay = QVBoxLayout(self)
        lay.addWidget(scroll, 1)
        lay.addWidget(self.error)
        lay.addWidget(buttons)
        width = self.form.minimumSizeHint().width() + 48
        screen = (parent.screen() if parent is not None else self.screen()).availableGeometry()
        height = min(self.form.sizeHint().height() + 90, int(screen.height() * 0.9))
        self.resize(width, height)

    def _accept(self) -> None:
        try:
            self.result_data = self.form.build(ObservationSource.MANUAL)
        except ValueError as exc:
            self.error.setText(str(exc))
            return
        self.accept()
