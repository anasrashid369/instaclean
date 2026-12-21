"""Browser tests. Real-browser tests serve local pages only — they never contact Instagram."""

from __future__ import annotations

import http.server
import threading
from functools import partial

import pytest

from app.browser.controller import BrowserController, ReviewNavigator
from app.browser.url_policy import demo_resolver, instagram_resolver, is_allowed_instagram_url
from app.core.errors import BrowserUnavailableError, InstaCleanError


def test_url_policy():
    assert is_allowed_instagram_url("https://www.instagram.com/alice/")
    assert not is_allowed_instagram_url("http://www.instagram.com/alice/")
    assert not is_allowed_instagram_url("https://instagram.com.evil.test/")
    assert not is_allowed_instagram_url("file:///C:/Windows")


def test_instagram_resolver_validates():
    assert instagram_resolver("@Alice") == "https://www.instagram.com/alice/"
    with pytest.raises(ValueError):
        instagram_resolver("../../x")


def test_demo_resolver_writes_escaped_local_page(tmp_path):
    url = demo_resolver(tmp_path)("demo.user_1")
    assert url.startswith("file:///")
    assert "demo mode" in (tmp_path / "demo.user_1.html").read_text(encoding="utf-8")


def test_open_url_rejects_disallowed_urls():
    c = BrowserController(url_allowed=is_allowed_instagram_url)
    with pytest.raises(InstaCleanError):
        c.open_url("https://evil.example/")
    with pytest.raises(InstaCleanError):
        BrowserController().open_url("https://www.instagram.com/")  # no policy → nothing allowed


def test_navigator():
    nav = ReviewNavigator([1, 2, 3])
    assert nav.current == 1 and nav.previous() == 1
    assert nav.next() == 2 and nav.next() == 3 and nav.next() == 3
    assert nav.position() == (3, 3)
    nav.load([3, 4], keep_current=3)
    assert nav.current == 3
    nav.load([])
    assert nav.current is None and nav.position() == (0, 0)


# ---------------------------------------------------------------- real browser
@pytest.fixture(scope="module")
def local_site(tmp_path_factory):
    root = tmp_path_factory.mktemp("site")
    for name in ("alice", "bob"):
        d = root / name
        d.mkdir()
        (d / "index.html").write_text(f"<title>{name}</title><h1>{name}</h1>")
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture
def browser(local_site):
    c = BrowserController(
        headless=True,
        resolver=lambda u: f"{local_site}/{u}/",
        url_allowed=lambda url: url.startswith("http://127.0.0.1:"),
    )
    try:
        c.launch().result(timeout=60)
    except BrowserUnavailableError as exc:
        c.shutdown()
        pytest.skip(f"no browser available: {exc}")
    yield c
    c.shutdown()


@pytest.mark.browser
def test_browser_launches_and_opens_profile(browser, local_site):
    assert browser.is_open().result(timeout=10)
    url = browser.open_profile("alice").result(timeout=30)
    assert url == f"{local_site}/alice/"


@pytest.mark.browser
def test_browser_navigates_between_profiles(browser, local_site):
    browser.open_profile("alice").result(timeout=30)
    browser.open_profile("bob").result(timeout=30)
    assert browser.current_url().result(timeout=10) == f"{local_site}/bob/"


@pytest.mark.browser
def test_browser_recovers_after_window_closed(browser, local_site):
    browser.open_profile("alice").result(timeout=30)
    browser.close().result(timeout=30)
    assert not browser.is_open().result(timeout=10)
    assert browser.open_profile("bob").result(timeout=60) == f"{local_site}/bob/"


@pytest.mark.browser
def test_browser_navigation_failure_is_reported(browser):
    with pytest.raises(InstaCleanError):
        browser.open_url("http://127.0.0.1:1/unreachable").result(timeout=60)
