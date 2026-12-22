"""Filesystem locations and persisted user settings."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_data_dir() -> Path:
    env = os.environ.get("INSTACLEAN_DATA_DIR")
    if env:
        return Path(env)
    if getattr(sys, "frozen", False):
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "InstaClean"
    return PROJECT_ROOT / "data"


@dataclass(frozen=True)
class AppPaths:
    root: Path

    @classmethod
    def for_mode(cls, base: Path, *, demo: bool) -> AppPaths:
        return cls(base / "demo" if demo else base)

    @property
    def database(self) -> Path:
        return self.root / "instaclean.sqlite3"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def browser_profile(self) -> Path:
        return self.root / "browser_profile"

    @property
    def settings_file(self) -> Path:
        return self.root / "settings.json"

    def ensure(self) -> None:
        for p in (self.root, self.backups, self.logs, self.exports):
            p.mkdir(parents=True, exist_ok=True)


BrowserChannel = Literal["msedge", "chrome", "chromium"]


class AppSettings(BaseModel):
    inactivity_threshold_days: int = Field(30, ge=1, le=3650)
    observation_freshness_days: int = Field(14, ge=1, le=365)
    browser_channel: BrowserChannel = "msedge"
    browser_persistent_profile: bool = True
    # Run mode warns (never blocks) once this many manual unfollows were confirmed today.
    daily_unfollow_soft_limit: int = Field(100, ge=1, le=1000)

    @classmethod
    def load(cls, path: Path) -> AppSettings:
        if not path.exists():
            return cls()
        try:
            return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, ValidationError):
            return cls()

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(self.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(path)
