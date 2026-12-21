"""Evidence-based activity classification (pure, deterministic).

Principles
----------
* Posts, Reels, Stories and other content are evaluated independently; the most recent
  dated content of *any* type decides recency. Old photos never outweigh a recent Reel/Story.
* Absence of data is never evidence of inactivity. A missing/unchecked Story is ignored.
* "Potentially inactive" requires positive proof the account has published before (dated
  content older than the threshold) *and* a fresh check of both Posts and Reels.
* No last-active or last-login date is ever invented: ``last_activity_at`` is the date of
  the newest content actually observed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.core.enums import ActivityStatus, Confidence, ContentType, EvidenceKind, label

PERSISTENT_TYPES = (ContentType.POST, ContentType.REEL)


@dataclass(frozen=True)
class ActivityEvidence:
    content_type: ContentType
    evidence: EvidenceKind
    observed_at: datetime
    content_at: datetime | None = None
    confidence: Confidence = Confidence.MEDIUM


@dataclass
class ActivityResult:
    status: ActivityStatus
    confidence: Confidence | None
    last_activity_at: datetime | None
    last_activity_type: ContentType | None
    reasons: list[str] = field(default_factory=list)


def _days(delta: timedelta) -> int:
    return max(0, delta.days)


def classify_activity(
    observations: Iterable[ActivityEvidence],
    *,
    now: datetime,
    threshold_days: int = 30,
    freshness_days: int = 14,
) -> ActivityResult:
    obs = list(observations)
    if not obs:
        return ActivityResult(
            ActivityStatus.UNKNOWN, None, None, None,
            ["No activity observations have been recorded for this account."],
        )

    threshold = timedelta(days=threshold_days)
    dated = [o for o in obs if o.evidence is EvidenceKind.CONTENT_SEEN and o.content_at]
    newest = max(dated, key=lambda o: o.content_at) if dated else None  # type: ignore[arg-type,return-value]
    last_at = newest.content_at if newest else None
    last_type = newest.content_type if newest else None

    recent = [o for o in dated if now - o.content_at <= threshold]  # type: ignore[operator]
    if recent:
        reasons: list[str] = []
        by_type: dict[ContentType, ActivityEvidence] = {}
        for o in recent:
            cur = by_type.get(o.content_type)
            if cur is None or o.content_at > cur.content_at:  # type: ignore[operator]
                by_type[o.content_type] = o
        for ctype, o in sorted(by_type.items(), key=lambda kv: kv[1].content_at, reverse=True):  # type: ignore[arg-type,return-value]
            reasons.append(
                f"{label(ctype)} observed from {_days(now - o.content_at)} day(s) ago "  # type: ignore[operator]
                f"(within the {threshold_days}-day threshold)."
            )
        conf = max((o.confidence for o in recent), key=lambda c: c.rank)
        return ActivityResult(ActivityStatus.RECENTLY_ACTIVE, conf, last_at, last_type, reasons)

    fresh_cutoff = now - timedelta(days=freshness_days)
    fresh_types = {o.content_type for o in obs if o.observed_at >= fresh_cutoff}
    missing = [t for t in PERSISTENT_TYPES if t not in fresh_types]

    if newest is None:
        reasons = ["No dated content has been observed, so inactivity cannot be established."]
        if any(o.evidence is EvidenceKind.NONE_VISIBLE for o in obs):
            reasons.append(
                "The profile showed no visible content; private, empty or view-only accounts "
                "cannot be judged on content alone."
            )
        return ActivityResult(
            ActivityStatus.INSUFFICIENT_EVIDENCE, Confidence.LOW, None, None, reasons
        )

    age = _days(now - newest.content_at)  # type: ignore[operator]
    base = (
        f"Newest observed content is a {label(newest.content_type).lower()} from {age} day(s) "
        f"ago (older than the {threshold_days}-day threshold)."
    )
    if missing:
        names = " and ".join(label(t) + "s" for t in missing)
        return ActivityResult(
            ActivityStatus.INSUFFICIENT_EVIDENCE, Confidence.LOW, last_at, last_type,
            [base, f"{names} not checked in the last {freshness_days} days — "
                   "more recent content may exist."],
        )

    reasons = [base, f"Posts and Reels were checked within the last {freshness_days} days."]
    if ContentType.STORY in fresh_types:
        conf = Confidence.MEDIUM
        reasons.append("Stories were checked recently and none were recent.")
    else:
        conf = Confidence.LOW
        reasons.append("Stories were not checked; missing Story data is not counted.")
    reasons.append("Instagram does not expose last-login data; this reflects visible content only.")
    return ActivityResult(ActivityStatus.POTENTIALLY_INACTIVE, conf, last_at, last_type, reasons)
