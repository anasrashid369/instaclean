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
