from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import ActivityStatus, SuspicionLevel, label
from app.ui.pages.base import Page
from app.ui.theme import T, dot, icon, link
from app.ui.widgets import EmptyState, Metric, MetricStrip, fmt_age, fmt_datetime

ACTIVITY_TONE = {"recently_active": "positive", "potentially_inactive": "warning",
                 "insufficient_evidence": "none", "unknown": "none"}
QUALITY_TONE = {"normal_looking": "neutral", "potentially_suspicious": "warning",
                "high_suspicion": "danger", "insufficient_evidence": "none"}


def _panel(title: str) -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("panel")
    lay = QVBoxLayout(frame)
    lay.setContentsMargins(T.s4, T.s3, T.s4, T.s3)
    lay.setSpacing(T.s2)
    head = QLabel(title)
    head.setObjectName("cardTitle")
    lay.addWidget(head)
    return frame, lay


class Breakdown(QWidget):
    """Proportional bars for one distribution. Every value comes from the database."""

    def __init__(self, title: str, keys: list[str], tones: dict[str, str], tip: str) -> None:
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        head = QLabel(title)
        head.setObjectName("metricLabel")
        head.setToolTip(tip)
        lay.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(T.s2)
        grid.setVerticalSpacing(6)
        self.rows: dict[str, tuple[QLabel, QProgressBar]] = {}
        for i, k in enumerate(keys):
            mk = QLabel()
            mk.setPixmap(dot(tones.get(k, "neutral")))
            name = QLabel(label(k))
            name.setFixedWidth(150)  # same bar start in every breakdown
            num = QLabel("0")
            num.setObjectName("num")
            num.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(4)
            bar.setProperty("tone", tones.get(k, "neutral"))
            grid.addWidget(mk, i, 0)
            grid.addWidget(name, i, 1)
            grid.addWidget(bar, i, 2)
            grid.addWidget(num, i, 3)
            self.rows[k] = (num, bar)
        grid.setColumnStretch(2, 1)
        grid.setColumnMinimumWidth(2, 80)
        lay.addLayout(grid)

    def set(self, counts: dict[str, int]) -> None:
        total = max(sum(counts.get(k, 0) for k in self.rows), 1)
        for k, (num, bar) in self.rows.items():
            n = counts.get(k, 0)
            num.setText(f"{n:,}")
            bar.setMaximum(total)
            bar.setValue(n)


