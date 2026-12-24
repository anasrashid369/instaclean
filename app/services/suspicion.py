"""Explainable suspicious/spam-like account assessment (pure, deterministic).

Kept strictly separate from activity classification. Weak signals (no profile photo, few
followers, many following, no posts, digit-heavy username) are *never* sufficient on their
own: they only add supporting weight once at least one strong indicator is present.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlparse

from app.core.enums import SuspicionFlag, SuspicionLevel, label

POTENTIAL_THRESHOLD = 3.0
HIGH_THRESHOLD = 6.0
WEAK_CAP = 2.0

FLAG_WEIGHTS: dict[SuspicionFlag, float] = {
    SuspicionFlag.REPETITIVE_PROMOTIONAL: 3.0,
    SuspicionFlag.REPEATED_IDENTICAL_CONTENT: 3.0,
    SuspicionFlag.IMPERSONATION: 4.0,
    SuspicionFlag.SPAM_INTERACTIONS: 3.0,
    SuspicionFlag.SUSPICIOUS_LINK_IN_CONTENT: 2.0,
}

BIO_PATTERNS: dict[str, re.Pattern[str]] = {
    "investment / crypto solicitation": re.compile(
        r"\b(forex|crypto|bitcoin|btc|binary options?|trading signals?|passive income|"
        r"invest(ment)? (with|plan)|double your|earn \$?\d+|profit daily)\b", re.I),
    "promotion-for-hire / follow trading": re.compile(
        r"\b(dm (me )?for (promo|promotion|collab)|paid promo|shout ?outs? for sale|s4s|f4f|"
        r"follow ?(4|for) ?follow|free followers|buy followers|gain followers)\b", re.I),
    "prize / giveaway bait": re.compile(
        r"\b(you('ve| have)? won|claim (your )?(prize|reward)|winner selected|"
        r"giveaway winner)\b", re.I),
    "adult link bait": re.compile(r"(\b18\+|onlyf|\bspicy (pics|content)\b|\bhot pics\b)", re.I),
}

SHORTENER_DOMAINS = frozenset({
    "bit.ly", "tinyurl.com", "goo.gl", "cutt.ly", "rb.gy", "is.gd", "shorturl.at", "tiny.cc",
    "t.ly", "ow.ly", "rebrand.ly", "v.gd",
})
SUSPICIOUS_TLDS = frozenset({
    "xyz", "top", "click", "loan", "win", "bid", "icu", "work", "rest", "cam", "monster",
    "quest", "zip", "mov",
})
_DIGIT_HEAVY = re.compile(r"\d{5,}$")


@dataclass(frozen=True)
class ProfileEvidence:
    username: str
    bio: str | None = None  # None = not checked; "" = checked and empty
    external_url: str | None = None
    has_profile_photo: bool | None = None
    follower_count: int | None = None
    following_count: int | None = None
    post_count: int | None = None
    flags: frozenset[SuspicionFlag] = frozenset()
    profile_observed_at: datetime | None = None


@dataclass
class SuspicionResult:
    level: SuspicionLevel
    score: float
    reasons: list[str] = field(default_factory=list)


def _url_indicators(url: str) -> list[tuple[str, float]]:
    text = url.strip()
    if not text:
        return []
    parsed = urlparse(text if "://" in text else "https://" + text)
    found: list[tuple[str, float]] = []
    if parsed.scheme not in ("http", "https"):
        found.append((f"Profile link uses an unusual scheme ({parsed.scheme}:).", 2.0))
    host = (parsed.hostname or "").lower().removeprefix("www.")
    if not host:
        return found
    try:
        ipaddress.ip_address(host)
        found.append(("Profile link points to a raw IP address.", 3.0))
        return found
    except ValueError:
        pass
    if host in SHORTENER_DOMAINS:
        found.append((f"Profile link uses a URL shortener ({host}) that hides its target.", 2.0))
    tld = host.rsplit(".", 1)[-1]
    if tld in SUSPICIOUS_TLDS:
        found.append((f"Profile link uses a top-level domain often abused for spam (.{tld}).", 2.0))
    return found


def weak_signals(evidence: ProfileEvidence) -> list[str]:
    """Signals that never count as suspicious on their own (see module docstring)."""
    weak: list[str] = []
    if evidence.has_profile_photo is False:
        weak.append("no profile photo")
    if evidence.follower_count is not None and evidence.follower_count < 20:
        weak.append("very few followers")
    if (
        evidence.following_count is not None
        and evidence.following_count > 1000
        and evidence.following_count > 20 * max(evidence.follower_count or 0, 1)
    ):
        weak.append("follows far more accounts than follow it")
    if evidence.post_count == 0:
        weak.append("no posts")
    if _DIGIT_HEAVY.search(evidence.username):
        weak.append("digit-heavy username")
    return weak


def assess_suspicion(evidence: ProfileEvidence) -> SuspicionResult:
    strong: list[tuple[str, float]] = []
    for flag in sorted(evidence.flags):
        strong.append((f"Reviewer observed: {label(flag).lower()}.", FLAG_WEIGHTS[flag]))
    if evidence.bio:
        bio_hits = [name for name, pat in BIO_PATTERNS.items() if pat.search(evidence.bio)]
        for name in bio_hits[:2]:
            strong.append((f"Bio contains {name} language.", 2.0))
    if evidence.external_url:
        strong.extend(_url_indicators(evidence.external_url))

    weak = weak_signals(evidence)

    strong_score = sum(w for _, w in strong)
    reviewed = evidence.profile_observed_at is not None and (
        evidence.bio is not None or bool(evidence.flags)
    )

    if strong_score == 0:
        if not reviewed:
            reasons = ["Profile has not been reviewed (bio, links, content), so no assessment "
                       "can be made."]
            if weak:
                reasons.append(
                    "Weak signals noted but not counted on their own: " + ", ".join(weak) + "."
                )
            return SuspicionResult(SuspicionLevel.INSUFFICIENT_EVIDENCE, 0.0, reasons)
        reasons = ["Reviewed profile shows no strong spam or bot indicators."]
        if weak:
            reasons.append(
                "Weak signals alone are not treated as suspicious: " + ", ".join(weak) + "."
            )
        return SuspicionResult(SuspicionLevel.NORMAL_LOOKING, 0.0, reasons)

    weak_score = min(float(len(weak)), WEAK_CAP)
    score = strong_score + weak_score
    reasons = [r for r, _ in strong]
    if weak:
        reasons.append("Supporting signals: " + ", ".join(weak) + ".")
    if score >= HIGH_THRESHOLD:
        level = SuspicionLevel.HIGH_SUSPICION
    elif score >= POTENTIAL_THRESHOLD:
        level = SuspicionLevel.POTENTIALLY_SUSPICIOUS
    else:
        level = SuspicionLevel.NORMAL_LOOKING
        reasons.insert(0, "Minor indicator only; below the suspicion threshold.")
    return SuspicionResult(level, score, reasons)


def flags_from_strings(values: Iterable[str]) -> frozenset[SuspicionFlag]:
    out = set()
    for v in values:
        try:
            out.add(SuspicionFlag(v))
        except ValueError:
            continue
    return frozenset(out)
