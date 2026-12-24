"""One mapping from domain states to visual tones, used by every table, panel and chart.

Rule: uncertain states use the hollow "none" marker, so "we don't know" never looks like a
confirmed result. Green ("positive") is reserved for genuinely positive outcomes.
"""

from __future__ import annotations

ACTIVITY_TONE = {
    "recently_active": "positive",
    "potentially_inactive": "warning",
    "insufficient_evidence": "none",
    "unknown": "none",
}
QUALITY_TONE = {
    "normal_looking": "neutral",
    "potentially_suspicious": "warning",
    "high_suspicion": "danger",
    "insufficient_evidence": "none",
}
REVIEW_TONE = {
    "pending": "none",
    "approved": "info",  # approved is a to-do, not an unfollow
    "completed": "positive",
    "rejected": "neutral",
    "skipped": "neutral",
}
CATEGORY_TONE = {
    "non_follower": "neutral",
    "potentially_inactive": "warning",
    "non_follower_and_inactive": "warning",
    "potentially_suspicious": "danger",
    "recently_active": "positive",
    "insufficient_evidence": "none",
    "protected": "info",
    "not_followed": "none",
}