class DashboardPage(Page):
    title = "Dashboard"
    subtitle = "Calculated from your local database. Nothing here leaves your computer."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        import_btn = QPushButton("Import data")
        import_btn.setIcon(icon("download", T.text_2))
        import_btn.clicked.connect(lambda: self.win.go("import"))
        self.add_header_action(import_btn)
        review_btn = QPushButton("Open Review Center")
        review_btn.setObjectName("primary")
        review_btn.clicked.connect(lambda: self.win.go("review"))
        self.review_btn = self.add_header_action(review_btn)

        self.empty = EmptyState(
            "No Instagram data imported yet",
            "In Instagram, open Accounts Center → Your information and permissions → Download "
            "your information. Choose Followers and following, format JSON, then import the ZIP "
            "here. Everything stays on this computer.",
            icon_name="file-archive", action=("Import your data", lambda: self.win.go("import")))
        self.layout_.addWidget(self.empty, 1)

        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(T.s3)
        m = {
            "followers": Metric("Followers", "Accounts that follow you (latest import)"),
            "following": Metric("Following", "Accounts you follow (latest import)"),
            "non_followers": Metric("Don't follow back", "You follow them; they don't follow you"),
            "protected": Metric("Protected", "Whitelisted: never recommended"),
            "recent": Metric("Recently active", "Dated content within the activity threshold, "
                             "from your own observations"),
            "inactive": Metric("Potentially inactive", "Only old dated content, with posts and "
                               "Reels checked recently. Never inferred from missing data"),
            "queue": Metric("Pending reviews", "Actionable recommendations awaiting your decision"),
            "completed": Metric("Manual unfollows", "Unfollows you did on Instagram and "
                                "confirmed here"),
        }
        self.cards = m
        body.addWidget(MetricStrip([m["followers"], m["following"], m["non_followers"],
                                    m["protected"]]))
        body.addWidget(MetricStrip([m["recent"], m["inactive"], m["queue"], m["completed"]]))

        self.since = QLabel()
        self.since.setObjectName("muted")
        self.since.setWordWrap(True)
        self.since.setTextFormat(Qt.TextFormat.RichText)
        self.since.linkActivated.connect(lambda key: self.win.go(key))
        body.addWidget(self.since)

        lower = QHBoxLayout()
        lower.setSpacing(T.s3)
        feed, feed_lay = _panel("Recent activity")
        self.feed_lay = QVBoxLayout()
        self.feed_lay.setSpacing(0)
        feed_lay.addLayout(self.feed_lay)
        feed_lay.addStretch(1)
        lower.addWidget(feed, 3)

        evidence, ev_lay = _panel("Evidence overview")
        note = QLabel("Accounts you follow. Hollow markers mean there isn't enough evidence to "
                      "say either way.")
        note.setObjectName("meta")
        note.setWordWrap(True)
        ev_lay.addWidget(note)
        self.activity = Breakdown("Activity", [s.value for s in ActivityStatus], ACTIVITY_TONE,
                                  "Based only on content you observed")
        self.quality = Breakdown("Account quality", [s.value for s in SuspicionLevel],
                                 QUALITY_TONE, "Weak signals alone never count as suspicious")
        ev_lay.addWidget(self.activity)
        ev_lay.addSpacing(T.s2)
        ev_lay.addWidget(self.quality)
        ev_lay.addStretch(1)
        lower.addWidget(evidence, 2)
        body.addLayout(lower, 1)

        self.last_import = QLabel()
        self.last_import.setObjectName("meta")
        body.addWidget(self.last_import)
        self.layout_.addWidget(self.body, 1)

    # ------------------------------------------------------------------ data
    def refresh(self) -> None:
        st = self.ctx.queries.dashboard(
            queue_size=len(self.ctx.reviews.queue_account_ids()),
            awaiting=len(self.ctx.reviews.approved_account_ids()),
        )
        has_data = st.imports > 0
        self.empty.setVisible(not has_data)
        self.body.setVisible(has_data)
        self.review_btn.setVisible(has_data)
        if not has_data:
            return
        pct = f"{st.non_followers / st.following:.0%} of following" if st.following else ""
        checked = sum(v for k, v in st.activity.items() if k != "unknown")
        c = self.cards
        c["followers"].set(st.followers, f"{st.fans:,} you don't follow back")
        c["following"].set(st.following, f"{st.mutual:,} mutual")
        c["non_followers"].set(st.non_followers, pct)
        c["protected"].set(st.protected, "excluded from recommendations")
        c["recent"].set(st.activity.get("recently_active", 0),
                        f"of {checked:,} with any observation")
        c["inactive"].set(st.activity.get("potentially_inactive", 0), "evidence-based only")
        c["queue"].set(st.queue_size, "awaiting your decision")
        c["completed"].set(st.cleanups_completed,
                           f"{st.awaiting_manual_unfollow:,} approved, not yet done"
                           if st.awaiting_manual_unfollow else "confirmed by you")
        self.activity.set(dict(st.activity))
        self.quality.set(dict(st.suspicion))

        pending, _cancelled = self.ctx.pending.counts()
        cs = self.ctx.changes.latest()
        parts = []
        if pending:
            parts.append(f"{link('pending', f'{pending:,} follow requests')} you sent are "
                         "still pending.")
        bits = []
        if cs.followers.comparable:
            bits.append(f"followers +{len(cs.followers.added)} / −{len(cs.followers.removed)}")
        if cs.following.comparable:
            bits.append(f"following +{len(cs.following.added)} / −{len(cs.following.removed)}")
        if bits:
            parts.append(f"{link('changes', 'Since your previous import')}: "
                         + ", ".join(bits) + ".")
        self.since.setText(" ".join(parts))
        self.since.setVisible(bool(parts))
        self.last_import.setText(
            f"Last import {fmt_datetime(st.last_import_at)} · {st.last_import_source} · "
            f"{st.imports} successful import{'s' if st.imports != 1 else ''}")
        self._fill_feed()

    def _fill_feed(self) -> None:
        while self.feed_lay.count():
            item = self.feed_lay.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        events = self.ctx.queries.recent_events(10)
        if not events:
            empty = QLabel("No activity recorded yet.")
            empty.setObjectName("muted")
            self.feed_lay.addWidget(empty)
            return
        for e in events:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 5, 0, 5)
            h.setSpacing(T.s2)
            mk = QLabel()
            mk.setPixmap(dot(e.tone))
            text = QLabel(e.text)
            text.setTextFormat(Qt.TextFormat.PlainText)
            when = QLabel(fmt_age(e.at))
            when.setObjectName("meta")
            when.setToolTip(fmt_datetime(e.at))
            h.addWidget(mk)
            h.addWidget(text, 1)
            h.addWidget(when)
            self.feed_lay.addWidget(row)
