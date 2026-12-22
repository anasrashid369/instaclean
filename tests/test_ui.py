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


# ---------------------------------------------------------------- run mode
class FakeBrowser:
    """Stands in for BrowserController: records which profiles were opened."""

    active_channel = "fake"

    def __init__(self) -> None:
        self.opened: list[str] = []
        self.responses: dict[str, object] = {}

    def open_profile_checked(self, username):
        from concurrent.futures import Future

        from app.browser.controller import NavResult

        self.opened.append(username)
        fut: Future = Future()
        res = self.responses.get(username, NavResult(f"https://www.instagram.com/{username}/", 200))
        if isinstance(res, BaseException):
            fut.set_exception(res)
        else:
            fut.set_result(res)
        return fut

    def shutdown(self) -> None:
        pass


@pytest.fixture
def run_setup(demo_window, monkeypatch):
    ctx = demo_window.ctx
    for aid in ctx.reviews.queue_account_ids()[:5]:
        ctx.reviews.apply(aid, ReviewAction.APPROVE)
    fake = FakeBrowser()
    monkeypatch.setattr(demo_window, "browser", lambda: fake)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    demo_window.go("browser")
    return demo_window, ctx, fake


def _name(ctx, aid):
    return ctx.queries.account(aid).username


def test_run_mode_confirm_skip_protect(run_setup):
    win, ctx, fake = run_setup
    ids = ctx.reviews.approved_account_ids()
    completed_before = len(ctx.reviews.cleanup_history())
    page = win.browser_page
    page.start_run()
    rw = page.run_window
    assert rw is not None and not page.run_btn.isEnabled()
    assert fake.opened == [_name(ctx, ids[0])]
    assert rw.username.text() == "@" + _name(ctx, ids[0])

    rw.buttons["confirm"].click()  # user says: I unfollowed it myself
    first = ctx.queries.account(ids[0])
    assert first.review_state == ReviewState.COMPLETED and not first.is_following
    hist = ctx.reviews.cleanup_history()
    assert len(hist) == completed_before + 1 and hist[0].note == "confirmed in run mode"
    assert fake.opened[-1] == _name(ctx, ids[1])  # next profile opened automatically

    rw.buttons["skip"].click()
    assert ctx.queries.account(ids[1]).review_state == ReviewState.APPROVED
    rw.buttons["protect"].click()
    assert ctx.queries.account(ids[2]).protected
    assert ctx.whitelist.is_protected(_name(ctx, ids[2]))

    rw.close()
    assert page.run_window is None and page.run_btn.isEnabled()
    assert "1 confirmed, 1 skipped, 1 protected" in page.run_status


def test_run_mode_404_is_skipped_and_login_wall_pauses(run_setup):
    from app.browser.controller import NavResult

    win, ctx, fake = run_setup
    ids = ctx.reviews.approved_account_ids()
    a, b = _name(ctx, ids[0]), _name(ctx, ids[1])
    fake.responses[a] = NavResult(f"https://www.instagram.com/{a}/", 404)
    fake.responses[b] = NavResult("https://www.instagram.com/accounts/login/?next=x", 200)
    page = win.browser_page
    page.start_run()
    rw = page.run_window
    # 404 → recorded as "not opened", stays approved, next profile opens automatically
    assert ctx.queries.account(ids[0]).review_state == ReviewState.APPROVED
    assert "HTTP 404" in rw.last_event.text()
    # login wall → paused: confirming is impossible until the profile is actually shown
    assert "Paused" in rw.state.text() and not rw.buttons["confirm"].isEnabled()
    rw.confirm()
    assert ctx.queries.account(ids[1]).review_state == ReviewState.APPROVED
    del fake.responses[b]  # user logged in themselves
    rw.buttons["reopen"].click()
    assert rw.buttons["confirm"].isEnabled()
    rw.close()


def test_run_mode_pauses_after_repeated_failures(run_setup):
    from app.core.errors import InstaCleanError
    from app.services.cleanup_run import RunOutcome

    win, ctx, fake = run_setup
    for aid in ctx.reviews.approved_account_ids():
        fake.responses[_name(ctx, aid)] = InstaCleanError("navigation failed: offline")
    page = win.browser_page
    page.start_run()
    rw = page.run_window
    assert "Paused" in rw.state.text()
    assert rw.run.count(RunOutcome.FAILED) == 2
    assert len(fake.opened) == 3  # stopped trying instead of burning through the list
    rw.close()


