import pytest

from app.core.enums import (
    ContentType,
    RecommendationCategory,
    ReviewAction,
    ReviewState,
    SuspicionFlag,
)
from app.core.errors import ProtectedAccountError
from app.core.schemas import ActivityObservationInput, ProfileObservationInput
from tests.conftest import NOW, make_zip


def _id(ctx, username):
    return next(r.id for r in ctx.queries.accounts() if r.username == username)


def _make_worst_case(ctx, tmp_path, username="victim"):
    """An account meeting every cleanup condition: non-follower, inactive, high suspicion."""
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", [username, "other"], []))
    acc_id = _id(ctx, username)
    ctx.observations.record_inspection(
        acc_id,
        [ActivityObservationInput.seen_days_ago(ContentType.POST, 400, now=NOW),
         ActivityObservationInput.seen_days_ago(ContentType.REEL, 400, now=NOW),
         ActivityObservationInput.none_visible(ContentType.STORY, now=NOW)],
        ProfileObservationInput(bio="crypto forex trading signals, f4f", observed_at=NOW,
                                external_url="https://bit.ly/x",
                                flags=frozenset({SuspicionFlag.REPETITIVE_PROMOTIONAL})),
    )
    row = ctx.queries.account(acc_id)
    assert row.category == RecommendationCategory.BOTH
    return acc_id


def test_protected_account_meeting_all_conditions_excluded_from_queue(ctx, tmp_path):
    acc_id = _make_worst_case(ctx, tmp_path)
    assert acc_id in ctx.reviews.queue_account_ids()
    ctx.whitelist.add("@Victim", reason="best friend")
    assert acc_id not in ctx.reviews.queue_account_ids()
    row = ctx.queries.account(acc_id)
    assert row.category == RecommendationCategory.PROTECTED
    assert row.actionable is False and row.protected


def test_protection_survives_recompute_and_reimport(ctx, tmp_path):
    acc_id = _make_worst_case(ctx, tmp_path)
    ctx.whitelist.add("victim")
    ctx.analysis.recompute()
    ctx.importer.import_paths(make_zip(tmp_path / "again.zip", ["victim", "other"], []))
    assert acc_id not in ctx.reviews.queue_account_ids()


def test_whitelist_before_import_applies_on_import(ctx, tmp_path):
    ctx.whitelist.add("future_friend")
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["future_friend", "b"], []))
    queue_names = {r.username for r in ctx.queries.accounts(ctx.reviews.queue_account_ids())}
    assert queue_names == {"b"}


def test_queue_query_enforces_whitelist_even_if_assessment_is_stale(ctx, tmp_path):
    acc_id = _make_worst_case(ctx, tmp_path)
    # Simulate a stale/corrupt assessment by inserting protection without recompute.
    from app.database.models import ProtectedAccount

    with ctx.db.session() as s:
        s.add(ProtectedAccount(username="victim"))
    assert acc_id not in ctx.reviews.queue_account_ids()
    with pytest.raises(ProtectedAccountError):
        ctx.reviews.apply(acc_id, ReviewAction.APPROVE)


def test_protecting_an_approved_account_cancels_approval(ctx, tmp_path):
    acc_id = _make_worst_case(ctx, tmp_path)
    ctx.reviews.apply(acc_id, ReviewAction.APPROVE)
    assert acc_id in ctx.reviews.approved_account_ids()
    ctx.whitelist.add("victim")
    assert acc_id not in ctx.reviews.approved_account_ids()
    assert ctx.queries.account(acc_id).review_state == ReviewState.PENDING
    with pytest.raises(ProtectedAccountError):
        ctx.reviews.apply(acc_id, ReviewAction.APPROVE)


def test_unprotect_returns_account_to_queue(ctx, tmp_path):
    acc_id = _make_worst_case(ctx, tmp_path)
    ctx.whitelist.add("victim")
    assert ctx.whitelist.remove("victim")
    assert acc_id in ctx.reviews.queue_account_ids()


def test_add_search_notes_and_invalid(ctx):
    assert ctx.whitelist.add("Alice", reason="Sister", note="never remove")
    assert not ctx.whitelist.add("alice", reason="Family")  # update, not duplicate
    entries = ctx.whitelist.list()
    assert len(entries) == 1 and entries[0].reason == "Family"
    assert entries[0].note == "never remove"
    assert ctx.whitelist.list("fam")[0].username == "alice"
    assert ctx.whitelist.list("zzz") == []
    with pytest.raises(ValueError):
        ctx.whitelist.add("not valid!")


def test_bulk_import_and_export(ctx, tmp_path):
    text = "username,reason,note\nAlice,friend,\n@bob,,\nhttps://instagram.com/carol/,work\n" \
           "bad name\n# comment\n\nalice,dup\n"
    res = ctx.whitelist.bulk_import_text(text, default_reason="bulk")
    assert (res.added, res.updated, res.invalid) == (3, 1, ["bad name"])
    reasons = {e.username: e.reason for e in ctx.whitelist.list()}
    assert reasons == {"alice": "dup", "bob": "bulk", "carol": "work"}
    out = tmp_path / "wl.csv"
    assert ctx.whitelist.export_csv(out) == 3
    assert "carol" in out.read_text(encoding="utf-8-sig")


def test_whitelist_persists_across_restarts(file_ctx, tmp_path):
    from app.context import AppContext

    file_ctx.whitelist.add("keepme", reason="r")
    root = file_ctx.paths.root
    file_ctx.close()
    reopened = AppContext.open(root)
    try:
        assert reopened.whitelist.is_protected("KeepMe")
    finally:
        reopened.close()
