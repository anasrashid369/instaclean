from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.context import AppContext
from app.core.enums import ActivityStatus, ContentType, EvidenceKind
from app.core.schemas import ActivityObservationInput, ProfileObservationInput
from app.services.demo import seed_demo
from app.services.export_service import safe_cell, write_csv
from tests.conftest import NOW, make_zip


def test_observation_input_validation():
    with pytest.raises(ValidationError):
        ActivityObservationInput(content_type=ContentType.POST,
                                 evidence=EvidenceKind.CONTENT_SEEN)  # no date
    with pytest.raises(ValidationError):
        ActivityObservationInput(content_type=ContentType.POST, evidence=EvidenceKind.NONE_VISIBLE,
                                 content_at=NOW, observed_at=NOW)
    with pytest.raises(ValidationError):
        ActivityObservationInput(content_type=ContentType.POST, evidence=EvidenceKind.CONTENT_SEEN,
                                 content_at=NOW + timedelta(days=3), observed_at=NOW)
    with pytest.raises(ValidationError):
        ActivityObservationInput(content_type=ContentType.POST, evidence=EvidenceKind.CONTENT_SEEN,
                                 content_at=datetime(2024, 1, 1), observed_at=NOW)  # naive


def test_recording_story_flips_account_to_recently_active(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["a"], ["a"]))
    aid = ctx.queries.accounts()[0].id
    ctx.observations.record_inspection(aid, [
        ActivityObservationInput.seen_days_ago(ContentType.POST, 365, now=NOW),
        ActivityObservationInput.seen_days_ago(ContentType.STORY, 2, now=NOW),
    ])
    row = ctx.queries.account(aid)
    assert row.activity_status == ActivityStatus.RECENTLY_ACTIVE
    assert len(ctx.observations.list_for(aid)) == 2
    story = next(o for o in ctx.observations.list_for(aid) if o.content_type == "story")
    ctx.observations.delete(story.id)
    assert ctx.queries.account(aid).activity_status == ActivityStatus.INSUFFICIENT_EVIDENCE


def test_profile_observation_none_means_unchanged(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["a"], []))
    aid = ctx.queries.accounts()[0].id
    ctx.observations.record_inspection(aid, [], ProfileObservationInput(
        bio="hello", follower_count=10, observed_at=NOW))
    ctx.observations.record_inspection(aid, [], ProfileObservationInput(observed_at=NOW))
    row = ctx.queries.account(aid)
    assert row.bio == "hello"


def test_csv_injection_guard(tmp_path):
    assert safe_cell("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe_cell(True) == "yes"
    assert safe_cell(["a", "b"]) == "a | b"
    p = tmp_path / "x.csv"
    assert write_csv(p, ["h"], [["+1"], ["ok"]]) == 2
    assert "'+1" in p.read_text(encoding="utf-8-sig")


def test_demo_seed_runs_real_pipeline(tmp_path):
    ctx = AppContext.open(tmp_path / "demo", demo=True)
    try:
        info = seed_demo(ctx, size=90)
        rows = ctx.queries.accounts()
        assert all(r.username.startswith("demo.") for r in rows)
        assert info["following"] == 90
        stats = ctx.queries.dashboard()
        assert stats.activity["recently_active"] > 0
        assert stats.activity["potentially_inactive"] > 0
        assert stats.suspicion["potentially_suspicious"] + stats.suspicion["high_suspicion"] > 0
        assert stats.cleanups_completed == 1
        protected_ids = {r.id for r in rows if r.protected}
        assert protected_ids and not protected_ids & set(ctx.reviews.queue_account_ids())
    finally:
        ctx.close()


def test_dashboard_counts(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", list("abcd"), list("acz")))
    st = ctx.queries.dashboard()
    assert (st.following, st.followers, st.mutual, st.non_followers, st.fans) == (4, 3, 2, 2, 1)
    assert st.imports == 1 and st.last_import_at <= datetime.now(UTC)
