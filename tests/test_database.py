import sqlite3
from datetime import datetime

import pytest
from sqlalchemy.exc import IntegrityError

from app.context import AppContext
from app.core.errors import DatabaseVersionError, InstaCleanError
from app.database import CURRENT_SCHEMA_VERSION, Database
from app.database.maintenance import (
    backup_database,
    delete_all_data,
    restore_database,
    validate_backup,
)
from app.database.models import Account, ProtectedAccount
from tests.conftest import make_zip


def test_schema_version_recorded(tmp_path):
    db = Database(tmp_path / "x.sqlite3").initialize()
    assert db.schema_version() == CURRENT_SCHEMA_VERSION
    db.initialize()  # idempotent
    db.dispose()


def test_newer_schema_is_refused(tmp_path):
    p = tmp_path / "x.sqlite3"
    db = Database(p).initialize()
    db.dispose()
    con = sqlite3.connect(p)
    con.execute("UPDATE schema_meta SET value='999' WHERE key='schema_version'")
    con.commit()
    con.close()
    with pytest.raises(DatabaseVersionError):
        Database(p).initialize()


def test_unique_username_constraint(ctx):
    with pytest.raises(IntegrityError), ctx.db.session() as s:
        s.add_all([Account(username="dup"), Account(username="dup")])


def test_transaction_rolls_back(ctx):
    with pytest.raises(RuntimeError), ctx.db.session() as s:
        s.add(ProtectedAccount(username="ghost"))
        s.flush()
        raise RuntimeError("boom")
    assert not ctx.whitelist.is_protected("ghost")


def test_naive_datetime_rejected(ctx):
    with pytest.raises(Exception, match="naive"), ctx.db.session() as s:
        s.add(Account(username="t", followed_at=datetime(2024, 1, 1)))


def test_backup_restore_roundtrip(file_ctx: AppContext, tmp_path):
    file_ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["a", "b"], ["a"]))
    file_ctx.whitelist.add("a")
    backup = backup_database(file_ctx.db, file_ctx.paths.backups)
    assert validate_backup(backup) == CURRENT_SCHEMA_VERSION
    delete_all_data(file_ctx.db)
    assert file_ctx.queries.accounts() == []
    safety = restore_database(file_ctx.db, backup, file_ctx.paths.backups)
    assert safety.exists()
    assert {r.username for r in file_ctx.queries.accounts()} == {"a", "b"}
    assert file_ctx.whitelist.is_protected("a")


def test_restore_rejects_non_backups(file_ctx, tmp_path):
    junk = tmp_path / "junk.sqlite3"
    junk.write_bytes(b"not a database at all")
    with pytest.raises(InstaCleanError):
        restore_database(file_ctx.db, junk, file_ctx.paths.backups)
    other = tmp_path / "other.sqlite3"
    con = sqlite3.connect(other)
    con.execute("CREATE TABLE t (x)")
    con.commit()
    con.close()
    with pytest.raises(InstaCleanError):
        validate_backup(other)


def test_delete_all_data_wipes_browser_profile(file_ctx, tmp_path):
    prof = file_ctx.paths.browser_profile
    prof.mkdir(parents=True)
    (prof / "Cookies").write_text("x")
    file_ctx.whitelist.add("a")
    delete_all_data(file_ctx.db, browser_profile=prof)
    assert not prof.exists()
    assert file_ctx.whitelist.list() == []
