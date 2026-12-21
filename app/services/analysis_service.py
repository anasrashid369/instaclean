"""Runs the activity, suspicion and decision engines and persists assessments."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import AppSettings
from app.core.enums import Confidence, ContentType, EvidenceKind
from app.database.models import (
    Account,
    AccountAssessment,
    ActivityObservation,
    ProtectedAccount,
)
from app.database.session import Database
from app.services.activity import ActivityEvidence, classify_activity
from app.services.decision_engine import ENGINE_VERSION, RelationshipFacts, decide
from app.services.suspicion import ProfileEvidence, assess_suspicion, flags_from_strings


def to_evidence(o: ActivityObservation) -> ActivityEvidence:
    return ActivityEvidence(
        content_type=ContentType(o.content_type),
        evidence=EvidenceKind(o.evidence),
        observed_at=o.observed_at,
        content_at=o.content_at,
        confidence=Confidence(o.confidence),
    )


def to_profile(a: Account) -> ProfileEvidence:
    return ProfileEvidence(
        username=a.username, bio=a.bio, external_url=a.external_url,
        has_profile_photo=a.has_profile_photo, follower_count=a.follower_count,
        following_count=a.following_count, post_count=a.post_count,
        flags=flags_from_strings(a.suspicion_flags or []),
        profile_observed_at=a.profile_observed_at,
    )


class AnalysisService:
    def __init__(
        self,
        db: Database,
        settings: Callable[[], AppSettings],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock

    def recompute(self, account_ids: Iterable[int] | None = None) -> int:
        with self.db.session() as s:
            return self.recompute_in(s, account_ids)

    def recompute_in(self, s: Session, account_ids: Iterable[int] | None = None) -> int:
        """Recompute within an existing transaction (keeps decisions atomic with writes)."""
        s.flush()
        cfg = self.settings()
        now = self.clock()
        stmt = select(Account)
        ids = None if account_ids is None else list(account_ids)
        if ids is not None:
            if not ids:
                return 0
            stmt = stmt.where(Account.id.in_(ids))
        accounts = list(s.scalars(stmt))
        if not accounts:
            return 0
        acc_ids = [a.id for a in accounts]
        protected = {p.username: p.reason for p in s.scalars(select(ProtectedAccount))}

        obs_by_account: dict[int, list[ActivityEvidence]] = defaultdict(list)
        existing: dict[int, AccountAssessment] = {}
        for chunk_start in range(0, len(acc_ids), 900):  # stay below SQLite variable limit
            chunk = acc_ids[chunk_start:chunk_start + 900]
            for o in s.scalars(
                select(ActivityObservation).where(ActivityObservation.account_id.in_(chunk))
            ):
                obs_by_account[o.account_id].append(to_evidence(o))
            for asmt in s.scalars(
                select(AccountAssessment).where(AccountAssessment.account_id.in_(chunk))
            ):
                existing[asmt.account_id] = asmt

        for a in accounts:
            activity = classify_activity(
                obs_by_account.get(a.id, []), now=now,
                threshold_days=cfg.inactivity_threshold_days,
                freshness_days=cfg.observation_freshness_days,
            )
            suspicion = assess_suspicion(to_profile(a))
            is_protected = a.username in protected
            rec = decide(
                RelationshipFacts(a.is_following, a.is_follower), activity, suspicion,
                protected=is_protected, protected_reason=protected.get(a.username),
            )
            asmt = existing.get(a.id)
            if asmt is None:
                asmt = AccountAssessment(account_id=a.id)
                s.add(asmt)
            asmt.activity_status = activity.status.value
            asmt.activity_confidence = activity.confidence.value if activity.confidence else None
            asmt.last_activity_at = activity.last_activity_at
            asmt.last_activity_type = (
                activity.last_activity_type.value if activity.last_activity_type else None
            )
            asmt.activity_reasons = activity.reasons
            asmt.suspicion_level = suspicion.level.value
            asmt.suspicion_score = suspicion.score
            asmt.suspicion_reasons = suspicion.reasons
            asmt.category = rec.category.value
            asmt.actionable = rec.actionable
            asmt.tags = rec.tags
            asmt.recommendation_reasons = rec.reasons
            asmt.priority = rec.priority
            asmt.engine_version = ENGINE_VERSION
            asmt.computed_at = now
        return len(accounts)
