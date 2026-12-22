"""Follow requests you sent that were still pending when the export was made.

Read-only with respect to Instagram: InstaClean lists them and records what *you* did. The
actual cancellation happens on Instagram, by you.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import PendingRequest
from app.database.session import Database
from app.importers.instagram_export import Relationship

PENDING = "pending"
CANCELLED = "cancelled"


@dataclass(frozen=True)
class PendingRow:
    id: int
    username: str
    requested_at: datetime | None
    status: str
    cancelled_at: datetime | None
    in_latest_export: bool


@dataclass(frozen=True)
class PendingSync:
    listed: int
    added: int
    resolved: int  # previously pending, absent from this export (accepted/declined/withdrawn)
    stale_cancelled: int  # marked cancelled by you, but this export still lists it


def _row(r: PendingRequest) -> PendingRow:
    return PendingRow(r.id, r.username, r.requested_at, r.status, r.cancelled_at,
                      r.in_latest_export)


def sync_pending(s: Session, pending: dict[str, Relationship], import_id: int) -> PendingSync:
    """Make the table mirror *pending* (one export's list), inside the caller's transaction."""
    existing = {r.username: r for r in s.scalars(select(PendingRequest))}
    added = stale = resolved = 0
    for username, rel in pending.items():
        row = existing.get(username)
        if row is None:
            row = PendingRequest(username=username, status=PENDING)
            s.add(row)
            added += 1
        elif row.status == CANCELLED:
            stale += 1  # the export may predate your cancellation; keep your record
        row.requested_at = rel.timestamp or row.requested_at
        row.in_latest_export = True
        row.last_import_id = import_id
    for username, row in existing.items():
        if username in pending:
            continue
        if row.status == PENDING:
            s.delete(row)  # no longer pending: nothing left for you to do
            resolved += 1
        else:
            row.in_latest_export = False  # your cancellation is now confirmed
    return PendingSync(len(pending), added, resolved, stale)


class PendingRequestService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def list(self) -> list[PendingRow]:
        """Newest request first; requests without a date go last."""
        with self.db.session() as s:
            rows = s.scalars(select(PendingRequest).order_by(
                PendingRequest.requested_at.is_(None),
                PendingRequest.requested_at.desc(),
                PendingRequest.username,
            ))
            return [_row(r) for r in rows]

    def counts(self) -> tuple[int, int]:
        """(still pending, marked cancelled)."""
        rows = self.list()
        return (sum(r.status == PENDING for r in rows), sum(r.status == CANCELLED for r in rows))

    def mark_cancelled(self, ids: Iterable[int]) -> int:
        return self._set(ids, CANCELLED)

    def undo(self, ids: Iterable[int]) -> int:
        return self._set(ids, PENDING)

    def _set(self, ids: Iterable[int], status: str) -> int:
        wanted = set(ids)
        if not wanted:
            return 0
        now = datetime.now(UTC)
        changed = 0
        with self.db.session() as s:
            for r in s.scalars(select(PendingRequest).where(PendingRequest.id.in_(wanted))):
                if r.status == status:
                    continue
                r.status = status
                r.cancelled_at = now if status == CANCELLED else None
                changed += 1
        return changed
