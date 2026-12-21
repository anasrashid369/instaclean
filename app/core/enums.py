"""Domain enumerations. Values are persisted in the database: never rename a value."""

from __future__ import annotations

from enum import StrEnum


class ContentType(StrEnum):
    POST = "post"
    REEL = "reel"
    STORY = "story"
    OTHER = "other"


class EvidenceKind(StrEnum):
    CONTENT_SEEN = "content_seen"  # content with a (possibly approximate) date was observed
    NONE_VISIBLE = "none_visible"  # this content type was checked and nothing was visible


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def rank(self) -> int:
        return {"low": 1, "medium": 2, "high": 3}[self.value]


class ActivityStatus(StrEnum):
    RECENTLY_ACTIVE = "recently_active"
    POTENTIALLY_INACTIVE = "potentially_inactive"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    UNKNOWN = "unknown"


class SuspicionLevel(StrEnum):
    NORMAL_LOOKING = "normal_looking"
    POTENTIALLY_SUSPICIOUS = "potentially_suspicious"
    HIGH_SUSPICION = "high_suspicion"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class SuspicionFlag(StrEnum):
    """Indicators a human reviewer observed on the profile."""

    REPETITIVE_PROMOTIONAL = "repetitive_promotional"
    REPEATED_IDENTICAL_CONTENT = "repeated_identical_content"
    IMPERSONATION = "impersonation"
    SPAM_INTERACTIONS = "spam_interactions"
    SUSPICIOUS_LINK_IN_CONTENT = "suspicious_link_in_content"


class RecommendationCategory(StrEnum):
    NON_FOLLOWER = "non_follower"
    POTENTIALLY_INACTIVE = "potentially_inactive"
    BOTH = "non_follower_and_inactive"
    POTENTIALLY_SUSPICIOUS = "potentially_suspicious"
    RECENTLY_ACTIVE = "recently_active"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"
    PROTECTED = "protected"
    NOT_FOLLOWED = "not_followed"  # you do not follow this account: nothing to clean up


ACTIONABLE_CATEGORIES = frozenset(
    {
        RecommendationCategory.NON_FOLLOWER,
        RecommendationCategory.POTENTIALLY_INACTIVE,
        RecommendationCategory.BOTH,
        RecommendationCategory.POTENTIALLY_SUSPICIOUS,
    }
)


class ReviewState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"  # recommendation accepted; the unfollow has NOT happened yet
    REJECTED = "rejected"  # keep following
    SKIPPED = "skipped"  # decide later
    COMPLETED = "completed"  # user confirmed they unfollowed manually on Instagram


class ReviewAction(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"
    SKIP = "skip"
    PROTECT = "protect"
    COMPLETE = "complete"
    RESET = "reset"


class ObservationSource(StrEnum):
    MANUAL = "manual"
    BROWSER_REVIEW = "browser_review"
    DEMO = "demo"


LABELS: dict[str, str] = {
    # activity
    "recently_active": "Recently active",
    "potentially_inactive": "Potentially inactive",
    "insufficient_evidence": "Insufficient evidence",
    "unknown": "Unknown",
    # suspicion
    "normal_looking": "Normal-looking",
    "potentially_suspicious": "Potentially suspicious",
    "high_suspicion": "High suspicion",
    # categories
    "non_follower": "Non-follower",
    "non_follower_and_inactive": "Non-follower + inactive",
    "protected": "Protected",
    "not_followed": "Not followed",
    # review
    "pending": "Pending",
    "approved": "Approved (awaiting manual unfollow)",
    "rejected": "Rejected (keep)",
    "skipped": "Skipped",
    "completed": "Unfollowed manually",
    # content / evidence
    "post": "Post",
    "reel": "Reel",
    "story": "Story",
    "other": "Other",
    "content_seen": "Content seen",
    "none_visible": "None visible",
    "low": "Low",
    "medium": "Medium",
    "high": "High",
    # flags
    "repetitive_promotional": "Repetitive promotional content",
    "repeated_identical_content": "Repeated identical content",
    "impersonation": "Possible impersonation",
    "spam_interactions": "Spam comments / DMs",
    "suspicious_link_in_content": "Suspicious links in content",
}


def label(value: object) -> str:
    if value is None:
        return ""
    key = str(value)
    return LABELS.get(key, key.replace("_", " ").capitalize())
