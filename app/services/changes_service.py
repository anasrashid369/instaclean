"""What changed between two imports: who followed or unfollowed you, and whom you followed or
unfollowed. Compares the two most recent imports that contained each list, in import order.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import select

from app.database.models import ImportSession, RelationshipSnapshot
from app.database.session import Database

FOLLOWERS = "followers"
FOLLOWING = "following"


@dataclass(frozen=True)
class ImportRef:
    id: int
    started_at: datetime
    source_name: str


@dataclass
class ListChange:
    kind: str
    before: ImportRef | None = None
    after: ImportRef | None = None
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)

    @property
    def comparable(self) -> bool:
        return self.before is not None and self.after is not None


@dataclass
class ChangeRow:
    username: str
    change: str  # new_follower | lost_follower | you_followed | you_unfollowed
    after: datetime


@dataclass
class ChangeSet:
    followers: ListChange
    following: ListChange

    def rows(self) -> list[ChangeRow]:
        out: list[ChangeRow] = []
        for lc, add, rem in ((self.followers, "new_follower", "lost_follower"),
                             (self.following, "you_followed", "you_unfollowed")):
            if not lc.comparable:
                continue
            assert lc.after is not None
            out += [ChangeRow(u, add, lc.after.started_at) for u in lc.added]
            out += [ChangeRow(u, rem, lc.after.started_at) for u in lc.removed]
        return out


class ChangesService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def latest(self) -> ChangeSet:
        return ChangeSet(self._compare(FOLLOWERS), self._compare(FOLLOWING))

    def _compare(self, kind: str) -> ListChange:
        with self.db.session() as s:
            snaps = s.execute(
                select(RelationshipSnapshot, ImportSession)
                .join(ImportSession, ImportSession.id == RelationshipSnapshot.import_id)
                .where(RelationshipSnapshot.kind == kind, ImportSession.status == "success")
                .order_by(ImportSession.id.desc()).limit(2)
            ).all()
            refs = [(ImportRef(imp.id, imp.started_at, imp.source_name), set(snap.usernames))
                    for snap, imp in snaps]
        change = ListChange(kind)
        if not refs:
            return change
        change.after = refs[0][0]
        if len(refs) < 2:
            return change
        change.before = refs[1][0]
        new, old = refs[0][1], refs[1][1]
        change.added = sorted(new - old)
        change.removed = sorted(old - new)
        return change
