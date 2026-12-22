"""Pending follow requests you sent: import formats, sync on re-import, ordering, UI."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime

import pytest

from app.database import CURRENT_SCHEMA_VERSION, Database
from app.database.maintenance import delete_all_data
from app.importers.instagram_export import parse_export
from tests.conftest import make_zip

ROOT = "connections/followers_and_following"


def _ts(y: int, m: int, d: int) -> int:
    return int(datetime(y, m, d, tzinfo=UTC).timestamp())


def pending_new(items: list[tuple[str, int | None]]) -> str:
    """2025+ shape (label_values)."""
    out = []
    for name, ts in items:
        e: dict = {"media": [], "label_values": [
            {"label": "URL", "value": f"https://www.instagram.com/{name}"},
            {"label": "Name", "value": "Some Name"},
            {"label": "Username", "value": name}]}
        if ts is not None:
            e["timestamp"] = ts
        out.append(e)
    return json.dumps(out)


def pending_old(items: list[tuple[str, int]]) -> str:
    return json.dumps({"relationships_follow_requests_sent": [
        {"title": "", "media_list_data": [], "string_list_data": [
            {"href": f"https://www.instagram.com/{n}", "value": n, "timestamp": ts}]}
        for n, ts in items]})


# ------------------------------------------------------------------ importer
def test_new_format_pending_requests_parsed_with_dates(tmp_path):
    p = make_zip(tmp_path / "e.zip", ["a"], ["a"], extra={
        f"{ROOT}/pending_follow_requests.json": pending_new(
            [("Req_One", _ts(2026, 1, 5)), ("req_two", None)]),
        # a different list (recently sent, accepted or not) must not be read as pending
        f"{ROOT}/recent_follow_requests.json": pending_new([("not_pending", _ts(2026, 2, 1))]),
    })
    parsed = parse_export(p)
    assert parsed.has_pending
    assert set(parsed.pending) == {"req_one", "req_two"}
    assert parsed.pending["req_one"].timestamp == datetime(2026, 1, 5, tzinfo=UTC)
    assert parsed.pending["req_two"].timestamp is None
    assert parsed.following.keys() == {"a"}  # pending never leaks into following


def test_old_format_and_url_only_entries(tmp_path):
    url_only = json.dumps([{"timestamp": _ts(2025, 3, 1), "label_values": [
        {"label": "URL", "value": "https://www.instagram.com/from_url/"}]}])
    p = make_zip(tmp_path / "e.zip", ["a"], ["a"], extra={
        f"{ROOT}/pending_follow_requests.json": pending_old([("old_style", _ts(2024, 2, 2))]),
        f"{ROOT}/pending_follow_requests_2.json": url_only,
    })
    parsed = parse_export(p)
    assert set(parsed.pending) == {"old_style", "from_url"}


def test_html_pending_requests(tmp_path):
    html = ("<html><body><div><a href='https://www.instagram.com/html_req'>html_req</a>"
            "<div>Mar 3, 2025, 9:15 PM</div></div></body></html>")
    p = make_zip(tmp_path / "e.zip", ["a"], ["a"],
                 extra={f"{ROOT}/pending_follow_requests.html": html})
    parsed = parse_export(p)
    assert parsed.pending["html_req"].timestamp == datetime(2025, 3, 3, 21, 15, tzinfo=UTC)


def test_pending_only_file_is_importable(tmp_path):
    f = tmp_path / "pending_follow_requests.json"
    f.write_text(pending_new([("solo", _ts(2026, 1, 1))]), encoding="utf-8")
    parsed = parse_export(f)
    assert list(parsed.pending) == ["solo"]
    assert not parsed.has_following and not parsed.has_followers


# ------------------------------------------------------------------- service
def _import(ctx, tmp_path, name, items):
    p = make_zip(tmp_path / name, ["a"], ["a"],
                 extra={f"{ROOT}/pending_follow_requests.json": pending_new(items)})
    report = ctx.importer.import_paths(p)
    assert report.ok
    return report


def test_listed_newest_first_and_undated_last(ctx, tmp_path):
    report = _import(ctx, tmp_path, "e.zip", [
        ("old", _ts(2020, 1, 1)), ("undated", None), ("newest", _ts(2026, 12, 1)),
        ("middle", _ts(2023, 6, 1))])
    assert report.pending_requests == 4
    assert [r.username for r in ctx.pending.list()] == ["newest", "middle", "old", "undated"]


def test_reimport_resolves_and_keeps_your_cancellations(ctx, tmp_path):
    _import(ctx, tmp_path, "1.zip", [("keep", _ts(2025, 1, 1)), ("accepted", _ts(2025, 2, 1)),
                                     ("cancel_me", _ts(2025, 3, 1)),
                                     ("cancel_stale", _ts(2025, 4, 1))])
    ids = {r.username: r.id for r in ctx.pending.list()}
    assert ctx.pending.mark_cancelled([ids["cancel_me"], ids["cancel_stale"]]) == 2
    assert ctx.pending.counts() == (2, 2)

    report = _import(ctx, tmp_path, "2.zip", [("keep", _ts(2025, 1, 1)),
                                              ("cancel_stale", _ts(2025, 4, 1)),
                                              ("brand_new", _ts(2026, 5, 1))])
    rows = {r.username: r for r in ctx.pending.list()}
    assert "accepted" not in rows  # no longer pending: dropped
    assert rows["cancel_me"].status == "cancelled" and not rows["cancel_me"].in_latest_export
    assert rows["cancel_stale"].status == "cancelled" and rows["cancel_stale"].in_latest_export
    assert rows["brand_new"].status == "pending"
    assert any("marked as cancelled" in w for w in report.warnings)


def test_undo_and_export_without_pending_file_leaves_list(ctx, tmp_path):
    _import(ctx, tmp_path, "1.zip", [("x", _ts(2025, 1, 1))])
    rid = ctx.pending.list()[0].id
    ctx.pending.mark_cancelled([rid])
    assert ctx.pending.undo([rid]) == 1
    row = ctx.pending.list()[0]
    assert row.status == "pending" and row.cancelled_at is None
    # an export without the pending file must not wipe the list
    report = ctx.importer.import_paths(make_zip(tmp_path / "2.zip", ["a"], ["a"]))
    assert report.pending_requests is None
    assert [r.username for r in ctx.pending.list()] == ["x"]


def test_delete_all_clears_pending(file_ctx, tmp_path):
    _import(file_ctx, tmp_path, "1.zip", [("x", _ts(2025, 1, 1))])
    delete_all_data(file_ctx.db)
    assert file_ctx.pending.list() == []


def test_v1_database_upgrades_to_v2(tmp_path):
    path = tmp_path / "old.sqlite3"
    Database(path).initialize().dispose()
    con = sqlite3.connect(path)  # simulate a database created by the v1 app
    con.execute("DROP TABLE pending_requests")
    con.execute("UPDATE schema_meta SET value='1' WHERE key='schema_version'")
    con.commit()
    con.close()
    db = Database(path).initialize()
    assert db.schema_version() == CURRENT_SCHEMA_VERSION == 2
    with sqlite3.connect(path) as con:
        assert con.execute("SELECT count(*) FROM pending_requests").fetchone() == (0,)
    db.dispose()


# ------------------------------------------------------------------------ UI
@pytest.fixture
def pending_window(qtbot, tmp_path):
    pytest.importorskip("PySide6")
    from app.context import AppContext
    from app.services.demo import seed_demo
    from app.ui.main_window import MainWindow

    ctx = AppContext.open(tmp_path / "demo", demo=True)
    seed_demo(ctx, size=60)
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    win.go("pending")
    yield win
    win.reset_browser()
    ctx.close()


def test_pending_page_newest_first_and_mark_next(pending_window):
    page = pending_window.pages["pending"]
    rows = page.table.visible_rows()
    assert len(rows) == 12  # demo: size // 5
    dates = [r.requested_at for r in rows]
    assert dates == sorted(dates, reverse=True)
    page.auto_open.setChecked(False)  # no browser in tests
    page.table.table.selectRow(0)
    second = page.table.visible_rows()[1].username
    page.mark_cancelled_next()
    assert page.table.proxy.rowCount() == 11
    assert page._current().username == second  # moved on to the next request
    assert pending_window.ctx.pending.counts() == (11, 1)
    page.table.filter.setCurrentIndex(1)  # "Marked cancelled"
    page.table.select_first()
    page.undo()
    assert pending_window.ctx.pending.counts() == (12, 0)
