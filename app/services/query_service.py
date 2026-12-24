"""Read models for the UI: account rows, dashboard statistics and import history."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select

from app.database.models import (
    Account,
    AccountAssessment,
    CleanupHistory,
    ImportSession,
    PendingRequest,
    ProtectedAccount,
    ReviewRecord,
)
from app.database.session import Database
from app.services.suspicion import ProfileEvidence, weak_signals

UNVERIFIABLE_ACTIVITY = ("unknown", "insufficient_evidence")
FLAGGED_SUSPICION = ("potentially_suspicious", "high_suspicion")


@dataclass
class AccountRow:
    id: int
    username: str
    display_name: str | None
    is_following: bool
    is_follower: bool
    followed_at: datetime | None
    review_state: str
    protected: bool
    activity_status: str = "unknown"
    activity_confidence: str | None = None
    last_activity_at: datetime | None = None
    last_activity_type: str | None = None
    activity_reasons: list[str] = field(default_factory=list)
    suspicion_level: str = "insufficient_evidence"
    suspicion_score: float = 0.0
    suspicion_reasons: list[str] = field(default_factory=list)
    category: str = "insufficient_evidence"
    actionable: bool = False
    priority: int = 0
    recommendation_reasons: list[str] = field(default_factory=list)
    bio: str | None = None
    external_url: str | None = None
    profile_observed_at: datetime | None = None
    is_private: bool | None = None
    post_count: int | None = None
    has_profile_photo: bool | None = None
    follower_count: int | None = None
    following_count: int | None = None

    @property
    def follows_back(self) -> bool:
        return self.is_follower

    @property
    def weak_signals(self) -> list[str]:
        return weak_signals(ProfileEvidence(
            username=self.username, has_profile_photo=self.has_profile_photo,
            follower_count=self.follower_count, following_count=self.following_count,
            post_count=self.post_count))

    @property
    def unverifiable(self) -> bool:
        """You follow it, it doesn't follow back, you checked the profile and it is private with
        nothing dated visible, and nothing strong flagged it. Activity can't be verified, which
        is not the same as inactive or bot: it is a group for *you* to decide on."""
        return (self.is_following and not self.is_follower and self.is_private is True
                and self.profile_observed_at is not None
                and self.activity_status in UNVERIFIABLE_ACTIVITY
                and self.suspicion_level not in FLAGGED_SUSPICION)

    def profile_summary(self) -> str:
        if self.profile_observed_at is None:
            return "Not checked"
        parts = ["Private" if self.is_private else "Public" if self.is_private is False else ""]
        if self.post_count is not None:
            parts.append(f"{self.post_count} post{'s' if self.post_count != 1 else ''}")
        parts += [s for s in self.weak_signals if s != "no posts"]
        return " · ".join(p for p in parts if p) or "Checked"


@dataclass
class DashboardStats:
    following: int = 0
    followers: int = 0
    mutual: int = 0
    non_followers: int = 0
    fans: int = 0  # follow you, you don't follow them
    protected: int = 0
    activity: Counter[str] = field(default_factory=Counter)
    suspicion: Counter[str] = field(default_factory=Counter)
    categories: Counter[str] = field(default_factory=Counter)
    review_states: Counter[str] = field(default_factory=Counter)
    queue_size: int = 0
    awaiting_manual_unfollow: int = 0
    cleanups_completed: int = 0
    last_import_at: datetime | None = None
    last_import_source: str | None = None
    imports: int = 0


@dataclass(frozen=True)
class Event:
    """A real, recorded application event for the dashboard's activity feed."""

    at: datetime
    kind: str  # import, import_failed, a review action, protect or cancel_request
    text: str
    tone: str  # see theme.TONES


_REVIEW_TEXT = {
    "approve": ("Approved @{u} for manual unfollow", "info"),
    "complete": ("Recorded your manual unfollow of @{u}", "positive"),
    "reject": ("Kept @{u} (recommendation rejected)", "neutral"),
    "skip": ("Skipped @{u} for now", "neutral"),
    "reset": ("Returned @{u} to the review queue", "neutral"),
}


@dataclass
class ImportHistoryRow:
    id: int
    started_at: datetime
    source_name: str
    source_type: str
    status: str
    following: int
    followers: int
    new_accounts: int
    duplicates_removed: int
    invalid_records: int
    warnings: list[str]
    error: str | None


