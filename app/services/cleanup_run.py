"""Run mode: a fast, *manual* pass over the approved list.

InstaClean opens each approved profile; the user unfollows on Instagram themselves and then
tells InstaClean what happened. This module only tracks the pass (position, outcomes, timing,
pacing). It performs no browser action, and it records nothing in the database by itself: the
UI calls ``ReviewService`` for that, so the whitelist and transition rules still apply.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum


class RunOutcome(StrEnum):
    CONFIRMED = "confirmed"  # user confirmed they unfollowed manually
    SKIPPED = "skipped"  # left approved, for later
    PROTECTED = "protected"  # moved to the whitelist
    FAILED = "failed"  # profile could not be opened (deleted, renamed, network)


@dataclass
class RunSummary:
    counts: dict[RunOutcome, int]
    handled: int
    total: int
    elapsed: timedelta

    def text(self) -> str:
        mins, secs = divmod(int(self.elapsed.total_seconds()), 60)
        parts = [f"{self.counts[o]} {o.value}" for o in RunOutcome if self.counts[o]]
        return (f"{self.handled} of {self.total} handled in {mins}m {secs:02d}s"
                + (f" ({', '.join(parts)})" if parts else ""))


@dataclass
class CleanupRun:
    account_ids: list[int]
    confirmed_today_before: int = 0
    soft_daily_limit: int = 100
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    outcomes: dict[int, RunOutcome] = field(default_factory=dict)
    index: int = 0
    started_at: datetime = field(init=False)
    limit_acknowledged: bool = False

    def __post_init__(self) -> None:
        self.account_ids = list(dict.fromkeys(self.account_ids))  # dedupe, keep order
        self.started_at = self.clock()

    # ---------------------------------------------------------------- position
    @property
    def total(self) -> int:
        return len(self.account_ids)

    @property
    def finished(self) -> bool:
        return self.index >= self.total

    @property
    def current(self) -> int | None:
        return None if self.finished else self.account_ids[self.index]

    @property
    def position(self) -> int:
        """1-based position of the current account (``total`` once finished)."""
        return min(self.index + 1, self.total)

    # ---------------------------------------------------------------- progress
    def record(self, outcome: RunOutcome) -> int | None:
        """Record the outcome for the current account and advance. Returns the next id."""
        cur = self.current
        if cur is None:
            raise RuntimeError("run is already finished")
        self.outcomes[cur] = outcome
        self.index += 1
        return self.current

    def count(self, outcome: RunOutcome) -> int:
        return sum(1 for o in self.outcomes.values() if o is outcome)

    @property
    def confirmed_today(self) -> int:
        return self.confirmed_today_before + self.count(RunOutcome.CONFIRMED)

    @property
    def over_soft_limit(self) -> bool:
        return self.confirmed_today >= self.soft_daily_limit

    def needs_limit_prompt(self) -> bool:
        """True once, when today's confirmations reach the soft limit."""
        return self.over_soft_limit and not self.limit_acknowledged

    def elapsed(self) -> timedelta:
        return self.clock() - self.started_at

    def seconds_per_account(self) -> float | None:
        handled = len(self.outcomes)
        return self.elapsed().total_seconds() / handled if handled else None

    def summary(self) -> RunSummary:
        return RunSummary({o: self.count(o) for o in RunOutcome}, len(self.outcomes),
                          self.total, self.elapsed())
