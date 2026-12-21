"""Username normalization — the single source of truth for comparing accounts."""

from __future__ import annotations

import re
from urllib.parse import urlparse

USERNAME_RE = re.compile(r"^[a-z0-9._]{1,30}$")
PROFILE_HOSTS = frozenset({"instagram.com", "www.instagram.com", "m.instagram.com"})

# First path segments that are Instagram routes rather than profiles.
_NON_PROFILE_PATHS = frozenset(
    {"p", "reel", "reels", "stories", "explore", "accounts", "direct", "tv", "web", "about",
     "developer", "legal", "challenge", "emails", "session"}
)


def username_from_url(url: str) -> str | None:
    """Extract the profile username from an instagram.com profile URL."""
    text = url.strip()
    if "://" not in text:
        text = "https://" + text
    try:
        parsed = urlparse(text)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host not in PROFILE_HOSTS:
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if parts and parts[0] == "_u":
        parts = parts[1:]
    if not parts or parts[0].lower() in _NON_PROFILE_PATHS:
        return None
    return parts[0]


def normalize_username(raw: object) -> str | None:
    """Return a canonical lowercase username, or None if *raw* is not a valid username.

    Accepts plain usernames, ``@handles`` and instagram.com profile URLs.
    """
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    lowered = text.lower()
    if "instagram.com" in lowered or lowered.startswith(("http://", "https://")):
        extracted = username_from_url(text)
        if extracted is None:
            return None
        text = extracted
    text = text.lstrip("@").strip().lower()
    if not USERNAME_RE.match(text):
        return None
    return text


def profile_url(username: str) -> str:
    """Build the canonical public profile URL for a *normalized* username."""
    normalized = normalize_username(username)
    if normalized is None or normalized != username:
        raise ValueError(f"not a normalized username: {username!r}")
    return f"https://www.instagram.com/{normalized}/"


def fix_mojibake(text: str) -> str:
    """Instagram exports encode UTF-8 text as latin-1 escapes; repair it when possible."""
    try:
        return text.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text
