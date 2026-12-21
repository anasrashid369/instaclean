from __future__ import annotations

import json
import os
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # headless UI tests

from app.context import AppContext
from app.core.config import AppSettings

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=UTC)  # fixed, safely in the past
TS = int(datetime(2024, 5, 1, tzinfo=UTC).timestamp())


def followers_json(names: list[str]) -> list[dict]:
    return [{"title": "", "media_list_data": [], "string_list_data": [
        {"href": f"https://www.instagram.com/{n}", "value": n, "timestamp": TS}]} for n in names]


def following_json(names: list[str], *, new_format: bool = True) -> dict:
    if new_format:
        entries = [{"title": n, "string_list_data": [
            {"href": f"https://www.instagram.com/_u/{n}", "timestamp": TS}]} for n in names]
    else:
        entries = [{"title": "", "media_list_data": [], "string_list_data": [
            {"href": f"https://www.instagram.com/{n}", "value": n, "timestamp": TS}]}
            for n in names]
    return {"relationships_following": entries}


def make_zip(path: Path, following: list[str] | None, followers: list[str] | None,
             extra: dict[str, str | bytes] | None = None) -> Path:
    root = "connections/followers_and_following"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        if followers is not None:
            zf.writestr(f"{root}/followers_1.json", json.dumps(followers_json(followers)))
        if following is not None:
            zf.writestr(f"{root}/following.json", json.dumps(following_json(following)))
        for name, data in (extra or {}).items():
            zf.writestr(name, data)
    return path


@pytest.fixture
def ctx() -> AppContext:
    c = AppContext.in_memory(AppSettings())
    c.analysis.clock = lambda: NOW
    yield c
    c.close()


@pytest.fixture
def file_ctx(tmp_path: Path) -> AppContext:
    c = AppContext.open(tmp_path / "data")
    yield c
    c.close()
