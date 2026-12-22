"""Engine/session management and schema versioning."""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.errors import DatabaseVersionError
from app.database.models import Base, PendingRequest, SchemaMeta

log = logging.getLogger(__name__)

CURRENT_SCHEMA_VERSION = 2


def _migrate_to_v1(session: Session) -> None:
    Base.metadata.create_all(session.connection())


def _migrate_to_v2(session: Session) -> None:
    """v2: pending follow requests you sent."""
    Base.metadata.create_all(session.connection(), tables=[PendingRequest.__table__])


# version -> migration that upgrades from (version - 1). Append-only.
MIGRATIONS: dict[int, Callable[[Session], None]] = {1: _migrate_to_v1, 2: _migrate_to_v2}


class Database:
    """Owns the SQLAlchemy engine. ``path=None`` gives an in-memory database (tests)."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        if path is None:
            self.engine: Engine = create_engine(
                "sqlite://",
                connect_args={"check_same_thread": False},
                poolclass=StaticPool,
            )
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(
                f"sqlite:///{path.as_posix()}",
                connect_args={"check_same_thread": False, "timeout": 30},
            )
        event.listen(self.engine, "connect", self._on_connect)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @staticmethod
    def _on_connect(dbapi_conn, _record) -> None:  # type: ignore[no-untyped-def]
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.close()

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Transactional scope: commit on success, roll back on any exception."""
        s = self._sessions()
        try:
            yield s
            s.commit()
        except BaseException:
            s.rollback()
            raise
        finally:
            s.close()

    def schema_version(self) -> int:
        from sqlalchemy import inspect

        if not inspect(self.engine).has_table("schema_meta"):
            return 0
        with self.session() as s:
            row = s.scalar(select(SchemaMeta).where(SchemaMeta.key == "schema_version"))
            return int(row.value) if row else 0

    def initialize(self) -> Database:
        """Create or upgrade the schema. Each migration step runs in its own transaction."""
        version = self.schema_version()
        if version > CURRENT_SCHEMA_VERSION:
            raise DatabaseVersionError(
                f"Database schema v{version} is newer than this app supports "
                f"(v{CURRENT_SCHEMA_VERSION}). Update InstaClean."
            )
        for target in range(version + 1, CURRENT_SCHEMA_VERSION + 1):
            with self.session() as s:
                MIGRATIONS[target](s)
                Base.metadata.create_all(s.connection(), tables=[SchemaMeta.__table__])
                s.merge(SchemaMeta(key="schema_version", value=str(target)))
            log.info("database migrated to schema v%d", target)
        return self

    def dispose(self) -> None:
        self.engine.dispose()
