"""Backup, restore and delete-all-data operations."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, text

from app.core.errors import DatabaseVersionError, InstaCleanError
from app.database.models import Account as AccountModel
from app.database.models import (
    AccountAssessment,
    ActivityObservation,
    CleanupHistory,
    ImportSession,
    PendingRequest,
    ProtectedAccount,
    RelationshipSnapshot,
    ReviewRecord,
)
from app.database.session import CURRENT_SCHEMA_VERSION, Database


def backup_database(db: Database, dest_dir: Path) -> Path:
    """Write a consistent online backup using SQLite's backup API."""
    if db.path is None:
        raise InstaCleanError("in-memory databases cannot be backed up")
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    dest = dest_dir / f"instaclean-backup-{stamp}.sqlite3"
    src = sqlite3.connect(db.path)
    try:
        dst = sqlite3.connect(dest)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return dest


def validate_backup(candidate: Path) -> int:
    """Return the schema version of a backup file or raise if it is not a valid backup."""
    if not candidate.is_file():
        raise InstaCleanError("backup file not found")
    with candidate.open("rb") as fh:
        if fh.read(16) != b"SQLite format 3\x00":
            raise InstaCleanError("selected file is not a SQLite database")
    conn = sqlite3.connect(f"file:{candidate.as_posix()}?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise InstaCleanError("backup failed integrity check")
        try:
            row = conn.execute(
                "SELECT value FROM schema_meta WHERE key='schema_version'"
            ).fetchone()
        except sqlite3.DatabaseError as exc:
            raise InstaCleanError("file is not an InstaClean backup") from exc
        if row is None:
            raise InstaCleanError("file is not an InstaClean backup")
        version = int(row[0])
    finally:
        conn.close()
    if version > CURRENT_SCHEMA_VERSION:
        raise DatabaseVersionError("backup was created by a newer InstaClean version")
    return version


def restore_database(db: Database, backup_file: Path, safety_dir: Path) -> Path:
    """Replace the live database with *backup_file*. A safety backup is taken first."""
    if db.path is None:
        raise InstaCleanError("in-memory databases cannot be restored")
    validate_backup(backup_file)
    safety = backup_database(db, safety_dir)
    db.dispose()
    src = sqlite3.connect(f"file:{backup_file.as_posix()}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(db.path)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    db.initialize()  # upgrade older backups
    return safety


def delete_all_data(db: Database, *, browser_profile: Path | None = None) -> None:
    """Remove every user record (schema stays). Optionally wipe the browser profile."""
    with db.session() as s:
        for model in (
            CleanupHistory,
            ReviewRecord,
            AccountAssessment,
            ActivityObservation,
            AccountModel,
            ProtectedAccount,
            PendingRequest,
            RelationshipSnapshot,
            ImportSession,
        ):
            s.execute(delete(model))
    with db.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.execute(text("VACUUM"))
    if browser_profile is not None and browser_profile.exists():
        shutil.rmtree(browser_profile, ignore_errors=True)
