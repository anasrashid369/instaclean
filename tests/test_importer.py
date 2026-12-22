import json
import zipfile

import pytest

from app.core.errors import ExportImportError
from app.importers.instagram_export import parse_export
from tests.conftest import followers_json, following_json, make_zip


def test_zip_import_new_and_old_formats(tmp_path):
    p = make_zip(tmp_path / "export.zip", ["a", "b", "c"], ["a", "x"])
    parsed = parse_export(p)
    assert set(parsed.following) == {"a", "b", "c"}
    assert set(parsed.followers) == {"a", "x"}
    assert parsed.following["a"].timestamp is not None
    assert parsed.source_type == "zip"


def test_old_following_format_with_value(tmp_path):
    f = tmp_path / "following.json"
    f.write_text(json.dumps(following_json(["Alice", "bob"], new_format=False)))
    parsed = parse_export([f])
    assert set(parsed.following) == {"alice", "bob"}
    assert not parsed.has_followers
    assert any("no followers file" in w for w in parsed.warnings)


def test_json_files_selected_individually_detected_by_content(tmp_path):
    a = tmp_path / "my_following_dump.json"
    a.write_text(json.dumps(following_json(["a", "b"])))
    b = tmp_path / "followers_1.json"
    b.write_text(json.dumps(followers_json(["a"])))
    parsed = parse_export([a, b])
    assert set(parsed.following) == {"a", "b"}
    assert set(parsed.followers) == {"a"}


def test_directory_import_and_multiple_follower_pages(tmp_path):
    root = tmp_path / "instagram-export" / "connections" / "followers_and_following"
    root.mkdir(parents=True)
    (root / "followers_1.json").write_text(json.dumps(followers_json(["a", "b"])))
    (root / "followers_2.json").write_text(json.dumps(followers_json(["c", "b"])))
    (root / "following.json").write_text(json.dumps(following_json(["a"])))
    parsed = parse_export(tmp_path / "instagram-export")
    assert set(parsed.followers) == {"a", "b", "c"}
    assert parsed.duplicates_removed == 1


def test_duplicates_are_removed_with_normalization(tmp_path):
    p = make_zip(tmp_path / "e.zip", ["Alice", "alice", "@ALICE", "bob"], ["bob", "Bob"])
    parsed = parse_export(p)
    assert set(parsed.following) == {"alice", "bob"}
    assert set(parsed.followers) == {"bob"}
    assert parsed.duplicates_removed == 3


def test_records_without_usernames_are_counted(tmp_path):
    data = following_json(["good"])
    data["relationships_following"].append({"title": "", "string_list_data": []})
    data["relationships_following"].append({"title": "bad name!", "string_list_data": [{}]})
    data["relationships_following"].append("garbage")
    p = make_zip(tmp_path / "e.zip", None, ["x"],
                 {"connections/followers_and_following/following.json": json.dumps(data)})
    parsed = parse_export(p)
    assert set(parsed.following) == {"good"}
    assert parsed.invalid_records == 3


def test_own_username_is_excluded(tmp_path):
    profile = {"profile_user": [{"string_map_data": {"Username": {"value": "me"}}}]}
    p = make_zip(tmp_path / "e.zip", ["me", "a"], ["me", "a"],
                 {"personal_information/personal_information/personal_information.json":
                  json.dumps(profile)})
    parsed = parse_export(p)
    assert parsed.own_username == "me"
    assert "me" not in parsed.following and "me" not in parsed.followers


def test_malformed_json_is_reported_not_crashing(tmp_path):
    p = make_zip(tmp_path / "e.zip", ["a"], None,
                 {"connections/followers_and_following/followers_1.json": "{not json"})
    parsed = parse_export(p)
    assert set(parsed.following) == {"a"}
    assert any("malformed JSON" in w for w in parsed.warnings)


def test_no_relationship_data_raises(tmp_path):
    p = tmp_path / "e.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("your_activity/likes.json", "{}")
    with pytest.raises(ExportImportError):
        parse_export(p)


def test_not_a_zip_raises(tmp_path):
    p = tmp_path / "fake.zip"
    p.write_bytes(b"this is not a zip")
    with pytest.raises(ExportImportError):
        parse_export(p)


def test_unsafe_zip_member_paths_are_skipped(tmp_path):
    p = make_zip(tmp_path / "e.zip", ["a"], ["a"],
                 {"../../evil/following.json": json.dumps(following_json(["evil"]))})
    parsed = parse_export(p)
    assert "evil" not in parsed.following
    assert any("unsafe" in w for w in parsed.warnings)


def test_zip_bomb_ratio_is_skipped(tmp_path):
    p = make_zip(tmp_path / "e.zip", ["a"], None,
                 {"connections/followers_and_following/followers_1.json":
                  "[" + " " * 5_000_000 + "]"})
    parsed = parse_export(p)
    assert not parsed.has_followers
    assert any("compression ratio" in w for w in parsed.warnings)


