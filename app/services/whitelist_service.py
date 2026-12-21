"""Permanent protected-account whitelist."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.core.enums import ReviewAction, ReviewState
from app.core.normalize import normalize_username
from app.database.models import Account, ProtectedAccount, ReviewRecord
from app.database.session import Database
from app.services.analysis_service import AnalysisService
from app.services.export_service import write_csv

MAX_BULK_LINES = 50_000


@dataclass
class ProtectedEntry:
    id: int
    username: str
    reason: str | None
    note: str | None
    created_at: datetime
    known_account: bool


@dataclass
class BulkResult:
    added: int = 0
    updated: int = 0
    invalid: list[str] = field(default_factory=list)


class WhitelistService:
    def __init__(self, db: Database, analysis: AnalysisService) -> None:
        self.db = db
        self.analysis = analysis

    @staticmethod
    def _require(username: str) -> str:
        name = normalize_username(username)
        if name is None:
            raise ValueError(f"invalid Instagram username: {username!r}")
        return name

    def _protect_in(self, s, name: str, reason: str | None, note: str | None) -> bool:  # type: ignore[no-untyped-def]
        """Upsert inside a transaction. Returns True if newly added."""
        entry = s.scalar(select(ProtectedAccount).where(ProtectedAccount.username == name))
        added = entry is None
        if entry is None:
            entry = ProtectedAccount(username=name)
            s.add(entry)
        if reason is not None:
            entry.reason = reason.strip()[:255] or None
        if note is not None:
            entry.note = note.strip() or None
        acc = s.scalar(select(Account).where(Account.username == name))
        if acc is not None:
            if acc.review_state in (ReviewState.APPROVED.value, ReviewState.SKIPPED.value):
                # A pending approval must never survive protection.
                s.add(ReviewRecord(
                    account_id=acc.id, username=acc.username, action=ReviewAction.PROTECT.value,
                    previous_state=acc.review_state, new_state=ReviewState.PENDING.value,
                    category="protected", note="approval cancelled by protection",
                ))
                acc.review_state = ReviewState.PENDING.value
            self.analysis.recompute_in(s, [acc.id])
        return added

    def add(self, username: str, reason: str | None = None, note: str | None = None) -> bool:
        name = self._require(username)
        with self.db.session() as s:
            return self._protect_in(s, name, reason, note)

    def remove(self, username: str) -> bool:
        name = normalize_username(username)
        if name is None:
            return False
        with self.db.session() as s:
            entry = s.scalar(select(ProtectedAccount).where(ProtectedAccount.username == name))
            if entry is None:
                return False
            s.delete(entry)
            s.flush()
            acc = s.scalar(select(Account).where(Account.username == name))
            if acc is not None:
                self.analysis.recompute_in(s, [acc.id])
            return True

    def is_protected(self, username: str) -> bool:
        name = normalize_username(username)
        if name is None:
            return False
        with self.db.session() as s:
            return s.scalar(
                select(func.count()).where(ProtectedAccount.username == name)
            ) > 0

    def list(self, search: str | None = None) -> list[ProtectedEntry]:
        with self.db.session() as s:
            stmt = select(ProtectedAccount).order_by(ProtectedAccount.username)
            if search:
                term = f"%{search.strip().lower()}%"
                stmt = stmt.where(
                    ProtectedAccount.username.like(term)
                    | func.lower(func.coalesce(ProtectedAccount.reason, "")).like(term)
                    | func.lower(func.coalesce(ProtectedAccount.note, "")).like(term)
                )
            known = set(s.scalars(select(Account.username)))
            return [
                ProtectedEntry(p.id, p.username, p.reason, p.note, p.created_at,
                               p.username in known)
                for p in s.scalars(stmt)
            ]

    def bulk_import_text(self, text: str, default_reason: str | None = None) -> BulkResult:
        """Accepts one username per line, or CSV rows ``username,reason[,note]``."""
        result = BulkResult()
        rows = list(csv.reader(io.StringIO(text)))[:MAX_BULK_LINES]
        with self.db.session() as s:
            for i, row in enumerate(rows):
                cells = [c.strip() for c in row]
                if not cells or not cells[0] or cells[0].startswith("#"):
                    continue
                if i == 0 and cells[0].lower() == "username":
                    continue
                name = normalize_username(cells[0])
                if name is None:
                    result.invalid.append(cells[0][:60])
                    continue
                reason = cells[1] if len(cells) > 1 and cells[1] else default_reason
                note = cells[2] if len(cells) > 2 and cells[2] else None
                if self._protect_in(s, name, reason, note):
                    result.added += 1
                else:
                    result.updated += 1
        return result

    def bulk_import_file(self, path: Path, default_reason: str | None = None) -> BulkResult:
        if path.stat().st_size > 10 * 1024 * 1024:
            raise ValueError("file too large for a whitelist import")
        return self.bulk_import_text(path.read_text(encoding="utf-8-sig"), default_reason)

    def export_csv(self, path: Path) -> int:
        entries = self.list()
        return write_csv(
            path, ["username", "reason", "note", "added_at"],
            ([e.username, e.reason, e.note, e.created_at] for e in entries),
        )
