"""Following, Non-Followers, Activity Analysis and Suspicious Accounts pages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QPushButton,
    QSplitter,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import ActivityStatus, SuspicionLevel, label
from app.services.export_service import write_csv
from app.services.query_service import AccountRow
from app.ui.observation_form import ObservationDialog
from app.ui.pages.base import Page
from app.ui.widgets import (
    Column,
    TablePanel,
    ask_save_csv,
    fmt_age,
    fmt_datetime,
    show_error,
)

USERNAME = Column("Username", lambda r: r.username, lambda v: f"@{v}", width=200)
FOLLOWS_BACK = Column("Follows back", lambda r: r.is_follower, width=90)
FOLLOWED_ON = Column("Followed on", lambda r: r.followed_at, width=100)
ACTIVITY = Column("Activity", lambda r: r.activity_status, label, width=150,
                  tooltip=lambda r: "\n".join(r.activity_reasons))
LAST_EVIDENCE = Column("Newest content seen", lambda r: r.last_activity_at, fmt_age, width=140,
                       tooltip=lambda r: label(r.last_activity_type))
QUALITY = Column("Account quality", lambda r: r.suspicion_level, label, width=150,
                 tooltip=lambda r: "\n".join(r.suspicion_reasons))
RECOMMENDATION = Column("Recommendation", lambda r: r.category, label, width=170,
                        tooltip=lambda r: "\n".join(r.recommendation_reasons))
REVIEW = Column("Review", lambda r: r.review_state, label, width=150)
PROTECTED = Column("Protected", lambda r: r.protected, width=80)
PROFILE = Column("Profile seen", lambda r: r.profile_summary(), width=230,
                 tooltip=lambda r: "Weak signs never count as proof on their own."
                 if r.weak_signals else "")


def details_html(r: AccountRow) -> str:
    def ul(items: list[str]) -> str:
        return "<ul>" + "".join(f"<li>{_esc(i.strip(' •'))}</li>" for i in items) + "</ul>"

    rel = "follows you back" if r.is_follower else "does <b>not</b> follow you back"
    prot = " · <b>PROTECTED</b>" if r.protected else ""
    return (
        f"<h3>@{_esc(r.username)}</h3><p>You {'follow' if r.is_following else 'do not follow'}"
        f" this account; it {rel}{prot}.<br>Review state: {label(r.review_state)}</p>"
        f"<p><b>Recommendation: {label(r.category)}</b></p>{ul(r.recommendation_reasons[:1])}"
        f"<p><b>Activity: {label(r.activity_status)}</b>"
        + (f" ({label(r.activity_confidence).lower()} confidence)" if r.activity_confidence
           else "") + f"</p>{ul(r.activity_reasons)}"
        f"<p><b>Account quality: {label(r.suspicion_level)}</b> (score "
        f"{r.suspicion_score:g})</p>{ul(r.suspicion_reasons)}"
        + (f"<p><i>Profile last reviewed {fmt_datetime(r.profile_observed_at)}</i></p>"
           if r.profile_observed_at else "")
    )


def _esc(s: str) -> str:
    import html

    return html.escape(s)


class AccountListPage(Page):
    columns: list[Column] = []
    filters: list = []
    following_only = True
    with_detail = False
    export_name = "accounts.csv"

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.panel = TablePanel(self.columns, filters=self.filters, on_export=self.export,
                                empty_text="No accounts yet. Import your data first.")
        if self.with_detail:
            self.detail = QTextBrowser()
            self.detail.setOpenExternalLinks(False)
            right = QWidget()
            rl = QVBoxLayout(right)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.addWidget(self.detail, 1)
            btns = QHBoxLayout()
            obs = QPushButton("Record observation…")
            obs.clicked.connect(self.record_observation)
            btns.addWidget(obs)
            browse = QPushButton("Open in browser")
            browse.clicked.connect(self.open_in_browser)
            btns.addWidget(browse)
            rl.addLayout(btns)
            split = QSplitter(Qt.Orientation.Horizontal)
            split.addWidget(self.panel)
            split.addWidget(right)
            split.setStretchFactor(0, 3)
            split.setStretchFactor(1, 2)
            self.layout_.addWidget(split, 1)
            self.panel.selection_changed.connect(self._show_detail)
            self.panel.activated.connect(lambda _r: self.record_observation())
        else:
            self.layout_.addWidget(self.panel, 1)

    def rows(self) -> list[AccountRow]:
        return self.ctx.queries.accounts(following_only=self.following_only)

    def refresh(self) -> None:
        self.panel.set_rows(self.rows())
        if self.with_detail:
            self._show_detail()

    def _show_detail(self) -> None:
        sel = self.panel.selected_rows()
        self.detail.setHtml(details_html(sel[0]) if sel else
                            "<p style='color:#777'>Select an account to see the evidence.</p>")

    def record_observation(self) -> None:
        sel = self.panel.selected_rows()
        if not sel:
            return
        row = sel[0]
        dlg = ObservationDialog(row.username, self)
        if dlg.exec() and dlg.result_data:
            acts, prof = dlg.result_data
            try:
                self.ctx.observations.record_inspection(row.id, acts, prof)
            except Exception as exc:
                show_error(self, "Could not save observation", exc)
                return
            self.win.data_changed()

    def open_in_browser(self) -> None:
        sel = self.panel.selected_rows()
        if sel:
            self.win.go("browser")
            self.win.browser_page.focus_account(sel[0].id)

    def export(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, self.export_name)
        if not path:
            return
        cols = self.columns
        rows = self.panel.visible_rows()
        def cell(c: Column, r: AccountRow) -> object:
            v = c.value(r)
            return c.display(v) if c.display and c.display is not fmt_age else v

        write_csv(path, [c.header for c in cols] + ["Reasons"],
                  ([cell(c, r) for c in cols] + [r.recommendation_reasons] for r in rows))
        self.win.status(f"Exported {len(rows)} rows to {path.name}")


class FollowingPage(AccountListPage):
    title = "Following"
    subtitle = "Everyone you follow, according to your latest import."
    columns = [USERNAME, FOLLOWS_BACK, FOLLOWED_ON, ACTIVITY, QUALITY, RECOMMENDATION, PROTECTED]
    filters = [("All accounts you follow", None),
               ("Follow you back", lambda r: r.is_follower),
               ("Don't follow you back", lambda r: not r.is_follower),
               ("Protected", lambda r: r.protected)]
    export_name = "following.csv"


class NonFollowersPage(AccountListPage):
    title = "Non-Followers"
    subtitle = ("Accounts you follow that do not follow you back (Following − Followers). "
                "“Unverifiable” = you checked: private, nothing dated visible. That is not proof "
                "of a bot or of inactivity; the decision is yours.")
    columns = [USERNAME, FOLLOWED_ON, ACTIVITY, LAST_EVIDENCE, PROFILE, RECOMMENDATION, REVIEW,
               PROTECTED]
    filters = [("All non-followers", None),
               ("Not protected", lambda r: not r.protected),
               ("Protected", lambda r: r.protected),
               ("Potentially inactive too", lambda r: r.activity_status == "potentially_inactive"),
               ("Unverifiable: private, nothing visible",
                lambda r: r.unverifiable and not r.protected),
               ("Not checked yet", lambda r: r.profile_observed_at is None)]
    export_name = "non_followers.csv"

    def rows(self) -> list[AccountRow]:
        return [r for r in super().rows() if not r.is_follower]


class ActivityPage(AccountListPage):
    title = "Activity Analysis"
    subtitle = ("Evidence-based: posts, Reels and Stories are evaluated independently. Missing "
                "data is never treated as inactivity. Select an account and record what you see.")
    with_detail = True
    columns = [USERNAME, ACTIVITY,
               Column("Confidence", lambda r: r.activity_confidence, label, width=90),
               LAST_EVIDENCE,
               Column("Type", lambda r: r.last_activity_type, label, width=60),
               FOLLOWS_BACK]
    filters = [("All", None)] + [(label(s), (lambda r, v=s.value: r.activity_status == v))
                                 for s in ActivityStatus]
    export_name = "activity.csv"


class SuspiciousPage(AccountListPage):
    title = "Suspicious Accounts"
    subtitle = ("Explainable spam/bot-likeness indicators, kept separate from activity. A missing "
                "photo, few followers or no posts are never enough on their own.")
    with_detail = True
    columns = [USERNAME, QUALITY,
               Column("Score", lambda r: r.suspicion_score, lambda v: f"{v:g}", width=60),
               Column("Indicators", lambda r: " · ".join(r.suspicion_reasons),
                      tooltip=lambda r: "\n".join(r.suspicion_reasons))]
    filters = [("All", None),
               ("Suspicious (any)", lambda r: r.suspicion_level in
                ("potentially_suspicious", "high_suspicion"))] + \
              [(label(s), (lambda r, v=s.value: r.suspicion_level == v)) for s in SuspicionLevel]
    export_name = "account_quality.csv"


__all__ = ["ActivityPage", "FollowingPage", "NonFollowersPage", "SuspiciousPage"]
