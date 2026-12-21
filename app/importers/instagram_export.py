"""Parser for Instagram's "Download Your Information" export (JSON and HTML).

The export layout has changed several times, so files are located by name pattern *and*
by content, and entries are read defensively:

* followers:  ``followers_1.json`` (top-level list) / legacy ``{"relationships_followers": []}``
* following:  ``{"relationships_following": [...]}`` — username in ``string_list_data[].value``
  (older) or in the entry ``title`` with only an ``href`` (2024+).
* HTML variants: anchors pointing at instagram.com profile URLs.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any, Literal
from urllib.parse import urlparse

from app.core.errors import ExportImportError
from app.core.normalize import PROFILE_HOSTS, fix_mojibake, normalize_username, username_from_url
from app.importers.sources import ExportSource, open_source

ListKind = Literal["followers", "following"]

_FOLLOWERS_NAME = re.compile(r"^followers(_\d+)?\.(json|html?)$", re.I)
_FOLLOWING_NAME = re.compile(r"^following(_\d+)?\.(json|html?)$", re.I)
_PROFILE_NAME = re.compile(r"^personal_information\.json$", re.I)
_MAX_TIMESTAMP = 4102444800  # 2100-01-01


@dataclass
class Relationship:
    username: str
    timestamp: datetime | None = None


@dataclass
class ParsedExport:
    source_name: str
    source_type: str
    followers: dict[str, Relationship] = field(default_factory=dict)
    following: dict[str, Relationship] = field(default_factory=dict)
    has_followers: bool = False
    has_following: bool = False
    own_username: str | None = None
    own_display_name: str | None = None
    files_used: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duplicates_removed: int = 0
    invalid_records: int = 0


def _ts(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value <= 0 or value > _MAX_TIMESTAMP:
        return None
    return datetime.fromtimestamp(value, UTC)


def _classify_name(name: str) -> ListKind | None:
    base = PurePosixPath(name).name
    if _FOLLOWERS_NAME.match(base):
        return "followers"
    if _FOLLOWING_NAME.match(base):
        return "following"
    return None


def _classify_json(data: Any) -> ListKind | None:
    if isinstance(data, dict):
        keys = " ".join(data.keys()).lower()
        if "relationships_following" in keys:
            return "following"
        if "relationships_followers" in keys:
            return "followers"
    return None


def _json_entries(data: Any) -> list[Any] | None:
    """Return the list of relationship entries, or None if the shape is unrecognised."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key, value in data.items():
            if key.lower().startswith("relationships_") and isinstance(value, list):
                return value
        if "string_list_data" in data:
            return [data]
    return None


def _entry_to_relationship(entry: Any) -> Relationship | None:
    if not isinstance(entry, dict):
        return None
    candidates: list[tuple[Any, Any]] = []
    sld = entry.get("string_list_data")
    if isinstance(sld, list):
        for item in sld:
            if isinstance(item, dict):
                ts = item.get("timestamp")
                candidates.append((item.get("value"), ts))
                href = item.get("href")
                if isinstance(href, str):
                    candidates.append((username_from_url(href), ts))
    title = entry.get("title")
    fallback_ts = candidates[0][1] if candidates else entry.get("timestamp")
    candidates.append((title, fallback_ts))
    for raw, ts in candidates:
        name = normalize_username(raw) if isinstance(raw, str) else None
        if name:
            return Relationship(name, _ts(ts))
    return None


class _AnchorCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hrefs: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.hrefs.append((self._href, "".join(self._text).strip()))
            self._href = None


