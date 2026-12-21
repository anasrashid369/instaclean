"""Deterministic recommendation rules.

Rule 0 (absolute): a protected (whitelisted) account is never actionable. This check runs
before every other rule and nothing downstream — browser automation, observations, review
actions — can override it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from app.core.enums import (
    ACTIONABLE_CATEGORIES,
    ActivityStatus,
    RecommendationCategory,
    SuspicionLevel,
    label,
)
from app.services.activity import ActivityResult
from app.services.suspicion import SuspicionResult

ENGINE_VERSION = "1.0"

_PRIORITY = {
    RecommendationCategory.BOTH: 100,
    RecommendationCategory.POTENTIALLY_INACTIVE: 70,
    RecommendationCategory.NON_FOLLOWER: 60,
    RecommendationCategory.POTENTIALLY_SUSPICIOUS: 50,
}


@dataclass(frozen=True)
class RelationshipFacts:
    is_following: bool
    is_follower: bool


@dataclass
class Recommendation:
    category: RecommendationCategory
    actionable: bool
    priority: int
    tags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def decide(
    rel: RelationshipFacts,
    activity: ActivityResult,
    suspicion: SuspicionResult,
    *,
    protected: bool,
    protected_reason: str | None = None,
) -> Recommendation:
    if protected:
        why = "Account is on your protected list"
        why += f" ({protected_reason})." if protected_reason else "."
        return Recommendation(
            RecommendationCategory.PROTECTED, False, 0, ["protected"],
            [why, "Protection overrides every cleanup rule."],
        )

    if not rel.is_following:
        return Recommendation(
            RecommendationCategory.NOT_FOLLOWED, False, 0, [],
            ["You do not follow this account, so there is nothing to clean up."],
        )

    non_follower = not rel.is_follower
    inactive = activity.status is ActivityStatus.POTENTIALLY_INACTIVE
    suspicious = suspicion.level in (
        SuspicionLevel.POTENTIALLY_SUSPICIOUS, SuspicionLevel.HIGH_SUSPICION
    )

    tags: list[str] = []
    reasons: list[str] = []
    if non_follower:
        tags.append("non_follower")
        reasons.append("You follow this account but it does not follow you back.")
    else:
        reasons.append("This account follows you back.")
    if inactive:
        tags.append("potentially_inactive")
    if suspicious:
        tags.append(suspicion.level.value)
    reasons.append(f"Activity: {label(activity.status)}"
                   + (f" ({label(activity.confidence).lower()} confidence)."
                      if activity.confidence else "."))
    reasons.extend("  • " + r for r in activity.reasons)
    if suspicion.level is not SuspicionLevel.INSUFFICIENT_EVIDENCE or suspicion.score:
        reasons.append(f"Account quality: {label(suspicion.level)}.")
        reasons.extend("  • " + r for r in suspicion.reasons)

    if non_follower and inactive:
        category = RecommendationCategory.BOTH
    elif non_follower:
        category = RecommendationCategory.NON_FOLLOWER
    elif inactive:
        category = RecommendationCategory.POTENTIALLY_INACTIVE
    elif suspicious:
        category = RecommendationCategory.POTENTIALLY_SUSPICIOUS
    elif activity.status is ActivityStatus.RECENTLY_ACTIVE:
        category = RecommendationCategory.RECENTLY_ACTIVE
    else:
        category = RecommendationCategory.INSUFFICIENT_EVIDENCE

    actionable = category in ACTIONABLE_CATEGORIES
    priority = _PRIORITY.get(category, 0)
    if actionable and suspicion.level is SuspicionLevel.HIGH_SUSPICION:
        priority += 20
    elif actionable and suspicious:
        priority += 10
    if actionable and activity.status is ActivityStatus.RECENTLY_ACTIVE:
        priority -= 15
    if not actionable:
        reasons.insert(0, "Not recommended for cleanup.")
    return Recommendation(category, actionable, priority, tags, reasons)