def test_html_export(tmp_path):
    root = tmp_path / "exp" / "connections" / "followers_and_following"
    root.mkdir(parents=True)
    (root / "followers_1.html").write_text(
        '<html><body><div><a target="_blank" href="https://www.instagram.com/Alice">Alice</a>'
        '</div><div><a href="https://www.instagram.com/bob">bob</a></div>'
        '<a href="https://help.instagram.com/">help</a></body></html>', encoding="utf-8")
    (root / "following.html").write_text(
        '<a href="https://www.instagram.com/_u/carol">carol</a>'
        '<a href="https://www.instagram.com/alice">alice</a>', encoding="utf-8")
    parsed = parse_export(tmp_path / "exp")
    assert set(parsed.followers) == {"alice", "bob"}
    assert set(parsed.following) == {"carol", "alice"}


def test_json_preferred_over_html_when_both_present(tmp_path):
    root = tmp_path / "exp"
    root.mkdir()
    (root / "following.json").write_text(json.dumps(following_json(["fromjson"])))
    (root / "following.html").write_text('<a href="https://www.instagram.com/fromhtml">x</a>')
    parsed = parse_export(root)
    assert set(parsed.following) == {"fromjson"}


# ---------------------------------------------------------------- format variants
def test_similarly_named_lists_are_not_mistaken_for_following(tmp_path):
    """Hashtags you follow live under a key that *contains* 'relationships_following'."""
    hashtags = tmp_path / "following_hashtags.json"
    hashtags.write_text(json.dumps({"relationships_following_hashtags": [
        {"title": "", "string_list_data": [
            {"href": "https://www.instagram.com/explore/tags/travel", "value": "travel"}]}]}))
    real = tmp_path / "following.json"
    real.write_text(json.dumps(following_json(["alice"])))
    parsed = parse_export([hashtags, real])
    assert set(parsed.following) == {"alice"}
    assert any("following_hashtags.json" in w for w in parsed.warnings)


def test_legacy_connections_json(tmp_path):
    p = tmp_path / "legacy.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr("connections.json", json.dumps({
            "followers": {"Alice": "2019-03-01T10:00:00", "bob": "2019-04-02T08:30:00+02:00"},
            "following": {"alice": "2019-02-01T00:00:00", "carol": "not a date",
                          "bad name!": "2019-01-01T00:00:00"},
            "blocked_users": {"spam": "2019-01-01T00:00:00"},
        }))
    parsed = parse_export(p)
    assert set(parsed.followers) == {"alice", "bob"}
    assert set(parsed.following) == {"alice", "carol"}
    assert parsed.followers["bob"].timestamp.isoformat() == "2019-04-02T06:30:00+00:00"
    assert parsed.following["carol"].timestamp is None  # never invented
    assert parsed.invalid_records == 1


def test_millisecond_timestamps(tmp_path):
    f = tmp_path / "followers_1.json"
    f.write_text(json.dumps([{"string_list_data": [
        {"href": "https://www.instagram.com/a", "value": "a", "timestamp": 1714521600000}]}]))
    parsed = parse_export([f])
    assert parsed.followers["a"].timestamp.year == 2024


def test_html_export_dates_are_parsed_when_recognised(tmp_path):
    root = tmp_path / "exp"
    root.mkdir()
    (root / "following.html").write_text(
        '<div><div><a href="https://www.instagram.com/alice">alice</a></div>'
        '<div>Feb 12, 2023, 10:21 PM</div></div>'
        '<div><div><a href="https://www.instagram.com/bob">bob</a></div>'
        '<div>12 févr. 2023 22:21</div></div>'
        '<div><div><a href="https://www.instagram.com/carol">carol</a></div></div>',
        encoding="utf-8")
    parsed = parse_export(root)
    assert parsed.following["alice"].timestamp.isoformat() == "2023-02-12T22:21:00+00:00"
    assert parsed.following["bob"].timestamp is None  # not English → left unknown
    assert parsed.following["carol"].timestamp is None
    assert any("1 HTML date(s)" in w for w in parsed.warnings)


@pytest.mark.parametrize(("text", "expected"), [
    ("Jan 5, 2024 12:05 AM", "2024-01-05T00:05:00"),
    ("Dec 31, 2023 12:59 pm", "2023-12-31T12:59:00"),
    ("September 3, 2021", "2021-09-03T00:00:00"),
    ("Feb 12, 2023 10:21\u202fAM", "2023-02-12T10:21:00"),
])
def test_html_date_formats(text, expected):
    from app.importers.instagram_export import _html_date

    when, _ = _html_date(text)
    assert when is not None and when.replace(tzinfo=None).isoformat() == expected


@pytest.mark.parametrize("text", ["Feb 30, 2023", "13:00 PM Feb 1, 2023", "Mai 3, 2023"])
def test_html_date_rejects_invalid(text):
    from app.importers.instagram_export import _html_date

    assert _html_date(text) == (None, True)
