from app.core.enums import SuspicionFlag, SuspicionLevel
from app.services.suspicion import ProfileEvidence, assess_suspicion
from tests.conftest import NOW


def test_no_profile_photo_alone_is_insufficient_evidence():
    r = assess_suspicion(ProfileEvidence("someone", has_profile_photo=False))
    assert r.level is SuspicionLevel.INSUFFICIENT_EVIDENCE
    assert r.score == 0


def test_all_weak_signals_never_make_an_account_suspicious():
    ev = ProfileEvidence("user123456789", bio="", has_profile_photo=False, follower_count=2,
                         following_count=5000, post_count=0, profile_observed_at=NOW)
    r = assess_suspicion(ev)
    assert r.level is SuspicionLevel.NORMAL_LOOKING
    assert r.score == 0
    assert any("not treated as suspicious" in x for x in r.reasons)


def test_unreviewed_weak_signals_are_insufficient():
    ev = ProfileEvidence("x", has_profile_photo=False, follower_count=1, following_count=5000,
                         post_count=0)
    assert assess_suspicion(ev).level is SuspicionLevel.INSUFFICIENT_EVIDENCE


def test_clean_reviewed_profile_is_normal_looking():
    r = assess_suspicion(ProfileEvidence("x", bio="Coffee and film.", profile_observed_at=NOW,
                                         external_url="https://example.com"))
    assert r.level is SuspicionLevel.NORMAL_LOOKING


def test_spam_bio_and_shortener_is_suspicious():
    r = assess_suspicion(ProfileEvidence(
        "x", bio="Earn $500 daily with crypto trading signals",
        external_url="https://bit.ly/abc", profile_observed_at=NOW))
    assert r.level is SuspicionLevel.POTENTIALLY_SUSPICIOUS
    assert any("shortener" in x for x in r.reasons)


def test_strong_indicators_plus_weak_support_reach_high():
    r = assess_suspicion(ProfileEvidence(
        "x", bio="f4f dm for promo", external_url="http://203.0.113.9/win",
        has_profile_photo=False, follower_count=3, profile_observed_at=NOW,
        flags=frozenset({SuspicionFlag.REPEATED_IDENTICAL_CONTENT})))
    assert r.level is SuspicionLevel.HIGH_SUSPICION


def test_weak_signals_are_capped():
    base = ProfileEvidence("x", bio="giveaway: you won! claim your prize",
                           profile_observed_at=NOW)
    weak = ProfileEvidence("x12345678", bio=base.bio, profile_observed_at=NOW,
                           has_profile_photo=False, follower_count=1, following_count=9000,
                           post_count=0)
    assert assess_suspicion(weak).score - assess_suspicion(base).score == 2.0


def test_reviewer_flag_alone_is_counted():
    r = assess_suspicion(ProfileEvidence(
        "x", profile_observed_at=NOW, flags=frozenset({SuspicionFlag.IMPERSONATION})))
    assert r.level is SuspicionLevel.POTENTIALLY_SUSPICIOUS
