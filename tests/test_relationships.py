from app.core.enums import RecommendationCategory
from tests.conftest import make_zip


def test_non_followers_following_minus_followers(ctx, tmp_path):
    report = ctx.importer.import_paths(make_zip(tmp_path / "e.zip", list("abcd"), list("ac")))
    assert report.ok
    assert ctx.queries.non_follower_usernames() == ["b", "d"]
    assert report.non_followers == 2
    cats = {r.username: r.category for r in ctx.queries.accounts()}
    assert cats["b"] == RecommendationCategory.NON_FOLLOWER
    assert cats["a"] == RecommendationCategory.INSUFFICIENT_EVIDENCE


def test_normalization_is_consistent_across_lists(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "e.zip", ["Alice", "BOB"], ["alice", "@bob"]))
    assert ctx.queries.non_follower_usernames() == []


def test_reimport_updates_snapshot(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", list("abcd"), list("ac")))
    ctx.importer.import_paths(make_zip(tmp_path / "2.zip", list("abd"), list("ab")))
    assert ctx.queries.non_follower_usernames() == ["d"]
    rows = {r.username: r for r in ctx.queries.accounts()}
    assert not rows["c"].is_following
    assert rows["c"].category == RecommendationCategory.NOT_FOLLOWED
    assert len(ctx.queries.import_history()) == 2


def test_partial_reimport_keeps_missing_list(ctx, tmp_path):
    ctx.importer.import_paths(make_zip(tmp_path / "1.zip", list("abc"), list("a")))
    report = ctx.importer.import_paths(make_zip(tmp_path / "2.zip", list("abcd"), None))
    assert report.ok and any("no followers" in w for w in report.warnings)
    assert ctx.queries.non_follower_usernames() == ["b", "c", "d"]


def test_failed_import_is_recorded(ctx, tmp_path):
    bad = tmp_path / "bad.zip"
    bad.write_bytes(b"nope")
    report = ctx.importer.import_paths(bad)
    assert not report.ok and report.error
    hist = ctx.queries.import_history()
    assert hist[0].status == "failed"
    assert hist[0].source_name == "bad.zip"  # never the full path
