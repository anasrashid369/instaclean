"""Review queue and the approve → manual unfollow → confirm workflow.

Approval is *not* unfollowing. ``APPROVED`` only means "I intend to unfollow". The account
moves to ``COMPLETED`` only when the user explicitly confirms they unfollowed it themselves
on Instagram. Whitelist protection is re-checked inside every transaction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.core.enums import ReviewAction, ReviewState
from app.core.errors import InvalidTransitionError, NotFoundError, ProtectedAccountError
from app.database.models import (
    Account,
    AccountAssessment,
    CleanupHistory,
    ProtectedAccount,
    ReviewRecord,
)
from app.database.session import Database
from app.services.analysis_service import AnalysisService
from app.services.whitelist_service import WhitelistService

S = ReviewState
_TRANSITIONS: dict[ReviewAction, tuple[set[ReviewState], ReviewState | None]] = {
    ReviewAction.APPROVE: ({S.PENDING, S.SKIPPED, S.REJECTED}, S.APPROVED),
    ReviewAction.REJECT: ({S.PENDING, S.SKIPPED, S.APPROVED}, S.REJECTED),
    ReviewAction.SKIP: ({S.PENDING, S.SKIPPED}, S.SKIPPED),
    ReviewAction.RESET: ({S.APPROVED, S.REJECTED, S.SKIPPED}, S.PENDING),
    ReviewAction.COMPLETE: ({S.APPROVED}, S.COMPLETED),
}

_not_protected = ~exists().where(ProtectedAccount.username == Account.username)


@dataclass
class ReviewRecordView:
    id: int
    username: str
    action: str
    previous_state: str
    new_state: str
    category: str | None
    note: str | None
    created_at: datetime


@dataclass
class CleanupEntry:
    id: int
    username: str
    category: str | None
    reasons: list[str]
    approved_at: datetime | None
    completed_at: datetime
    note: str | None


class ReviewService:
    def __init__(self, db: Database, analysis: AnalysisService) -> None:
        self.db = db
        self.analysis = analysis

    # ---------------------------------------------------------------- queues
    def queue_account_ids(self, *, include_skipped: bool = True) -> list[int]:
        """Actionable, unprotected, undecided accounts ordered by priority."""
        states = [S.PENDING.value] + ([S.SKIPPED.value] if include_skipped else [])
        with self.db.session() as s:
            stmt = (
                select(Account.id)
                .join(AccountAssessment, AccountAssessment.account_id == Account.id)
                .where(
                    AccountAssessment.actionable.is_(True),
                    Account.is_following.is_(True),
                    Account.review_state.in_(states),
                    _not_protected,
                )
                .order_by(
                    (Account.review_state == S.SKIPPED.value).asc(),
                    AccountAssessment.priority.desc(),
                    Account.username,
                )
            )
            return list(s.scalars(stmt))

    def approved_account_ids(self) -> list[int]:
        """Approved and awaiting the user's manual unfollow."""
        with self.db.session() as s:
            stmt = (
                select(Account.id)
                .where(Account.review_state == S.APPROVED.value, _not_protected)
                .order_by(Account.username)
            )
            return list(s.scalars(stmt))

    # ---------------------------------------------------------------- actions
    def apply(
        self, account_id: int, action: ReviewAction, *, note: str | None = None,
        confirm_manual_unfollow: bool = False, protect_reason: str | None = None,
    ) -> ReviewState:
        with self.db.session() as s:
            acc = s.get(Account, account_id)
            if acc is None:
                raise NotFoundError("account not found")
            current = S(acc.review_state)
            protected = self._is_protected(s, acc.username)

            if action is ReviewAction.PROTECT:
                WhitelistService(self.db, self.analysis)._protect_in(
                    s, acc.username, protect_reason or "Protected during review", None
                )
                s.add(self._record(acc, action, current, S(acc.review_state), note))
                return S(acc.review_state)

            allowed, target = _TRANSITIONS[action]
            if current not in allowed or target is None:
                raise InvalidTransitionError(
                    f"cannot {action.value} an account that is {current.value}"
                )
            if protected and action in (ReviewAction.APPROVE, ReviewAction.COMPLETE):
                raise ProtectedAccountError(
                    f"@{acc.username} is protected and cannot be approved or cleaned up"
                )
            asmt = acc.assessment
            if action is ReviewAction.APPROVE and (asmt is None or not asmt.actionable):
                raise InvalidTransitionError("account is not currently recommended for cleanup")
            if action is ReviewAction.COMPLETE:
                if not confirm_manual_unfollow:
                    raise InvalidTransitionError(
                        "completion requires confirming you unfollowed manually on Instagram"
                    )
                approved_at = s.scalar(
                    select(ReviewRecord.created_at)
                    .where(ReviewRecord.account_id == acc.id,
                           ReviewRecord.action == ReviewAction.APPROVE.value)
                    .order_by(ReviewRecord.created_at.desc()).limit(1)
                )
                now = datetime.now(UTC)
                s.add(CleanupHistory(
                    account_id=acc.id, username=acc.username,
                    category=asmt.category if asmt else None,
                    reasons=list(asmt.recommendation_reasons) if asmt else [],
                    approved_at=approved_at, completed_at=now, note=note,
                ))
                acc.is_following = False
                acc.unfollowed_at = now

            acc.review_state = target.value
            s.add(self._record(acc, action, current, target, note))
            if action is ReviewAction.COMPLETE:
                self.analysis.recompute_in(s, [acc.id])
            return target

    @staticmethod
    def _is_protected(s: Session, username: str) -> bool:
        return s.scalar(
            select(ProtectedAccount.id).where(ProtectedAccount.username == username)
        ) is not None

    @staticmethod
    def _record(acc: Account, action: ReviewAction, prev: ReviewState, new: ReviewState,
                note: str | None) -> ReviewRecord:
        return ReviewRecord(
            account_id=acc.id, username=acc.username, action=action.value,
            previous_state=prev.value, new_state=new.value,
            category=acc.assessment.category if acc.assessment else None, note=note,
        )

    # ---------------------------------------------------------------- history
    def review_history(self, account_id: int | None = None, limit: int = 1000
                       ) -> list[ReviewRecordView]:
        with self.db.session() as s:
            stmt = select(ReviewRecord).order_by(ReviewRecord.created_at.desc(),
                                                 ReviewRecord.id.desc()).limit(limit)
            if account_id is not None:
                stmt = stmt.where(ReviewRecord.account_id == account_id)
            return [
                ReviewRecordView(r.id, r.username, r.action, r.previous_state, r.new_state,
                                 r.category, r.note, r.created_at)
                for r in s.scalars(stmt)
            ]

    def completed_count_since(self, since: datetime) -> int:
        """Manual unfollows confirmed at or after ``since`` (for pacing warnings)."""
        with self.db.session() as s:
            return s.scalar(
                select(func.count(CleanupHistory.id)).where(CleanupHistory.completed_at >= since)
            ) or 0

    def cleanup_history(self) -> list[CleanupEntry]:
        with self.db.session() as s:
            stmt = select(CleanupHistory).order_by(CleanupHistory.completed_at.desc())
            return [
                CleanupEntry(c.id, c.username, c.category, list(c.reasons or []),
                             c.approved_at, c.completed_at, c.note)
                for c in s.scalars(stmt)
            ]
