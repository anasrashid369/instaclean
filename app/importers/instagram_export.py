"""Parser for Instagram's "Download Your Information" export (JSON and HTML).

The export layout has changed several times, so files are located by name pattern *and*
by content, and entries are read defensively:

* followers:  ``followers_1.json`` (top-level list) / legacy ``{"relationships_followers": []}``
* following:  ``{"relationships_following": [...]}`` — username in ``string_list_data[].value``
  (older) or in the entry ``title`` with only an ``href`` (2024+).
* HTML variants: anchors pointing at instagram.com profile URLs, with the follow date taken
  from the text after the anchor when it is in a recognised (English) format.
* legacy ``connections.json`` (2018-2020): ``{"followers": {name: iso_date}, "following": ...}``.

Dates are only ever read from the export; when one is missing or unreadable it stays ``None``.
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
_LEGACY_NAME = re.compile(r"^connections\.json$", re.I)
# Requests *you* sent that were not accepted yet. ``recent_follow_requests`` is a different
# list (recently sent, accepted or not) and is deliberately not matched.
_PENDING_NAME = re.compile(r"^pending_follow_requests(_\d+)?\.(json|html?)$", re.I)
_PENDING_KEY = "relationships_follow_requests_sent"
_MAX_TIMESTAMP = 4102444800  # 2100-01-01
_MS_THRESHOLD = 100_000_000_000  # larger values are millisecond timestamps
_KEY_KIND: dict[str, ListKind] = {
    "relationships_following": "following",
    "relationships_followers": "followers",
}
# HTML exports print English dates like "Feb 12, 2023, 10:21 AM" (spacing/commas vary).
# Parsed with a regex rather than strptime so the result never depends on the OS locale.
_HTML_DATE = re.compile(
    r"^(?P<mon>[A-Za-z]{3,9})\.?\s+(?P<day>\d{1,2}),?\s+(?P<year>\d{4})"
    r"(?:,?\s+(?P<h>\d{1,2}):(?P<m>\d{2})(?::(?P<s>\d{2}))?\s*(?P<ampm>[AaPp]\.?[Mm]\.?)?)?$"
)
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_YEARISH = re.compile(r"\b(19|20)\d\d\b")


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
    pending: dict[str, Relationship] = field(default_factory=dict)
    has_pending: bool = False
    own_username: str | None = None
    own_display_name: str | None = None
    files_used: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    duplicates_removed: int = 0
    invalid_records: int = 0


def _ts(value: Any) -> datetime | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value > _MS_THRESHOLD:
        value = value / 1000
    if value <= 0 or value > _MAX_TIMESTAMP:
        return None
    return datetime.fromtimestamp(value, UTC)


def _iso(value: Any) -> datetime | None:
    """Legacy exports store ISO strings; naive values are taken as UTC (as Instagram wrote them)."""
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    dt = dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)
    return dt if 0 < dt.timestamp() <= _MAX_TIMESTAMP else None


def _html_date(text: str) -> tuple[datetime | None, bool]:
    """Parse an HTML-export date. Returns (date, looked_like_a_date). HTML exports do not
    state a timezone, so the result is approximate (taken as UTC)."""
    cleaned = " ".join(text.replace("\u202f", " ").replace("\xa0", " ").split())
    if not cleaned or not _YEARISH.search(cleaned):
        return None, False
    m = _HTML_DATE.match(cleaned)
    month = _MONTHS.get(m["mon"][:3].lower()) if m else None
    if m is None or month is None:
        return None, True
    hour, minute, sec = int(m["h"] or 0), int(m["m"] or 0), int(m["s"] or 0)
    if m["ampm"]:
        if not 1 <= hour <= 12:
            return None, True
        hour = hour % 12 + (12 if m["ampm"][0].lower() == "p" else 0)
    try:
        return datetime(int(m["year"]), month, int(m["day"]), hour, minute, sec,
                        tzinfo=UTC), True
    except ValueError:
        return None, True


def _classify_name(name: str) -> ListKind | None:
    base = PurePosixPath(name).name
    if _FOLLOWERS_NAME.match(base):
        return "followers"
    if _FOLLOWING_NAME.match(base):
        return "following"
    return None


def _classify_json(data: Any) -> ListKind | None:
    # Exact keys only: e.g. "relationships_following_hashtags" is NOT the following list.
    if isinstance(data, dict):
        for key in data:
            kind = _KEY_KIND.get(str(key).lower())
            if kind is not None:
                return kind
    return None


def _json_entries(data: Any) -> list[Any] | None:
    """Return the list of relationship entries, or None if the shape is unrecognised."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key, value in data.items():
            if str(key).lower() in _KEY_KIND and isinstance(value, list):
                return value
        if "string_list_data" in data:
            return [data]
    return None


def _legacy_connections(data: Any) -> dict[ListKind, tuple[list[Relationship], int]]:
    """2018-2020 ``connections.json``: ``{"followers": {username: iso_date}, ...}``."""
    out: dict[ListKind, tuple[list[Relationship], int]] = {}
    if not isinstance(data, dict):
        return out
    for kind in ("followers", "following"):
        section = data.get(kind)
        if isinstance(section, dict):
            items = list(section.items())
        elif isinstance(section, list):
            items = [(v, None) for v in section]
        else:
            continue
        rels: list[Relationship] = []
        invalid = 0
        for raw, when in items:
            name = normalize_username(raw) if isinstance(raw, str) else None
            if name is None:
                invalid += 1
            else:
                rels.append(Relationship(name, _iso(when)))
        out[kind] = (rels, invalid)  # type: ignore[index]
    return out


