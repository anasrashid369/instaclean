from datetime import timedelta

from app.core.enums import ActivityStatus, Confidence, ContentType, EvidenceKind
from app.services.activity import ActivityEvidence, classify_activity
from tests.conftest import NOW

SEEN, NONE = EvidenceKind.CONTENT_SEEN, EvidenceKind.NONE_VISIBLE


def seen(ctype, days_ago, observed_days_ago=0, conf=Confidence.MEDIUM):
    return ActivityEvidence(ctype, SEEN, NOW - timedelta(days=observed_days_ago),
                            NOW - timedelta(days=days_ago), conf)


def none(ctype, observed_days_ago=0):
    return ActivityEvidence(ctype, NONE, NOW - timedelta(days=observed_days_ago))


def classify(obs, **kw):
    return classify_activity(obs, now=NOW, **kw)


def test_old_post_but_recent_story_is_recently_active():
    r = classify([seen(ContentType.POST, 365), seen(ContentType.STORY, 2)])
    assert r.status is ActivityStatus.RECENTLY_ACTIVE
    assert r.last_activity_type is ContentType.STORY
    assert r.last_activity_at == NOW - timedelta(days=2)
    assert "Story" in r.reasons[0]


def test_recent_reel_is_recently_active():
    r = classify([seen(ContentType.REEL, 5)])
    assert r.status is ActivityStatus.RECENTLY_ACTIVE


def test_regular_reels_with_old_photos_not_inactive():
    r = classify([seen(ContentType.POST, 400), seen(ContentType.REEL, 12),
                  seen(ContentType.REEL, 40)])
    assert r.status is ActivityStatus.RECENTLY_ACTIVE


def test_no_observations_is_unknown():
    r = classify([])
    assert r.status is ActivityStatus.UNKNOWN
    assert r.last_activity_at is None


def test_no_observable_content_is_insufficient_evidence():
    r = classify([none(ContentType.POST), none(ContentType.REEL), none(ContentType.STORY)])
    assert r.status is ActivityStatus.INSUFFICIENT_EVIDENCE
    assert r.last_activity_at is None  # never invented


def test_no_visible_content_now_but_historical_evidence_is_inactive():
    # Months ago we saw an old post; a fresh check now shows posts/reels with nothing newer.
    r = classify([seen(ContentType.POST, 300, observed_days_ago=120),
                  none(ContentType.POST), none(ContentType.REEL)])
    assert r.status is ActivityStatus.POTENTIALLY_INACTIVE


def test_old_content_fully_checked_is_potentially_inactive():
    r = classify([seen(ContentType.POST, 200), seen(ContentType.REEL, 150)])
    assert r.status is ActivityStatus.POTENTIALLY_INACTIVE
    assert r.confidence is Confidence.LOW  # stories unchecked
    r2 = classify([seen(ContentType.POST, 200), seen(ContentType.REEL, 150),
                   none(ContentType.STORY)])
    assert r2.confidence is Confidence.MEDIUM
    assert all(r.confidence is not Confidence.HIGH for r in (r, r2))


def test_missing_story_data_is_not_evidence_of_inactivity():
    # Only posts checked: reels unknown -> cannot conclude inactivity.
    r = classify([seen(ContentType.POST, 365)])
    assert r.status is ActivityStatus.INSUFFICIENT_EVIDENCE


def test_stale_checks_are_not_adequate_evidence():
    r = classify([seen(ContentType.POST, 300, observed_days_ago=60),
                  seen(ContentType.REEL, 300, observed_days_ago=60)])
    assert r.status is ActivityStatus.INSUFFICIENT_EVIDENCE


def test_threshold_is_configurable():
    obs = [seen(ContentType.POST, 45), seen(ContentType.REEL, 45)]
    assert classify(obs, threshold_days=30).status is ActivityStatus.POTENTIALLY_INACTIVE
    assert classify(obs, threshold_days=60).status is ActivityStatus.RECENTLY_ACTIVE


def test_boundary_exactly_threshold_counts_as_recent():
    assert classify([seen(ContentType.POST, 30)]).status is ActivityStatus.RECENTLY_ACTIVE
