"""Following, Non-Followers, Activity Analysis and Suspicious Accounts pages."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QSplitter

from app.core.enums import ActivityStatus, SuspicionLevel, label
from app.core.errors import InstaCleanError
from app.services.export_service import write_csv
from app.services.query_service import AccountRow
from app.ui.account_detail import AccountDetail, detail_html
from app.ui.observation_form import ObservationDialog
from app.ui.pages.base import Page
from app.ui.status import ACTIVITY_TONE, CATEGORY_TONE, QUALITY_TONE, REVIEW_TONE
from app.ui.widgets import (
    Column,
    MenuItem,
    TablePanel,
    ask_save_csv,
    confirm,
    fmt_age,
    install_search_shortcut,
    show_error,
)

USERNAME = Column("Username", lambda r: r.username, lambda v: f"@{v}", width=190)
FOLLOWS_BACK = Column("Follows back", lambda r: r.is_follower, lambda v: "Yes" if v else "No",
                      width=100, header_tip="Whether this account follows you (latest import)")
FOLLOWED_ON = Column("Followed on", lambda r: r.followed_at, width=110,
                     header_tip="When you followed this account, from the export")
ACTIVITY = Column("Activity", lambda r: r.activity_status, label, width=170,
                  tooltip=lambda r: "\n".join(r.activity_reasons),
                  tone=lambda r: ACTIVITY_TONE.get(r.activity_status, "none"),
                  header_tip="From content you observed. Hollow marker = not enough evidence")
LAST_EVIDENCE = Column("Newest content seen", lambda r: r.last_activity_at, fmt_age, width=140,
                       tooltip=lambda r: label(r.last_activity_type),
                       header_tip="Age of the newest dated post, Reel or Story you recorded")
QUALITY = Column("Account quality", lambda r: r.suspicion_level, label, width=170,
                 tooltip=lambda r: "\n".join(r.suspicion_reasons),
                 tone=lambda r: QUALITY_TONE.get(r.suspicion_level, "none"),
                 header_tip="Spam/bot-likeness from strong indicators; weak signals never "
                            "count alone")
RECOMMENDATION = Column("Recommendation", lambda r: r.category, label, width=190,
                        tooltip=lambda r: "\n".join(r.recommendation_reasons),
                        tone=lambda r: CATEGORY_TONE.get(r.category, "none"))
REVIEW = Column("Review", lambda r: r.review_state, label, width=200,
                tone=lambda r: REVIEW_TONE.get(r.review_state, "none"),
                header_tip="Approved means 'to do': you still unfollow on Instagram yourself")
PROTECTED = Column("Protected", lambda r: r.protected, lambda v: "Protected" if v else "",
                   width=100, tone=lambda r: "info" if r.protected else None,
                   header_tip="Protected accounts are excluded from every recommendation")
PROFILE = Column("Profile seen", lambda r: r.profile_summary(), width=170,
                 tooltip=lambda r: "Weak signs never count as proof on their own."
                 if r.weak_signals else "")


def details_html(r: AccountRow) -> str:
    """Detail HTML without history/observations (kept for simple callers)."""
    return detail_html(r, [], [])


def account_menu(page: Page, rows: list[AccountRow], *, record: bool = True) -> list[MenuItem]:
    """Context menu shared by account tables: every item performs a real operation."""
    one = len(rows) == 1
    r = rows[0]
    items: list[MenuItem] = [
        ("Open in Browser Review", "globe", lambda: page.win.open_in_browser_review(r.id), one),
    ]
    if record:
        items.append(("Record observation…", "activity",
                      lambda: record_observation(page, r), one))
    items.append(None)
    unprotected = [x for x in rows if not x.protected]
    protected = [x for x in rows if x.protected]
    if unprotected:
        items.append((f"Protect {len(unprotected)} account{'s' if len(unprotected) > 1 else ''}",
                      "shield-check", lambda: protect_rows(page, unprotected), True))
    if protected:
        items.append(("Remove protection…", "shield", lambda: unprotect_rows(page, protected),
                      True))
    items.append(None)
    items.append(("Copy username" + ("s" if not one else ""), "copy",
                  lambda: QGuiApplication.clipboard().setText(
                      "\n".join("@" + x.username for x in rows)), True))
    return items


def protect_rows(page: Page, rows: list[AccountRow]) -> None:
    names = [r.username for r in rows]
    for n in names:
        page.ctx.whitelist.add(n, reason=f"Protected from {page.title}")
    page.win.data_changed()

    def undo() -> None:
        for n in names:
            page.ctx.whitelist.remove(n)
        page.win.data_changed()
        page.win.notify("Protection removed again.", "info")

    who = f"@{names[0]}" if len(names) == 1 else f"{len(names)} accounts"
    page.win.notify(f"Protected {who}. Excluded from recommendations.", "positive",
                    ("Undo", undo))


def unprotect_rows(page: Page, rows: list[AccountRow]) -> None:
    names = [r.username for r in rows]
    who = f"@{names[0]}" if len(names) == 1 else f"{len(names)} accounts"
    if not confirm(page, "Remove protection",
                   f"Remove protection from {who}? They can appear in recommendations again."):
        return
    for n in names:
        page.ctx.whitelist.remove(n)
    page.win.data_changed()
    page.win.notify(f"Protection removed from {who}.", "info",
                    ("Undo", lambda: protect_rows(page, rows)))


def record_observation(page: Page, row: AccountRow) -> None:
    dlg = ObservationDialog(row.username, page)
    if dlg.exec() and dlg.result_data:
        acts, prof = dlg.result_data
        try:
            page.ctx.observations.record_inspection(row.id, acts, prof)
        except (InstaCleanError, ValueError) as exc:
            show_error(page, "Could not save observation", exc)
            return
        page.win.data_changed()
        page.win.notify(f"Observation saved for @{row.username}; assessment updated.")


class AccountListPage(Page):
    columns: list[Column] = []
    filters: list = []
    following_only = True
    export_name = "accounts.csv"
    empty_title = "No accounts yet"
    empty_text = "Import your Instagram data first (Import Data)."

    def __init__(self, win) -> None:  # type: ignore[no-untyped-def]
        super().__init__(win)
        self.panel = TablePanel(self.columns, filters=self.filters, on_export=self.export,
                                empty_title=self.empty_title, empty_text=self.empty_text)
        self.panel.menu_provider = lambda rows: account_menu(self, rows)
        self.detail = AccountDetail(self.ctx, [
            ("Record observation…", "activity", self.record_observation),
            ("Open in Browser Review", "globe", self.open_in_browser),
        ])
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.panel)
        split.addWidget(self.detail)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 0)
        split.setSizes([920, 340])
        self.layout_.addWidget(split, 1)
        self.panel.selection_changed.connect(self._show_detail)
        self.panel.activated.connect(lambda _r: self.record_observation())
        install_search_shortcut(self, self.panel.search)

    def rows(self) -> list[AccountRow]:
        return self.ctx.queries.accounts(following_only=self.following_only)

    def refresh(self) -> None:
        self.panel.set_rows(self.rows())
        if not self.panel.selected_rows():
            self.panel.select_first()
        self._show_detail()

    def _show_detail(self) -> None:
        sel = self.panel.selected_rows()
        self.detail.show_row(sel[0] if sel else None)

    def record_observation(self) -> None:
        sel = self.panel.selected_rows()
        if sel:
            record_observation(self, sel[0])

    def open_in_browser(self) -> None:
        sel = self.panel.selected_rows()
        if sel:
            self.win.open_in_browser_review(sel[0].id)

    def export(self) -> None:
        path = ask_save_csv(self, self.ctx.paths.exports, self.export_name)
        if not path:
            return
        # On screen, "Protected" shows in Recommendation; spreadsheets get an explicit column.
        cols = [*self.columns, *([] if PROTECTED in self.columns else [PROTECTED])]
        rows = self.panel.visible_rows()

        def cell(c: Column, r: AccountRow) -> object:
            v = c.value(r)
            return c.display(v) if c.display and c.display is not fmt_age else v

        write_csv(path, [c.header for c in cols] + ["Reasons"],
                  ([cell(c, r) for c in cols] + [r.recommendation_reasons] for r in rows))
        self.win.notify(f"Exported {len(rows):,} rows to {path.name}")


class FollowingPage(AccountListPage):
    title = "Following"
    subtitle = "Everyone you follow, according to your latest import."
    columns = [USERNAME, FOLLOWS_BACK, FOLLOWED_ON, ACTIVITY, QUALITY, RECOMMENDATION]
    filters = [("All accounts you follow", None),
               ("Follow you back", lambda r: r.is_follower),
               ("Don't follow you back", lambda r: not r.is_follower),
               ("Protected", lambda r: r.protected)]
    export_name = "following.csv"


class NonFollowersPage(AccountListPage):
    title = "Non-Followers"
    subtitle = ("Accounts you follow that don't follow you back. “Unverifiable” means you "
                "checked and found a private profile with nothing dated: not proof of a bot.")
    columns = [USERNAME, FOLLOWED_ON, ACTIVITY, LAST_EVIDENCE, PROFILE, RECOMMENDATION, REVIEW]
    filters = [("All non-followers", None),
               ("Not protected", lambda r: not r.protected),
               ("Protected", lambda r: r.protected),
               ("Potentially inactive too", lambda r: r.activity_status == "potentially_inactive"),
               ("Unverifiable: private, nothing visible",
                lambda r: r.unverifiable and not r.protected),
               ("Not checked yet", lambda r: r.profile_observed_at is None)]
    export_name = "non_followers.csv"
    empty_title = "No non-followers"
    empty_text = ("Everyone you follow follows you back, according to your latest import, or "
                  "no data has been imported yet.")

    def rows(self) -> list[AccountRow]:
        return [r for r in super().rows() if not r.is_follower]


class ActivityPage(AccountListPage):
    title = "Activity Analysis"
    subtitle = ("Posts, Reels and Stories are judged separately, only from content you observed. "
                "Missing data is never treated as inactivity.")
    columns = [USERNAME, ACTIVITY,
               Column("Confidence", lambda r: r.activity_confidence, label, width=110),
               LAST_EVIDENCE,
               Column("Type", lambda r: r.last_activity_type, label, width=80),
               FOLLOWS_BACK]
    filters = [("All", None)] + [(label(s), (lambda r, v=s.value: r.activity_status == v))
                                 for s in ActivityStatus]
    export_name = "activity.csv"


class SuspiciousPage(AccountListPage):
    title = "Suspicious Accounts"
    subtitle = ("Explainable spam and bot indicators, separate from activity. A missing photo, "
                "few followers or no posts are never enough on their own.")
    columns = [USERNAME, QUALITY,
               Column("Score", lambda r: r.suspicion_score, lambda v: f"{v:g}", width=70,
                      align_right=True),
               Column("Indicators", lambda r: " · ".join(r.suspicion_reasons),
                      tooltip=lambda r: "\n".join(r.suspicion_reasons))]
    filters = [("All", None),
               ("Suspicious (any)", lambda r: r.suspicion_level in
                ("potentially_suspicious", "high_suspicion"))] + \
              [(label(s), (lambda r, v=s.value: r.suspicion_level == v)) for s in SuspicionLevel]
    export_name = "account_quality.csv"


__all__ = ["ActivityPage", "FollowingPage", "NonFollowersPage", "SuspiciousPage"]
