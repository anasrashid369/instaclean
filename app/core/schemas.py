"""Validated inputs crossing the UI → service boundary."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import (
    Confidence,
    ContentType,
    EvidenceKind,
    ObservationSource,
    SuspicionFlag,
)

_FUTURE_TOLERANCE = timedelta(hours=1)


def _aware(v: datetime | None) -> datetime | None:
    if v is None:
        return None
    if v.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    return v.astimezone(UTC)


class ActivityObservationInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_type: ContentType
    evidence: EvidenceKind
    content_at: datetime | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    confidence: Confidence = Confidence.MEDIUM
    source: ObservationSource = ObservationSource.MANUAL
    note: str | None = Field(default=None, max_length=2000)

    @field_validator("content_at", "observed_at")
    @classmethod
    def _tz(cls, v: datetime | None) -> datetime | None:
        return _aware(v)

    @model_validator(mode="after")
    def _consistency(self) -> ActivityObservationInput:
        if self.evidence is EvidenceKind.CONTENT_SEEN and self.content_at is None:
            raise ValueError("content_seen observations need the content date")
        if self.evidence is EvidenceKind.NONE_VISIBLE and self.content_at is not None:
            raise ValueError("none_visible observations cannot have a content date")
        if self.content_at and self.content_at > self.observed_at + _FUTURE_TOLERANCE:
            raise ValueError("content cannot be dated after the observation")
        if self.observed_at > datetime.now(UTC) + _FUTURE_TOLERANCE:
            raise ValueError("observation time cannot be in the future")
        return self

    @classmethod
    def seen_days_ago(
        cls, content_type: ContentType, days: int, *, now: datetime | None = None, **kw: object
    ) -> ActivityObservationInput:
        now = now or datetime.now(UTC)
        return cls(
            content_type=content_type, evidence=EvidenceKind.CONTENT_SEEN,
            content_at=now - timedelta(days=days), observed_at=now, **kw,  # type: ignore[arg-type]
        )

    @classmethod
    def none_visible(
        cls, content_type: ContentType, *, now: datetime | None = None, **kw: object
    ) -> ActivityObservationInput:
        return cls(
            content_type=content_type, evidence=EvidenceKind.NONE_VISIBLE,
            observed_at=now or datetime.now(UTC), **kw,  # type: ignore[arg-type]
        )


class ProfileObservationInput(BaseModel):
    """A manual snapshot of the public profile. ``None`` means "not checked"."""

    model_config = ConfigDict(frozen=True)

    bio: str | None = Field(default=None, max_length=1000)
    external_url: str | None = Field(default=None, max_length=2048)
    has_profile_photo: bool | None = None
    follower_count: int | None = Field(default=None, ge=0)
    following_count: int | None = Field(default=None, ge=0)
    post_count: int | None = Field(default=None, ge=0)
    is_private: bool | None = None
    flags: frozenset[SuspicionFlag] = frozenset()
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("observed_at")
    @classmethod
    def _tz(cls, v: datetime) -> datetime | None:
        return _aware(v)

    @field_validator("external_url")
    @classmethod
    def _strip_url(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        return v or None
