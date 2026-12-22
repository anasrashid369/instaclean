"""Visible, user-supervised browser for manual profile inspection.

Scope (by design):
* Opens a visible browser window and navigates to profile URLs on request.
* The user logs in (if they choose to) and inspects/unfollows *themselves* in that window.
* It does NOT click, type, scroll, read cookies/storage, scrape page content, call private
  APIs, solve CAPTCHAs or evade rate limits. There is deliberately no API for any of that.

Playwright's sync API is thread-bound, so every Playwright call runs on one dedicated worker
thread. Public methods return ``concurrent.futures.Future`` objects and never block the UI.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from app.browser.url_policy import ProfileUrlResolver, instagram_resolver, is_login_wall
from app.core.errors import BrowserUnavailableError, InstaCleanError

log = logging.getLogger(__name__)
T = TypeVar("T")

NAV_TIMEOUT_MS = 30_000


@dataclass(frozen=True)
class NavResult:
    url: str
    status: int | None  # HTTP status of the main navigation; None for file:// pages

    @property
    def http_error(self) -> bool:
        return self.status is not None and self.status >= 400

    @property
    def login_wall(self) -> bool:
        return is_login_wall(self.url)


class BrowserController:
    def __init__(
        self,
        *,
        channel: str = "msedge",
        user_data_dir: Path | None = None,
        headless: bool = False,
        resolver: ProfileUrlResolver = instagram_resolver,
        url_allowed: Callable[[str], bool] | None = None,
    ) -> None:
        self.channel = channel
        self.user_data_dir = user_data_dir
        self.headless = headless
        self.resolver = resolver
        self.url_allowed = url_allowed
        self._queue: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        # Owned by the worker thread only:
        self._pw: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None
        self.active_channel: str | None = None

    # ------------------------------------------------------------ threading
    def _ensure_thread(self) -> None:
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._worker, name="instaclean-browser", daemon=True
                )
                self._thread.start()

    def _worker(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._teardown()
                return
            fn, fut = item
            if not fut.set_running_or_notify_cancel():
                continue
            try:
                fut.set_result(fn())
            except BaseException as exc:
                fut.set_exception(exc)

    def _submit(self, fn: Callable[[], T]) -> Future[T]:
        self._ensure_thread()
        fut: Future[T] = Future()
        self._queue.put((fn, fut))
        return fut

    # ------------------------------------------------------------ public API
    def launch(self) -> Future[str]:
        return self._submit(self._do_launch)

    def open_profile(self, username: str) -> Future[str]:
        url = self.resolver(username)  # validates username in the caller's thread
        return self._submit(lambda: self._do_open(url))

    def open_profile_checked(self, username: str) -> Future[NavResult]:
        """Like ``open_profile`` but also reports the HTTP status and final URL, so the caller
        can tell a missing profile or a login redirect apart from a normal page. Only the
        navigation response is inspected; page content is never read."""
        url = self.resolver(username)
        return self._submit(lambda: self._do_open_checked(url))

    def open_url(self, url: str) -> Future[str]:
        if self.url_allowed is None or not self.url_allowed(url):
            raise InstaCleanError("navigation to this URL is not permitted")
        return self._submit(lambda: self._do_open(url))

    def current_url(self) -> Future[str | None]:
        return self._submit(lambda: self._page.url if self._alive() else None)

    def is_open(self) -> Future[bool]:
        return self._submit(self._alive)

    def close(self) -> Future[None]:
        return self._submit(self._teardown)

    def shutdown(self, timeout: float = 10.0) -> None:
        if self._thread is not None and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout)

    # ------------------------------------------------------------ worker-side
    def _alive(self) -> bool:
        if self._context is None or self._page is None:
            return False
        try:
            return not self._page.is_closed() and self._context.pages is not None
        except Exception:
            return False

    def _do_launch(self) -> str:
        if self._alive():
            return self.active_channel or "chromium"
        self._teardown()
        from playwright.sync_api import Error as PlaywrightError
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        channels = [self.channel] if self.channel != "chromium" else []
        channels.append("chromium")  # bundled fallback
        errors: list[str] = []
        for ch in dict.fromkeys(channels):
            kwargs: dict[str, Any] = {"headless": self.headless, "no_viewport": True}
            if ch != "chromium":
                kwargs["channel"] = ch
            try:
                if self.user_data_dir is not None:
                    self.user_data_dir.mkdir(parents=True, exist_ok=True)
                    self._context = self._pw.chromium.launch_persistent_context(
                        str(self.user_data_dir), **kwargs
                    )
                else:
                    launch_kw = {k: v for k, v in kwargs.items() if k != "no_viewport"}
                    self._browser = self._pw.chromium.launch(**launch_kw)
                    self._context = self._browser.new_context(no_viewport=True)
                self._page = self._context.pages[0] if self._context.pages else \
                    self._context.new_page()
                self.active_channel = ch
                log.info("browser launched (channel=%s)", ch)
                return ch
            except PlaywrightError as exc:
                errors.append(f"{ch}: {str(exc).splitlines()[0]}")
        self._teardown()
        raise BrowserUnavailableError(
            "No browser could be launched. Install Microsoft Edge/Chrome or run "
            "'python -m playwright install chromium'. Details: " + "; ".join(errors)
        )

    def _do_open(self, url: str) -> str:
        return self._do_open_checked(url).url

    def _do_open_checked(self, url: str) -> NavResult:
        from playwright.sync_api import Error as PlaywrightError

        for attempt in (1, 2):
            if not self._alive():
                if self._context is not None:  # user closed the window/tab
                    try:
                        self._page = self._context.new_page()
                    except PlaywrightError:
                        self._teardown()
                if not self._alive():
                    self._do_launch()
            try:
                resp = self._page.goto(url, wait_until="domcontentloaded",
                                       timeout=NAV_TIMEOUT_MS)
                self._page.bring_to_front()
                return NavResult(self._page.url, resp.status if resp is not None else None)
            except PlaywrightError as exc:
                msg = str(exc)
                closed = "closed" in msg.lower()
                if attempt == 1 and closed:
                    self._teardown()
                    continue
                raise InstaCleanError(f"navigation failed: {msg.splitlines()[0]}") from exc
        raise InstaCleanError("navigation failed")

    def _teardown(self) -> None:
        for obj, method in ((self._context, "close"), (self._browser, "close"),
                            (self._pw, "stop")):
            if obj is not None:
                with contextlib.suppress(Exception):  # best-effort cleanup
                    getattr(obj, method)()
        self._pw = self._browser = self._context = self._page = None
        self.active_channel = None


class ReviewNavigator:
    """Steps through a list of accounts for browser-assisted review."""

    def __init__(self, account_ids: list[int] | None = None) -> None:
        self.ids: list[int] = list(account_ids or [])
        self.index = 0

    def load(self, account_ids: list[int], keep_current: int | None = None) -> None:
        self.ids = list(account_ids)
        if keep_current is not None and keep_current in self.ids:
            self.index = self.ids.index(keep_current)
        else:
            self.index = min(self.index, max(len(self.ids) - 1, 0))

    @property
    def current(self) -> int | None:
        return self.ids[self.index] if self.ids else None

    def next(self) -> int | None:
        if self.ids and self.index < len(self.ids) - 1:
            self.index += 1
        return self.current

    def previous(self) -> int | None:
        if self.ids and self.index > 0:
            self.index -= 1
        return self.current

    def position(self) -> tuple[int, int]:
        return (self.index + 1 if self.ids else 0, len(self.ids))