def _html_relationships(text: str) -> tuple[list[Relationship], int]:
    collector = _AnchorCollector()
    collector.feed(text)
    found: list[Relationship] = []
    invalid = 0
    for href, anchor_text in collector.hrefs:
        try:
            host = (urlparse(href).hostname or "").lower()
        except ValueError:
            continue
        if host not in PROFILE_HOSTS:
            continue  # help/about/external links are not relationship entries
        name = normalize_username(username_from_url(href)) or normalize_username(anchor_text)
        if name:
            found.append(Relationship(name))
        else:
            invalid += 1
    return found, invalid


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _extract_profile(data: Any, result: ParsedExport) -> None:
    try:
        smd = data["profile_user"][0]["string_map_data"]
    except (KeyError, IndexError, TypeError):
        return
    if not isinstance(smd, dict):
        return
    for key, value in smd.items():
        v = value.get("value") if isinstance(value, dict) else None
        if not isinstance(v, str):
            continue
        k = key.lower()
        if k == "username":
            result.own_username = normalize_username(v)
        elif k == "name":
            result.own_display_name = fix_mojibake(v)[:255]


def parse_source(source: ExportSource) -> ParsedExport:
    result = ParsedExport(source_name=source.name, source_type=source.kind)
    result.warnings.extend(source.warnings)
    files = source.list_files()
    json_files = [f for f in files if f.lower().endswith(".json")]
    html_files = [f for f in files if not f.lower().endswith(".json")]

    collected: dict[ListKind, list[Relationship]] = {"followers": [], "following": []}
    json_kinds_found: set[ListKind] = set()

    def add(kind: ListKind, rels: list[Relationship], invalid: int, fname: str) -> None:
        collected[kind].extend(rels)
        result.invalid_records += invalid
        result.files_used.append(fname)
        if kind == "followers":
            result.has_followers = True
        else:
            result.has_following = True

    for fname in json_files:
        base = PurePosixPath(fname).name
        name_kind = _classify_name(fname)
        if _PROFILE_NAME.match(base):
            try:
                _extract_profile(json.loads(_decode(source.read(fname))), result)
            except ValueError:
                result.warnings.append(f"could not parse profile file: {base}")
            continue
        if name_kind is None and len(files) > 1 and source.kind != "files":
            continue  # unrelated file inside a full export
        try:
            data = json.loads(_decode(source.read(fname)))
        except ValueError:
            if name_kind is not None or source.kind == "files":
                result.warnings.append(f"malformed JSON skipped: {base}")
            continue
        kind = _classify_json(data) or name_kind
        entries = _json_entries(data)
        if kind is None or entries is None:
            if name_kind is not None or source.kind == "files":
                result.warnings.append(f"unrecognised structure skipped: {base}")
            continue
        rels: list[Relationship] = []
        invalid = 0
        for entry in entries:
            rel = _entry_to_relationship(entry)
            if rel is None:
                invalid += 1
            else:
                rels.append(rel)
        add(kind, rels, invalid, fname)
        json_kinds_found.add(kind)

    for fname in html_files:
        kind = _classify_name(fname)
        if kind is None or kind in json_kinds_found:
            continue  # prefer JSON when both formats are present
        try:
            rels, invalid = _html_relationships(_decode(source.read(fname)))
        except Exception:  # html.parser is lenient; guard anyway
            result.warnings.append(f"could not parse HTML: {PurePosixPath(fname).name}")
            continue
        add(kind, rels, invalid, fname)

    for kind in ("followers", "following"):
        target = result.followers if kind == "followers" else result.following
        for rel in collected[kind]:
            if result.own_username and rel.username == result.own_username:
                continue
            existing = target.get(rel.username)
            if existing is not None:
                result.duplicates_removed += 1
                if existing.timestamp is None:
                    existing.timestamp = rel.timestamp
                continue
            target[rel.username] = rel

    if not result.has_followers and not result.has_following:
        raise ExportImportError(
            "No followers or following data was found. Select the Instagram export ZIP, "
            "its extracted folder, or the followers/following JSON or HTML files."
        )
    if not result.has_followers:
        result.warnings.append("no followers file found; follower data was not updated")
    if not result.has_following:
        result.warnings.append("no following file found; following data was not updated")
    if result.invalid_records:
        result.warnings.append(f"{result.invalid_records} record(s) without a valid username")
    return result


def parse_export(paths: Path | list[Path]) -> ParsedExport:
    source = open_source(paths)
    try:
        return parse_source(source)
    finally:
        source.close()