def _pending_entries(data: Any) -> list[Any] | None:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key, value in data.items():
            if str(key).lower() == _PENDING_KEY and isinstance(value, list):
                return value
    return None


def _pending_to_relationship(entry: Any) -> Relationship | None:
    """2025+ exports: ``{"label_values": [{"label": "Username", "value": ...}, {"label":
    "URL", ...}], "timestamp": ...}``; older ones use the ``string_list_data`` shape."""
    if isinstance(entry, dict) and isinstance(entry.get("label_values"), list):
        by_label: dict[str, Any] = {}
        for lv in entry["label_values"]:
            if isinstance(lv, dict) and isinstance(lv.get("label"), str):
                by_label.setdefault(lv["label"].strip().lower(), lv.get("value"))
        ts = _ts(entry.get("timestamp"))
        for raw in (by_label.get("username"),
                    username_from_url(by_label["url"]) if isinstance(by_label.get("url"), str)
                    else None):
            name = normalize_username(raw) if isinstance(raw, str) else None
            if name:
                return Relationship(name, ts)
        return None
    return _entry_to_relationship(entry)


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
    """Collects (href, anchor text, text that follows until the next anchor)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.anchors: list[tuple[str, str, list[str]]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)
        elif self.anchors and data.strip():
            self.anchors[-1][2].append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            self.anchors.append((self._href, "".join(self._text).strip(), []))
            self._href = None


def _html_relationships(text: str) -> tuple[list[Relationship], int, int]:
    """Returns (relationships, invalid records, dates present but not understood)."""
    collector = _AnchorCollector()
    collector.feed(text)
    found: list[Relationship] = []
    invalid = unparsed_dates = 0
    for href, anchor_text, trailing in collector.anchors:
        try:
            host = (urlparse(href).hostname or "").lower()
        except ValueError:
            continue
        if host not in PROFILE_HOSTS:
            continue  # help/about/external links are not relationship entries
        name = normalize_username(username_from_url(href)) or normalize_username(anchor_text)
        if not name:
            invalid += 1
            continue
        when: datetime | None = None
        for chunk in trailing[:3]:
            when, datelike = _html_date(chunk)
            if when is not None:
                break
            if datelike:
                unparsed_dates += 1
                break
        found.append(Relationship(name, when))
    return found, invalid, unparsed_dates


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
    pending: list[Relationship] = []
    pending_json = False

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
        if _LEGACY_NAME.match(base):
            try:
                legacy = _legacy_connections(json.loads(_decode(source.read(fname))))
            except ValueError:
                result.warnings.append(f"malformed JSON skipped: {base}")
                continue
            for lkind, (lrels, linvalid) in legacy.items():
                add(lkind, lrels, linvalid, fname)
                json_kinds_found.add(lkind)
            if not legacy:
                result.warnings.append(f"unrecognised structure skipped: {base}")
            continue
        if _PENDING_NAME.match(base):
            try:
                pdata = json.loads(_decode(source.read(fname)))
            except ValueError:
                result.warnings.append(f"malformed JSON skipped: {base}")
                continue
            pentries = _pending_entries(pdata)
            if pentries is None:
                result.warnings.append(f"unrecognised structure skipped: {base}")
                continue
            for entry in pentries:
                rel = _pending_to_relationship(entry)
                if rel is None:
                    result.invalid_records += 1
                else:
                    pending.append(rel)
            result.has_pending = pending_json = True
            result.files_used.append(fname)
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

    unparsed_dates = 0
    for fname in html_files:
        if _PENDING_NAME.match(PurePosixPath(fname).name):
            if pending_json:
                continue
            try:
                prels, pinvalid, bad_dates = _html_relationships(_decode(source.read(fname)))
            except Exception:
                result.warnings.append(f"could not parse HTML: {PurePosixPath(fname).name}")
                continue
            unparsed_dates += bad_dates
            pending.extend(prels)
            result.invalid_records += pinvalid
            result.has_pending = True
            result.files_used.append(fname)
            continue
        kind = _classify_name(fname)
        if kind is None or kind in json_kinds_found:
            continue  # prefer JSON when both formats are present
        try:
            rels, invalid, bad_dates = _html_relationships(_decode(source.read(fname)))
        except Exception:  # html.parser is lenient; guard anyway
            result.warnings.append(f"could not parse HTML: {PurePosixPath(fname).name}")
            continue
        unparsed_dates += bad_dates
        add(kind, rels, invalid, fname)
    if unparsed_dates:
        result.warnings.append(f"{unparsed_dates} HTML date(s) in an unrecognised format were "
                               "ignored (usernames were still imported)")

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
    for rel in pending:
        if rel.username == result.own_username:
            continue
        existing = result.pending.get(rel.username)
        if existing is None:
            result.pending[rel.username] = rel
        elif existing.timestamp is None or (rel.timestamp and rel.timestamp > existing.timestamp):
            existing.timestamp = rel.timestamp  # keep the newest request date

    if not (result.has_followers or result.has_following or result.has_pending):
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
