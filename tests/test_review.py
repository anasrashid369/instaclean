import pytest

from app.context import AppContext
from app.core.enums import RecommendationCategory, ReviewAction, ReviewState
from app.core.errors import InvalidTransitionError
from tests.conftest import make_zip

A = ReviewAction


@pytest.fixture
def setup(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", list("abcdef"), ["a"]))
    ids = {r.username: r.id for r in ctx.queries.accounts()}
    return ctx, ids


def test_queue_contains_actionable_only(setup):
    ctx, _ids = setup
    names = {r.username for r in ctx.queries.accounts(ctx.reviews.queue_account_ids())}
    assert names == set("bcdef")


def test_approve_is_not_completion(setup):
    ctx, ids = setup
    assert ctx.reviews.apply(ids["b"], A.APPROVE) is ReviewState.APPROVED
    row = ctx.queries.account(ids["b"])
    assert row.is_following  # approval never implies the unfollow happened
    assert ids["b"] not in ctx.reviews.queue_account_ids()
    assert ids["b"] in ctx.reviews.approved_account_ids()
    assert ctx.reviews.cleanup_history() == []


def test_complete_requires_explicit_confirmation(setup):
    ctx, ids = setup
    ctx.reviews.apply(ids["b"], A.APPROVE)
    with pytest.raises(InvalidTransitionError):
        ctx.reviews.apply(ids["b"], A.COMPLETE)
    ctx.reviews.apply(ids["b"], A.COMPLETE, confirm_manual_unfollow=True, note="done")
    row = ctx.queries.account(ids["b"])
    assert row.review_state == ReviewState.COMPLETED
    assert not row.is_following
    assert row.category == RecommendationCategory.NOT_FOLLOWED
    hist = ctx.reviews.cleanup_history()
    assert len(hist) == 1 and hist[0].username == "b"
    assert hist[0].category == RecommendationCategory.NON_FOLLOWER
    assert hist[0].approved_at is not None and hist[0].note == "done"


def test_cannot_complete_without_approval(setup):
    ctx, ids = setup
    with pytest.raises(InvalidTransitionError):
        ctx.reviews.apply(ids["c"], A.COMPLETE, confirm_manual_unfollow=True)


def test_reject_skip_reset(setup):
    ctx, ids = setup
    ctx.reviews.apply(ids["c"], A.REJECT)
    assert ids["c"] not in ctx.reviews.queue_account_ids()
    ctx.reviews.apply(ids["d"], A.SKIP)
    queue = ctx.reviews.queue_account_ids()
    assert queue[-1] == ids["d"]  # skipped go to the back
    ctx.reviews.apply(ids["c"], A.RESET)
    assert ids["c"] in ctx.reviews.queue_account_ids()
    with pytest.raises(InvalidTransitionError):
        ctx.reviews.apply(ids["e"], A.RESET)


def test_protect_from_review(setup):
    ctx, ids = setup
    ctx.reviews.apply(ids["e"], A.PROTECT, protect_reason="colleague")
    assert ctx.whitelist.is_protected("e")
    assert ids["e"] not in ctx.reviews.queue_account_ids()
    assert ctx.reviews.review_history(ids["e"])[0].action == "protect"


def test_cannot_approve_non_actionable(setup):
    ctx, ids = setup
    with pytest.raises(InvalidTransitionError):
        ctx.reviews.apply(ids["a"], A.APPROVE)  # follows back, no evidence


def test_reimport_with_stale_export_keeps_completed_out_of_queue(setup, tmp_path):
    ctx, ids = setup
    ctx.reviews.apply(ids["b"], A.APPROVE)
    ctx.reviews.apply(ids["b"], A.COMPLETE, confirm_manual_unfollow=True)
    report = ctx.importer.import_paths(make_zip(tmp_path / "old.zip", list("abcdef"), ["a"]))
    assert any("marked as unfollowed" in w for w in report.warnings)
    assert ids["b"] not in ctx.reviews.queue_account_ids()


def test_history_persists_across_restart(tmp_path):
    root = tmp_path / "data"
    c = AppContext.open(root)
    c.importer.import_paths(make_zip(tmp_path / "e.zip", ["x", "y"], []))
    xid = next(r.id for r in c.queries.accounts() if r.username == "x")
    c.reviews.apply(xid, A.APPROVE, note="n1")
    c.reviews.apply(xid, A.COMPLETE, confirm_manual_unfollow=True)
    c.close()
    c2 = AppContext.open(root)
    try:
        hist = c2.reviews.review_history(xid)
        assert [h.action for h in hist] == ["complete", "approve"]
        assert c2.reviews.cleanup_history()[0].username == "x"
    finally:
        c2.close()
