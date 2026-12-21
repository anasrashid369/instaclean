import pytest

from app.core.normalize import fix_mojibake, normalize_username, profile_url, username_from_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Alice", "alice"),
        ("  @Bob.Smith_ ", "bob.smith_"),
        ("https://www.instagram.com/Carol_9/", "carol_9"),
        ("instagram.com/dave", "dave"),
        ("https://www.instagram.com/_u/erin", "erin"),
        ("https://instagram.com/frank?igsh=abc", "frank"),
        ("https://www.instagram.com/p/ABC123/", None),
        ("https://example.com/alice", None),
        ("https://help.instagram.com/", None),
        ("https://about.instagram.com/blog", None),
        ("https://m.instagram.com/grace/", "grace"),
        ("has space", None),
        ("", None),
        (None, None),
        ("a" * 31, None),
        ("emoji😀", None),
    ],
)
def test_normalize_username(raw, expected):
    assert normalize_username(raw) == expected


def test_username_from_url_rejects_non_instagram_hosts():
    assert username_from_url("https://instagram.com.evil.example/alice") is None


def test_profile_url_requires_normalized_input():
    assert profile_url("alice") == "https://www.instagram.com/alice/"
    with pytest.raises(ValueError):
        profile_url("Alice")
    with pytest.raises(ValueError):
        profile_url("../../etc")


def test_fix_mojibake():
    assert fix_mojibake("Jos\u00c3\u00a9") == "José"
    assert fix_mojibake("plain") == "plain"
