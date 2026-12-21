"""UI smoke/integration tests (pytest-qt, offscreen). No browser is launched."""

from __future__ import annotations

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QMessageBox

from app.context import AppContext
from app.core.enums import ContentType, ReviewAction, ReviewState
from app.services.demo import seed_demo
from app.ui.main_window import NAV, MainWindow
from tests.conftest import make_zip


@pytest.fixture
def demo_window(qtbot, tmp_path):
    ctx = AppContext.open(tmp_path / "demo", demo=True)
    seed_demo(ctx, size=80)
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    yield win
    win.reset_browser()
    ctx.close()


def test_every_page_renders_with_real_data(demo_window):
    for i, (key, _title, _cls) in enumerate(NAV):
        demo_window.nav.setCurrentRow(i)
        assert demo_window.current_page() is demo_window.pages[key]
        assert not demo_window.pages[key].dirty
    dash = demo_window.pages["dashboard"]
    demo_window.go("dashboard")
    # 80 imported, minus the one cleanup the demo seed confirms as manually unfollowed
    assert dash.cards["following"].value.text() == "79"
    assert dash.cards["completed"].value.text() == "1"


def test_review_center_approve_then_confirm(demo_window, monkeypatch):
    ctx = demo_window.ctx
    page = demo_window.pages["review"]
    demo_window.go("review")
    before = page.queue.model.rowCount()
    assert before > 0
    page.queue.table.selectRow(0)
    target = page.queue.selected_rows()[0]
    page._act(page.queue, ReviewAction.APPROVE)
    assert ctx.queries.account(target.id).review_state == ReviewState.APPROVED
    assert page.queue.model.rowCount() == before - 1

    page.tabs.setCurrentIndex(1)
    page.approved.select_ids({target.id})
    monkeypatch.setattr(QMessageBox, "question",
                        lambda *a, **k: QMessageBox.StandardButton.Yes)
    page._complete()
    row = ctx.queries.account(target.id)
    assert row.review_state == ReviewState.COMPLETED and not row.is_following
    assert any(c.username == target.username for c in ctx.reviews.cleanup_history())


def test_queue_table_preserves_priority_order(demo_window):
    demo_window.go("review")
    page = demo_window.pages["review"]
    shown = [r.id for r in page.queue.visible_rows()]
    assert shown == demo_window.ctx.reviews.queue_account_ids()


def test_confirm_declined_does_not_complete(demo_window, monkeypatch):
    ctx = demo_window.ctx
    approved = ctx.reviews.approved_account_ids()
    assert approved
    page = demo_window.pages["review"]
    demo_window.go("review")
    page.approved.select_ids({approved[0]})
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.No)
    page._complete()
    assert ctx.queries.account(approved[0]).review_state == ReviewState.APPROVED


def test_protected_page_add_and_search(demo_window):
    page = demo_window.pages["protected"]
    demo_window.go("protected")
    n = page.panel.model.rowCount()
    page.username.setText("@demo.someone_new")
    page.reason.setText("friend")
    page._add()
    assert page.panel.model.rowCount() == n + 1
    page.panel.search.setText("someone_new")
    assert page.panel.proxy.rowCount() == 1


def test_non_followers_page_filters(demo_window):
    page = demo_window.pages["non_followers"]
    demo_window.go("non_followers")
    rows = page.panel.model.rows
    assert rows and all(not r.is_follower and r.is_following for r in rows)
    page.panel.filter.setCurrentIndex(2)  # protected only
    assert all(r.protected for r in page.panel.visible_rows())


def test_browser_page_navigation_without_launching(demo_window):
    page = demo_window.browser_page
    demo_window.go("browser")
    page.auto_open.setChecked(False)
    total = page.nav.position()[1]
    assert total > 0
    first = page.nav.current
    page.next_btn.click()
    assert page.nav.current != first or total == 1
    page.prev_btn.click()
    assert page.nav.current == first


def test_browser_page_observation_updates_assessment(demo_window):
    page = demo_window.browser_page
    demo_window.go("browser")
    page.auto_open.setChecked(False)
    aid = page.nav.current
    combo, spin = page.form._rows[ContentType.STORY]
    combo.setCurrentIndex(1)
    spin.setValue(0)
    page.save_observation()
    assert demo_window.ctx.queries.account(aid).activity_status == "recently_active"


def test_cli_bootstrap_demo_and_real_are_separate(tmp_path):
    from app.ui.app import build_context, parse_args

    demo = build_context(parse_args(["--demo", "--data-dir", str(tmp_path)]))
    try:
        assert demo.demo and demo.paths.root == tmp_path / "demo"
        assert demo.queries.dashboard().following > 0
    finally:
        demo.close()
    real = build_context(parse_args(["--data-dir", str(tmp_path)]))
    try:
        assert not real.demo and real.queries.accounts() == []  # demo data never leaks
    finally:
        real.close()


def test_import_page_runs_import(qtbot, tmp_path):
    ctx = AppContext.open(tmp_path / "data")
    win = MainWindow(ctx)
    qtbot.addWidget(win)
    page = win.pages["import"]
    win.go("import")
    page.start([make_zip(tmp_path / "e.zip", list("abcd"), list("ac"))])
    qtbot.waitUntil(lambda: page.buttons[0].isEnabled(), timeout=10_000)
    assert "Imported successfully" in page.result.text()
    assert page.history.model.rowCount() == 1
    assert ctx.queries.non_follower_usernames() == ["b", "d"]
    ctx.close()
