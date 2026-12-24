"""Unverifiable non-followers and import-to-import changes."""

from __future__ import annotations

import sqlite3

import pytest

from app.core.enums import ContentType
from app.core.schemas import ActivityObservationInput, ProfileObservationInput
from app.database import Database
from tests.conftest import NOW, make_zip


def _ids(ctx) -> dict[str, int]:
    return {r.username: r.id for r in ctx.queries.accounts()}


def _private_empty(ctx, aid: int, **profile) -> None:
    acts = [ActivityObservationInput.none_visible(t, now=NOW) for t in ContentType]
    ctx.observations.record_inspection(aid, acts, ProfileObservationInput(
        is_private=True, post_count=0, has_profile_photo=False, bio="", observed_at=NOW,
        **profile))


# -------------------------------------------------------------- unverifiable
def test_unverifiable_requires_checked_private_nonfollower_without_strong_signals(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip",
                                       ["priv1234567", "unchecked", "mutual", "spammy"],
                                       ["mutual"]))
    ids = _ids(ctx)
    _private_empty(ctx, ids["priv1234567"])
    _private_empty(ctx, ids["mutual"])
    _private_empty(ctx, ids["spammy"], external_url="https://bit.ly/x")
    rows = {r.username: r for r in ctx.queries.accounts()}

    r = rows["priv1234567"]
    assert r.unverifiable
    assert r.activity_status in ("insufficient_evidence", "unknown")  # never "inactive"
    assert r.suspicion_level not in ("potentially_suspicious", "high_suspicion")  # never "bot"
    assert r.weak_signals == ["no profile photo", "no posts", "digit-heavy username"]
    assert r.profile_summary().startswith("Private · 0 posts")

    assert not rows["unchecked"].unverifiable  # not looked at yet
    assert rows["unchecked"].profile_summary() == "Not checked"
    assert not rows["mutual"].unverifiable  # follows you back
    assert not rows["spammy"].unverifiable  # a strong signal puts it elsewhere


def test_recent_content_is_not_unverifiable(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["p"], []))
    aid = _ids(ctx)["p"]
    ctx.observations.record_inspection(aid, [
        ActivityObservationInput.seen_days_ago(ContentType.STORY, 0, now=NOW)],
        ProfileObservationInput(is_private=True, post_count=0, observed_at=NOW))
    assert not ctx.queries.account(aid).unverifiable


# ------------------------------------------------------------------- changes
def test_single_import_has_nothing_to_compare(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", ["a"], ["b"]))
    cs = ctx.changes.latest()
    assert cs.followers.after is not None and not cs.followers.comparable
    assert cs.rows() == []


def test_changes_between_two_imports(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", ["a", "b", "c"], ["a", "x", "y"]))
    ctx.importer.import_paths(make_zip(tmp_path / "2.zip", ["a", "c", "d"], ["a", "y", "z"]))
    cs = ctx.changes.latest()
    assert (cs.followers.added, cs.followers.removed) == (["z"], ["x"])
    assert (cs.following.added, cs.following.removed) == (["d"], ["b"])
    assert {(r.change, r.username) for r in cs.rows()} == {
        ("new_follower", "z"), ("lost_follower", "x"), ("you_followed", "d"),
        ("you_unfollowed", "b")}


def test_import_without_a_list_compares_previous_imports_of_that_list(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", ["a"], ["f1"]))
    ctx.importer.import_paths(make_zip(tmp_path / "2.zip", ["a", "b"], ["f1", "f2"]))
    ctx.importer.import_paths(make_zip(tmp_path / "3.zip", ["a", "b", "c"], None))  # no followers
    cs = ctx.changes.latest()
    assert cs.followers.added == ["f2"]  # imports 1 → 2
    assert cs.following.added == ["c"]  # imports 2 → 3


def test_failed_import_is_not_a_snapshot(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", ["a"], ["f"]))
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"not a zip")
    assert not ctx.importer.import_paths(bad).ok
    assert not ctx.changes.latest().followers.comparable


def test_v2_database_backfills_baseline_from_current_lists(tmp_path):
    from app.context import AppContext

    root = tmp_path / "data"
    c = AppContext.open(root)
    c.importer.import_paths(make_zip(tmp_path / "1.zip", ["a", "b"], ["a"]))
    c.close()
    con = sqlite3.connect(c.paths.database)  # simulate the database as the v2 app left it
    con.execute("DROP TABLE relationship_snapshots")
    con.execute("UPDATE schema_meta SET value='2' WHERE key='schema_version'")
    con.commit()
    con.close()

    c = AppContext.open(root)  # upgrades to v3 and backfills the baseline
    c.importer.import_paths(make_zip(tmp_path / "2.zip", ["a"], ["a", "n"]))
    cs = c.changes.latest()
    assert cs.following.removed == ["b"] and cs.followers.added == ["n"]
    c.close()


def test_delete_all_removes_snapshots(file_ctx, tmp_path):
    from app.database.maintenance import delete_all_data

    file_ctx.importer.import_paths(make_zip(tmp_path / "1.zip", ["a"], ["b"]))
    delete_all_data(file_ctx.db)
    assert file_ctx.changes.latest().followers.after is None


def test_fresh_database_initializes_cleanly(tmp_path):
    Database(tmp_path / "x.sqlite3").initialize().dispose()


# ------------------------------------------------------------------------ UI
@pytest.fixture
def demo_win(qtbot, tmp_path):
    from app.context import AppContext
    from app.services.demo import seed_demo
    from app.ui.main_window import MainWindow

    ctx = AppContext.open(tmp_path / "demo", demo=True)
    seed_demo(ctx, size=60)
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    yield win
    win.reset_browser()
    ctx.close()


def test_demo_changes_page_lists_all_four_kinds(demo_win):
    demo_win.go("changes")
    page = demo_win.pages["changes"]
    kinds = {r.change for r in page.table.visible_rows()}
    assert kinds == {"new_follower", "lost_follower", "you_followed", "you_unfollowed"}
    assert "→" in page.info.text()


def test_unverifiable_filter_on_non_followers_page(demo_win):
    demo_win.go("non_followers")
    page = demo_win.pages["non_followers"]
    names = [f for f, _ in page.filters]
    idx = names.index("Unverifiable: private, nothing visible")
    page.panel.filter.setCurrentIndex(idx)
    rows = page.panel.visible_rows()
    assert rows  # the demo includes private, empty non-followers
    assert all(r.unverifiable and not r.protected for r in rows)
