"""SQLAlchemy ORM schema (schema version 1)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """Stores naive UTC in SQLite, always returns timezone-aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("naive datetimes are not allowed; use timezone-aware UTC")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    pass


class SchemaMeta(Base):
    __tablename__ = "schema_meta"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))


class ImportSession(Base):
    __tablename__ = "import_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    source_name: Mapped[str] = mapped_column(String(255))  # file/folder name only, never full path
    source_type: Mapped[str] = mapped_column(String(16))  # zip | directory | files
    status: Mapped[str] = mapped_column(String(16), default="running")  # success|failed|running
    followers_count: Mapped[int] = mapped_column(Integer, default=0)
    following_count: Mapped[int] = mapped_column(Integer, default=0)
    new_accounts: Mapped[int] = mapped_column(Integer, default=0)
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0)
    invalid_records: Mapped[int] = mapped_column(Integer, default=0)
    files_used: Mapped[list[str]] = mapped_column(JSON, default=list)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(255))

    # Relationship snapshot from the most recent import containing the list
    is_following: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    is_follower: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    followed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # when I followed them
    follower_since: Mapped[datetime | None] = mapped_column(UTCDateTime)  # when they followed me
    last_import_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_sessions.id", ondelete="SET NULL")
    )

    # Review workflow (denormalised current state; full trail in review_records)
    review_state: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    unfollowed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    # Latest manually observed profile snapshot (used by the suspicion engine)
    bio: Mapped[str | None] = mapped_column(Text)  # None = never checked, "" = checked & empty
    external_url: Mapped[str | None] = mapped_column(String(2048))
    has_profile_photo: Mapped[bool | None] = mapped_column(Boolean)
    follower_count: Mapped[int | None] = mapped_column(Integer)
    following_count: Mapped[int | None] = mapped_column(Integer)
    post_count: Mapped[int | None] = mapped_column(Integer)
    is_private: Mapped[bool | None] = mapped_column(Boolean)
    suspicion_flags: Mapped[list[str]] = mapped_column(JSON, default=list)
    profile_observed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    observations: Mapped[list[ActivityObservation]] = relationship(
        back_populates="account", cascade="all, delete-orphan", passive_deletes=True
    )
    assessment: Mapped[AccountAssessment | None] = relationship(
        back_populates="account", cascade="all, delete-orphan", passive_deletes=True,
        uselist=False,
    )


class ActivityObservation(Base):
    __tablename__ = "activity_observations"
    __table_args__ = (Index("ix_obs_account_type", "account_id", "content_type"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"))
    content_type: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[str] = mapped_column(String(16))
    content_at: Mapped[datetime | None] = mapped_column(UTCDateTime)  # date of the content seen
    observed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    confidence: Mapped[str] = mapped_column(String(8), default="medium")
    source: Mapped[str] = mapped_column(String(16), default="manual")
    note: Mapped[str | None] = mapped_column(Text)

    account: Mapped[Account] = relationship(back_populates="observations")


class AccountAssessment(Base):
    __tablename__ = "account_assessments"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    activity_status: Mapped[str] = mapped_column(String(32), index=True)
    activity_confidence: Mapped[str | None] = mapped_column(String(8))
    last_activity_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_activity_type: Mapped[str | None] = mapped_column(String(16))
    activity_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    suspicion_level: Mapped[str] = mapped_column(String(32), index=True)
    suspicion_score: Mapped[float] = mapped_column(Float, default=0.0)
    suspicion_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    category: Mapped[str] = mapped_column(String(32), index=True)
    actionable: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    recommendation_reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    engine_version: Mapped[str] = mapped_column(String(16))
    computed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    account: Mapped[Account] = relationship(back_populates="assessment")


class ProtectedAccount(Base):
    __tablename__ = "protected_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Not a FK: the whitelist may contain usernames that were never imported.
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    reason: Mapped[str | None] = mapped_column(String(255))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)


class ReviewRecord(Base):
    __tablename__ = "review_records"
    __table_args__ = (Index("ix_review_account_created", "account_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    username: Mapped[str] = mapped_column(String(30))  # snapshot
    action: Mapped[str] = mapped_column(String(16))
    previous_state: Mapped[str] = mapped_column(String(16))
    new_state: Mapped[str] = mapped_column(String(16))
    category: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class RelationshipSnapshot(Base):
    """The complete followers or following list of one import, for comparing imports."""

    __tablename__ = "relationship_snapshots"
    __table_args__ = (UniqueConstraint("import_id", "kind", name="uq_snapshot_import_kind"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("import_sessions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # followers | following
    usernames: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class PendingRequest(Base):
    """A follow request *you* sent that the other account had not accepted at export time."""

    __tablename__ = "pending_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | cancelled
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # False once a newer export no longer lists it (accepted, declined or withdrawn).
    in_latest_export: Mapped[bool] = mapped_column(Boolean, default=True)
    last_import_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class CleanupHistory(Base):
    __tablename__ = "cleanup_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="SET NULL")
    )
    username: Mapped[str] = mapped_column(String(30), index=True)  # snapshot
    action: Mapped[str] = mapped_column(String(32), default="unfollowed_manually")
    category: Mapped[str | None] = mapped_column(String(32))
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    completed_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    note: Mapped[str | None] = mapped_column(Text)
