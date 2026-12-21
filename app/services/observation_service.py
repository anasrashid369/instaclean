"""Records user-made observations from manual or browser-assisted profile inspection."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from app.core.errors import NotFoundError
from app.core.schemas import ActivityObservationInput, ProfileObservationInput
from app.database.models import Account, ActivityObservation
from app.database.session import Database
from app.services.analysis_service import AnalysisService


@dataclass
class ObservationView:
    id: int
    content_type: str
    evidence: str
    content_at: datetime | None
    observed_at: datetime
    confidence: str
    source: str
    note: str | None


class ObservationService:
    def __init__(self, db: Database, analysis: AnalysisService) -> None:
        self.db = db
        self.analysis = analysis

    def record_inspection(
        self,
        account_id: int,
        activity: Sequence[ActivityObservationInput] = (),
        profile: ProfileObservationInput | None = None,
    ) -> None:
        """Store one inspection atomically and refresh the account's assessment."""
        with self.db.session() as s:
            acc = s.get(Account, account_id)
            if acc is None:
                raise NotFoundError("account not found")
            for item in activity:
                s.add(ActivityObservation(
                    account_id=acc.id, content_type=item.content_type.value,
                    evidence=item.evidence.value, content_at=item.content_at,
                    observed_at=item.observed_at, confidence=item.confidence.value,
                    source=item.source.value, note=item.note,
                ))
            if profile is not None:
                if profile.bio is not None:
                    acc.bio = profile.bio
                if profile.external_url is not None or profile.bio is not None:
                    acc.external_url = profile.external_url
                for attr in ("has_profile_photo", "follower_count", "following_count",
                             "post_count", "is_private"):
                    value = getattr(profile, attr)
                    if value is not None:
                        setattr(acc, attr, value)
                acc.suspicion_flags = sorted(f.value for f in profile.flags)
                acc.profile_observed_at = profile.observed_at
            self.analysis.recompute_in(s, [acc.id])

    def list_for(self, account_id: int) -> list[ObservationView]:
        with self.db.session() as s:
            stmt = (
                select(ActivityObservation)
                .where(ActivityObservation.account_id == account_id)
                .order_by(ActivityObservation.observed_at.desc())
            )
            return [
                ObservationView(o.id, o.content_type, o.evidence, o.content_at, o.observed_at,
                                o.confidence, o.source, o.note)
                for o in s.scalars(stmt)
            ]

    def delete(self, observation_id: int) -> None:
        with self.db.session() as s:
            obs = s.get(ActivityObservation, observation_id)
            if obs is None:
                return
            account_id = obs.account_id
            s.delete(obs)
            s.flush()
            self.analysis.recompute_in(s, [account_id])
