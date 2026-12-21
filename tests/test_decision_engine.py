import itertools

import pytest

from app.core.enums import ActivityStatus, Confidence, RecommendationCategory, SuspicionLevel
from app.services.activity import ActivityResult
from app.services.decision_engine import RelationshipFacts, decide
from app.services.suspicion import SuspicionResult

C = RecommendationCategory


def act(status=ActivityStatus.UNKNOWN):
    return ActivityResult(status, Confidence.MEDIUM, None, None, ["r"])


def sus(level=SuspicionLevel.INSUFFICIENT_EVIDENCE, score=0.0):
    return SuspicionResult(level, score, ["s"])


@pytest.mark.parametrize(
    ("follower", "activity", "suspicion", "expected", "actionable"),
    [
        (False, ActivityStatus.POTENTIALLY_INACTIVE, SuspicionLevel.NORMAL_LOOKING, C.BOTH, True),
        (False, ActivityStatus.UNKNOWN, SuspicionLevel.INSUFFICIENT_EVIDENCE, C.NON_FOLLOWER, True),
        (False, ActivityStatus.RECENTLY_ACTIVE, SuspicionLevel.NORMAL_LOOKING, C.NON_FOLLOWER,
         True),
        (True, ActivityStatus.POTENTIALLY_INACTIVE, SuspicionLevel.NORMAL_LOOKING,
         C.POTENTIALLY_INACTIVE, True),
        (True, ActivityStatus.RECENTLY_ACTIVE, SuspicionLevel.HIGH_SUSPICION,
         C.POTENTIALLY_SUSPICIOUS, True),
        (True, ActivityStatus.RECENTLY_ACTIVE, SuspicionLevel.NORMAL_LOOKING, C.RECENTLY_ACTIVE,
         False),
        (True, ActivityStatus.INSUFFICIENT_EVIDENCE, SuspicionLevel.INSUFFICIENT_EVIDENCE,
         C.INSUFFICIENT_EVIDENCE, False),
        (True, ActivityStatus.UNKNOWN, SuspicionLevel.NORMAL_LOOKING, C.INSUFFICIENT_EVIDENCE,
         False),
    ],
)
def test_categories(follower, activity, suspicion, expected, actionable):
    rec = decide(RelationshipFacts(True, follower), act(activity), sus(suspicion), protected=False)
    assert rec.category is expected
    assert rec.actionable is actionable
    assert rec.reasons


def test_protection_overrides_every_combination():
    for follower, a, s in itertools.product(
        (True, False), list(ActivityStatus), list(SuspicionLevel)
    ):
        rec = decide(RelationshipFacts(True, follower), act(a), sus(s, 9.0), protected=True,
                     protected_reason="family")
        assert rec.category is C.PROTECTED
        assert rec.actionable is False
        assert "family" in rec.reasons[0]


def test_not_followed_is_never_actionable():
    rec = decide(RelationshipFacts(False, True), act(ActivityStatus.POTENTIALLY_INACTIVE),
                 sus(SuspicionLevel.HIGH_SUSPICION), protected=False)
    assert rec.category is C.NOT_FOLLOWED and not rec.actionable


def test_both_ranks_above_single_reason():
    both = decide(RelationshipFacts(True, False), act(ActivityStatus.POTENTIALLY_INACTIVE),
                  sus(), protected=False)
    nf = decide(RelationshipFacts(True, False), act(), sus(), protected=False)
    assert both.priority > nf.priority
