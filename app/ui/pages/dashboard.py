from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from app.core.enums import (
    ActivityStatus,
    RecommendationCategory,
    SuspicionLevel,
    label,
)
from app.ui.pages.base import Page
from app.ui.widgets import StatCard, fmt_datetime


def _breakdown(title: str, keys: list[str]) -> tuple[QGroupBox, dict[str, QLabel]]:
    box = QGroupBox(title)
    grid = QGridLayout(box)
    labels: dict[str, QLabel] = {}
    for i, k in enumerate(keys):
        grid.addWidget(QLabel(label(k)), i, 0)
        v = QLabel("0")
        v.setObjectName("num")
        v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        grid.addWidget(v, i, 1)
        labels[k] = v
    grid.setRowStretch(len(keys), 1)  # keep rows together instead of spreading them out
    return box, labels


class DashboardPage(Page):
    title = "Dashboard"
    subtitle = "Live figures from your local database. Nothing here leaves your computer."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.empty = QLabel(
            "No data yet. Import your Instagram “Download Your Information” export "
            "to get started" + (" — demo data is loaded in demo mode." if self.ctx.demo else ".")
        )
        self.empty.setObjectName("emptyState")
        self.empty.setWordWrap(True)
        self.layout_.addWidget(self.empty)

        grid = QGridLayout()
        self.cards = {k: StatCard(t) for k, t in [
            ("following", "Following"), ("followers", "Followers"),
            ("non_followers", "Don't follow back"), ("mutual", "Mutual"),
            ("queue", "Review queue"), ("awaiting", "Awaiting your manual unfollow"),
            ("completed", "Cleanups completed"), ("protected", "Protected accounts"),
        ]}
        for i, card in enumerate(self.cards.values()):
            grid.addWidget(card, i // 4, i % 4)
        self.layout_.addLayout(grid)

        row = QHBoxLayout()
        b1, self.activity = _breakdown("Activity (accounts you follow)",
                                       [s.value for s in ActivityStatus])
        b2, self.suspicion = _breakdown("Account quality", [s.value for s in SuspicionLevel])
        b3, self.categories = _breakdown("Recommendations", [
            c.value for c in RecommendationCategory if c is not RecommendationCategory.NOT_FOLLOWED
        ])
        for b in (b1, b2, b3):
            row.addWidget(b)
        self.layout_.addLayout(row)

        self.last_import = QLabel()
        self.last_import.setObjectName("muted")
        self.extras = QLabel()
        self.extras.setWordWrap(True)
        actions = QHBoxLayout()
        for text, page in (("Import data", "import"), ("Open Review Center", "review"),
                           ("Browser review", "browser"), ("Pending requests", "pending"),
                           ("Changes", "changes")):
            btn = QPushButton(text)
            btn.clicked.connect(lambda _=False, p=page: self.win.go(p))
            actions.addWidget(btn)
        actions.addStretch(1)
        foot = QVBoxLayout()
        foot.addWidget(self.extras)
        foot.addWidget(self.last_import)
        foot.addLayout(actions)
        self.layout_.addLayout(foot)
        self.layout_.addStretch(1)

    def refresh(self) -> None:
        st = self.ctx.queries.dashboard(
            queue_size=len(self.ctx.reviews.queue_account_ids()),
            awaiting=len(self.ctx.reviews.approved_account_ids()),
        )
        self.empty.setVisible(st.imports == 0)
        pct = f"{st.non_followers / st.following:.0%} of following" if st.following else ""
        self.cards["following"].set(st.following)
        self.cards["followers"].set(st.followers, f"{st.fans} you don't follow back")
        self.cards["non_followers"].set(st.non_followers, pct)
        self.cards["mutual"].set(st.mutual)
        self.cards["queue"].set(st.queue_size, "actionable, unprotected, undecided")
        self.cards["awaiting"].set(st.awaiting_manual_unfollow, "approved, not yet confirmed")
        self.cards["completed"].set(st.cleanups_completed)
        self.cards["protected"].set(st.protected)
        for counter, labels in ((st.activity, self.activity), (st.suspicion, self.suspicion),
                                (st.categories, self.categories)):
            for k, lbl in labels.items():
                lbl.setText(str(counter.get(k, 0)))
        self.last_import.setText(
            f"Last import: {fmt_datetime(st.last_import_at)} from {st.last_import_source} "
            f"({st.imports} successful import(s))" if st.last_import_at else "No imports yet."
        )
        pending, cancelled = self.ctx.pending.counts()
        cs = self.ctx.changes.latest()
        parts = [f"<b>{pending}</b> follow request(s) you sent are still pending"
                 + (f" ({cancelled} marked cancelled)" if cancelled else "") + "."]
        if cs.followers.comparable or cs.following.comparable:
            bits = []
            if cs.followers.comparable:
                bits.append(f"followers +{len(cs.followers.added)} / "
                            f"−{len(cs.followers.removed)}")
            if cs.following.comparable:
                bits.append(f"following +{len(cs.following.added)} / "
                            f"−{len(cs.following.removed)}")
            parts.append("Since your previous import: " + ", ".join(bits) + ".")
        elif st.imports:
            parts.append("Import a newer data download later to see who followed or unfollowed "
                         "you.")
        self.extras.setText(" ".join(parts) if st.imports else "")