def test_run_mode_skips_accounts_changed_elsewhere(run_setup):
    win, ctx, fake = run_setup
    ids = ctx.reviews.approved_account_ids()
    page = win.browser_page
    page.start_run()
    rw = page.run_window
    ctx.reviews.apply(ids[1], ReviewAction.RESET)  # changed in Review Center meanwhile
    rw.buttons["skip"].click()
    assert fake.opened[-1] == _name(ctx, ids[2])
    rw.close()


def test_run_mode_soft_limit_can_stop_the_run(run_setup, monkeypatch):
    win, ctx, _fake = run_setup
    ctx.settings.daily_unfollow_soft_limit = 1
    page = win.browser_page
    answers = iter([QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No])
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: next(answers))
    before = len(ctx.reviews.cleanup_history())
    page.start_run()
    page.run_window.buttons["confirm"].click()  # reaches limit → asked → "No" stops
    assert page.run_window is None
    assert len(ctx.reviews.cleanup_history()) == before + 1


def test_run_mode_without_approved_accounts(demo_window, monkeypatch):
    ctx = demo_window.ctx
    for aid in ctx.reviews.approved_account_ids():
        ctx.reviews.apply(aid, ReviewAction.RESET)
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a))
    demo_window.browser_page.start_run()
    assert shown and demo_window.browser_page.run_window is None


# ---------------------------------------------------------------- observation templates
def _form(demo_window):
    demo_window.go("browser")
    page = demo_window.browser_page
    page.auto_open.setChecked(False)
    return page, page.form


def test_seen_row_without_age_is_refused(demo_window):
    page, form = _form(demo_window)
    aid = page.nav.current
    before = demo_window.ctx.observations.list_for(aid)
    form._rows[ContentType.POST][0].setCurrentIndex(1)  # "Seen", age left blank
    page.save_observation()
    assert "Enter how many days ago" in page.form_status.text()
    assert demo_window.ctx.observations.list_for(aid) == before  # nothing written


def test_template_story_now_marks_recently_active(demo_window):
    page, form = _form(demo_window)
    aid = page.nav.current
    form.template_buttons["story_now"].click()
    page.save_observation()
    assert demo_window.ctx.queries.account(aid).activity_status == "recently_active"


def test_template_grid_seen_requires_ages(demo_window):
    page, form = _form(demo_window)
    form.apply_template("grid_seen")
    combo_story = form._rows[ContentType.STORY][0]
    assert combo_story.currentIndex() == 2  # none visible
    page.save_observation()
    assert "Enter how many days ago" in page.form_status.text()
    form._rows[ContentType.POST][1].setValue(200)
    form._rows[ContentType.REEL][1].setValue(180)
    aid = page.nav.current
    page.save_observation()
    assert demo_window.ctx.queries.account(aid).activity_status == "potentially_inactive"


def test_template_nothing_visible_is_not_inactivity(demo_window):
    from app.core.enums import ObservationSource

    page, form = _form(demo_window)
    ctx = demo_window.ctx
    fresh = next(i for i in page.nav.ids if ctx.queries.account(i).activity_status == "unknown")
    page.nav.load(page.nav.ids, keep_current=fresh)
    form.apply_template("nothing")
    acts, profile = form.build(ObservationSource.BROWSER_REVIEW)
    assert len(acts) == 3 and profile is None
    assert all(a.content_at is None for a in acts)
    page.save_observation()
    # no dated content ever seen → insufficient evidence, never "inactive"
    assert ctx.queries.account(fresh).activity_status == "insufficient_evidence"


def test_template_private_and_reset(demo_window):
    _page, form = _form(demo_window)
    form.apply_template("private")
    assert form.profile_box.isChecked() and form.private.currentData() is True
    form.apply_template("story_now")  # templates replace, never merge
    assert not form.profile_box.isChecked()
    with pytest.raises(ValueError):
        form.apply_template("bogus")