class QueryService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def accounts(self, ids: Iterable[int] | None = None, *, following_only: bool = False
                 ) -> list[AccountRow]:
        with self.db.session() as s:
            protected = set(s.scalars(select(ProtectedAccount.username)))
            stmt = select(Account, AccountAssessment).outerjoin(
                AccountAssessment, AccountAssessment.account_id == Account.id
            )
            id_list = None if ids is None else list(ids)
            if id_list is not None:
                stmt = stmt.where(Account.id.in_(id_list))
            if following_only:
                stmt = stmt.where(Account.is_following.is_(True))
            rows: list[AccountRow] = []
            for a, asmt in s.execute(stmt.order_by(Account.username)):
                row = AccountRow(
                    a.id, a.username, a.display_name, a.is_following, a.is_follower,
                    a.followed_at, a.review_state, a.username in protected,
                    bio=a.bio, external_url=a.external_url,
                    profile_observed_at=a.profile_observed_at, is_private=a.is_private,
                    post_count=a.post_count, has_profile_photo=a.has_profile_photo,
                    follower_count=a.follower_count, following_count=a.following_count,
                )
                if asmt is not None:
                    row.activity_status = asmt.activity_status
                    row.activity_confidence = asmt.activity_confidence
                    row.last_activity_at = asmt.last_activity_at
                    row.last_activity_type = asmt.last_activity_type
                    row.activity_reasons = list(asmt.activity_reasons or [])
                    row.suspicion_level = asmt.suspicion_level
                    row.suspicion_score = asmt.suspicion_score
                    row.suspicion_reasons = list(asmt.suspicion_reasons or [])
                    row.category = asmt.category
                    row.actionable = asmt.actionable
                    row.priority = asmt.priority
                    row.recommendation_reasons = list(asmt.recommendation_reasons or [])
                rows.append(row)
            if id_list is not None:  # preserve caller's ordering (queue priority)
                order = {i: n for n, i in enumerate(id_list)}
                rows.sort(key=lambda r: order.get(r.id, 0))
            return rows

    def account(self, account_id: int) -> AccountRow | None:
        rows = self.accounts([account_id])
        return rows[0] if rows else None

    def non_follower_usernames(self) -> list[str]:
        with self.db.session() as s:
            return list(s.scalars(
                select(Account.username)
                .where(Account.is_following.is_(True), Account.is_follower.is_(False))
                .order_by(Account.username)
            ))

    def dashboard(self, queue_size: int = 0, awaiting: int = 0) -> DashboardStats:
        st = DashboardStats(queue_size=queue_size, awaiting_manual_unfollow=awaiting)
        with self.db.session() as s:
            for following, follower, state in s.execute(
                select(Account.is_following, Account.is_follower, Account.review_state)
            ):
                st.following += following
                st.followers += follower
                st.mutual += following and follower
                st.non_followers += following and not follower
                st.fans += follower and not following
                st.review_states[state] += 1
            for act, sus, cat in s.execute(
                select(AccountAssessment.activity_status, AccountAssessment.suspicion_level,
                       AccountAssessment.category)
                .join(Account, Account.id == AccountAssessment.account_id)
                .where(Account.is_following.is_(True))
            ):
                st.activity[act] += 1
                st.suspicion[sus] += 1
                st.categories[cat] += 1
            st.protected = s.scalar(select(func.count(ProtectedAccount.id))) or 0
            st.cleanups_completed = s.scalar(select(func.count(CleanupHistory.id))) or 0
            st.imports = s.scalar(
                select(func.count(ImportSession.id)).where(ImportSession.status == "success")
            ) or 0
            last = s.scalar(
                select(ImportSession).where(ImportSession.status == "success")
                .order_by(ImportSession.started_at.desc()).limit(1)
            )
            if last:
                st.last_import_at = last.finished_at or last.started_at
                st.last_import_source = last.source_name
        return st

    def recent_events(self, limit: int = 12) -> list[Event]:
        """Newest first, merged from imports, review actions, protection and pending requests.
        (Protect actions come from the whitelist table, so each appears once.)"""
        events: list[Event] = []
        with self.db.session() as s:
            for i in s.scalars(select(ImportSession).where(ImportSession.status != "running")
                               .order_by(ImportSession.started_at.desc()).limit(limit)):
                when = i.finished_at or i.started_at
                if i.status == "success":
                    events.append(Event(when, "import", f"Imported {i.source_name}: "
                                        f"{i.following_count:,} following, "
                                        f"{i.followers_count:,} followers", "positive"))
                else:
                    events.append(Event(when, "import_failed",
                                        f"Import failed: {i.source_name}", "danger"))
            for r in s.scalars(select(ReviewRecord).where(ReviewRecord.action != "protect")
                               .order_by(ReviewRecord.created_at.desc()).limit(limit)):
                text, tone = _REVIEW_TEXT.get(r.action, ("{u}: " + r.action, "neutral"))
                events.append(Event(r.created_at, r.action, text.format(u=r.username), tone))
            for pa in s.scalars(select(ProtectedAccount)
                                .order_by(ProtectedAccount.created_at.desc()).limit(limit)):
                events.append(Event(pa.created_at, "protect", f"Protected @{pa.username}",
                                    "neutral"))
            cancelled = PendingRequest.cancelled_at
            for pr in s.scalars(select(PendingRequest).where(cancelled.is_not(None))
                                .order_by(cancelled.desc()).limit(limit)):
                assert pr.cancelled_at is not None
                events.append(Event(pr.cancelled_at, "cancel_request",
                                    f"Marked the follow request to @{pr.username} as cancelled",
                                    "neutral"))
        events.sort(key=lambda e: e.at, reverse=True)
        return events[:limit]

    def import_history(self) -> list[ImportHistoryRow]:
        with self.db.session() as s:
            return [
                ImportHistoryRow(i.id, i.started_at, i.source_name, i.source_type, i.status,
                                 i.following_count, i.followers_count, i.new_accounts,
                                 i.duplicates_removed, i.invalid_records,
                                 list(i.warnings or []), i.error)
                for i in s.scalars(select(ImportSession).order_by(ImportSession.started_at.desc()))
            ]
