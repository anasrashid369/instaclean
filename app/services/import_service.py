"""Persists a parsed Instagram export as a relationship snapshot."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from app.core.enums import ReviewState
from app.core.errors import ExportImportError
from app.database.models import Account, ImportSession, RelationshipSnapshot
from app.database.session import Database
from app.importers.instagram_export import ParsedExport, parse_export
from app.services.analysis_service import AnalysisService
from app.services.pending_service import sync_pending

log = logging.getLogger(__name__)


@dataclass
class ImportReport:
    session_id: int
    status: str
    followers: int = 0
    following: int = 0
    non_followers: int = 0
    new_accounts: int = 0
    duplicates_removed: int = 0
    invalid_records: int = 0
    pending_requests: int | None = None  # None = export had no pending-requests file
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == "success"


def _source_label(paths: list[Path]) -> tuple[str, str]:
    if len(paths) == 1 and paths[0].is_dir():
        return paths[0].name, "directory"
    if len(paths) == 1 and paths[0].suffix.lower() == ".zip":
        return paths[0].name, "zip"
    return ", ".join(p.name for p in paths)[:255], "files"


class ImportService:
    def __init__(self, db: Database, analysis: AnalysisService) -> None:
        self.db = db
        self.analysis = analysis

    def import_paths(self, paths: Path | list[Path]) -> ImportReport:
        path_list = [paths] if isinstance(paths, Path) else list(paths)
        name, kind = _source_label(path_list)
        with self.db.session() as s:
            sess = ImportSession(source_name=name, source_type=kind, status="running")
            s.add(sess)
            s.flush()
            session_id = sess.id
        try:
            parsed = parse_export(path_list)
        except ExportImportError as exc:
            self._fail(session_id, str(exc))
            log.info("import %d failed: %s", session_id, type(exc).__name__)
            return ImportReport(session_id, "failed", error=str(exc))
        except Exception as exc:
            self._fail(session_id, f"unexpected error: {type(exc).__name__}")
            raise
        return self._persist(session_id, parsed)

    def _fail(self, session_id: int, message: str) -> None:
        with self.db.session() as s:
            sess = s.get(ImportSession, session_id)
            if sess:
                sess.status = "failed"
                sess.error = message
                sess.finished_at = datetime.now(UTC)

    def _persist(self, session_id: int, parsed: ParsedExport) -> ImportReport:
        warnings = list(parsed.warnings)
        with self.db.session() as s:
            existing = {a.username: a for a in s.scalars(select(Account))}
            new_count = 0

            def get(username: str) -> Account:
                nonlocal new_count
                acc = existing.get(username)
                if acc is None:
                    acc = Account(username=username, review_state=ReviewState.PENDING.value,
                                  is_following=False, is_follower=False, suspicion_flags=[])
                    s.add(acc)
                    existing[username] = acc
                    new_count += 1
                return acc

            stale_completed = 0
            if parsed.has_following:
                for username, rel in parsed.following.items():
                    acc = get(username)
                    if acc.review_state == ReviewState.COMPLETED.value:
                        refollowed = (
                            rel.timestamp is not None and acc.unfollowed_at is not None
                            and rel.timestamp > acc.unfollowed_at
                        )
                        if refollowed:
                            acc.review_state = ReviewState.PENDING.value
                            acc.unfollowed_at = None
                        else:
                            stale_completed += 1
                    acc.is_following = True
                    acc.followed_at = rel.timestamp or acc.followed_at
                    acc.last_import_id = session_id
                for username, acc in existing.items():
                    if username not in parsed.following:
                        acc.is_following = False
            if parsed.has_followers:
                for username, rel in parsed.followers.items():
                    acc = get(username)
                    acc.is_follower = True
                    acc.follower_since = rel.timestamp or acc.follower_since
                    acc.last_import_id = session_id
                for username, acc in existing.items():
                    if username not in parsed.followers:
                        acc.is_follower = False
            if stale_completed:
                warnings.append(
                    f"{stale_completed} account(s) you marked as unfollowed still appear in "
                    "this export's following list (the export may predate the unfollow); "
                    "they stay out of the review queue."
                )

            if parsed.has_following:
                s.add(RelationshipSnapshot(import_id=session_id, kind="following",
                                           usernames=sorted(parsed.following)))
            if parsed.has_followers:
                s.add(RelationshipSnapshot(import_id=session_id, kind="followers",
                                           usernames=sorted(parsed.followers)))

            pending_count: int | None = None
            if parsed.has_pending:
                sync = sync_pending(s, parsed.pending, session_id)
                pending_count = sync.listed
                if sync.stale_cancelled:
                    warnings.append(
                        f"{sync.stale_cancelled} follow request(s) you marked as cancelled are "
                        "still listed as pending in this export (it may predate the "
                        "cancellation); they keep your 'cancelled' mark."
                    )

            self.analysis.recompute_in(s)

            following = sum(1 for a in existing.values() if a.is_following)
            followers = sum(1 for a in existing.values() if a.is_follower)
            non_followers = sum(
                1 for a in existing.values() if a.is_following and not a.is_follower
            )

            sess = s.get(ImportSession, session_id)
            assert sess is not None
            sess.status = "success"
            sess.finished_at = datetime.now(UTC)
            sess.followers_count = len(parsed.followers)
            sess.following_count = len(parsed.following)
            sess.new_accounts = new_count
            sess.duplicates_removed = parsed.duplicates_removed
            sess.invalid_records = parsed.invalid_records
            sess.files_used = parsed.files_used
            sess.warnings = warnings
        log.info("import %d ok: %d following, %d followers, %d new",
                 session_id, following, followers, new_count)
        return ImportReport(
            session_id, "success", followers=len(parsed.followers),
            following=len(parsed.following), non_followers=non_followers,
            new_accounts=new_count, duplicates_removed=parsed.duplicates_removed,
            invalid_records=parsed.invalid_records, pending_requests=pending_count,
            warnings=warnings,
        )
