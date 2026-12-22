"""Run mode state machine and the pacing count it relies on."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.core.enums import ReviewAction
from app.services.cleanup_run import CleanupRun, RunOutcome
from tests.conftest import make_zip


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 6, 1, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


def test_run_walks_every_account_once_and_counts_outcomes():
    clock = Clock()
    run = CleanupRun([3, 1, 3, 2, 4], clock=clock)
    assert run.total == 4 and run.current == 3 and run.position == 1  # deduped, order kept
    assert run.record(RunOutcome.CONFIRMED) == 1
    clock.now += timedelta(seconds=10)
    run.record(RunOutcome.SKIPPED)
    run.record(RunOutcome.PROTECTED)
    run.record(RunOutcome.FAILED)
    assert run.finished and run.current is None and run.position == 4
    s = run.summary()
    assert s.handled == 4 and all(s.counts[o] == 1 for o in RunOutcome)
    assert run.seconds_per_account() == pytest.approx(2.5)
    assert "4 of 4 handled in 0m 10s" in s.text()
    with pytest.raises(RuntimeError):
        run.record(RunOutcome.CONFIRMED)


def test_soft_limit_prompts_once_and_counts_only_confirmations():
    run = CleanupRun([1, 2, 3, 4], confirmed_today_before=1, soft_daily_limit=3)
    run.record(RunOutcome.SKIPPED)
    run.record(RunOutcome.CONFIRMED)
    assert run.confirmed_today == 2 and not run.needs_limit_prompt()
    run.record(RunOutcome.CONFIRMED)
    assert run.over_soft_limit and run.needs_limit_prompt()
    run.limit_acknowledged = True
    assert not run.needs_limit_prompt() and run.over_soft_limit


def test_empty_run_is_finished():
    run = CleanupRun([])
    assert run.finished and run.total == 0 and run.summary().handled == 0


def test_completed_count_since(ctx, tmp_path):
    ctx.importer.import_paths([make_zip(tmp_path / "e.zip", list("abc"), [])])
    ids = ctx.reviews.queue_account_ids()
    for aid in ids[:2]:
        ctx.reviews.apply(aid, ReviewAction.APPROVE)
        ctx.reviews.apply(aid, ReviewAction.COMPLETE, confirm_manual_unfollow=True)
    now = datetime.now(UTC)
    assert ctx.reviews.completed_count_since(now - timedelta(minutes=5)) == 2
    assert ctx.reviews.completed_count_since(now + timedelta(minutes=5)) == 0
