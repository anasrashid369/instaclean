"""Synthetic demo data. Every username is generated and prefixed ``demo.`` — no real data.

The demo goes through the *real* pipeline: a synthetic export ZIP is written in Instagram's
format and imported with the production importer, then synthetic observations are recorded
through the observation service.
"""

from __future__ import annotations

import json
import random
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from app.core.enums import ContentType, ObservationSource, ReviewAction, SuspicionFlag
from app.core.schemas import ActivityObservationInput, ProfileObservationInput

_ADJ = ["sunny", "urban", "quiet", "wild", "retro", "cosmic", "golden", "misty", "bold", "lazy",
        "salty", "rapid", "velvet", "paper", "neon", "humble"]
_NOUN = ["kitchen", "lens", "trails", "studio", "garden", "beats", "pixels", "notes", "harbor",
         "bakery", "atlas", "canvas", "cycle", "loft", "fox", "orbit"]

SPAM_BIOS = [
    "Earn $500 daily with crypto trading signals! DM for promo",
    "Forex & Bitcoin passive income. Free followers giveaway",
    "Follow for follow! f4f s4s dm for promotion",
]
CLEAN_BIOS = ["Coffee, film cameras and long walks.", "Weekend hiker. Bad at puns.",
              "Ceramics + plants", "Design student", ""]
SPAM_LINKS = ["https://bit.ly/demo-offer", "http://198.51.100.7/win", "https://claim-prize.xyz"]


def demo_usernames(count: int, rng: random.Random) -> list[str]:
    names: set[str] = set()
    while len(names) < count:
        names.add(f"demo.{rng.choice(_ADJ)}_{rng.choice(_NOUN)}{rng.randint(1, 99)}")
    return sorted(names)


def _entry_followers(username: str, ts: int) -> dict:
    return {"title": "", "media_list_data": [], "string_list_data": [
        {"href": f"https://www.instagram.com/{username}", "value": username, "timestamp": ts}]}


def _entry_following(username: str, ts: int) -> dict:
    return {"title": username, "string_list_data": [
        {"href": f"https://www.instagram.com/_u/{username}", "timestamp": ts}]}


def write_synthetic_export(
    path: Path, following: list[str], followers: list[str], *, own_username: str = "demo.me",
    now: datetime | None = None, seed: int = 7, pending: list[str] | None = None,
) -> Path:
    """Write a ZIP that mirrors the structure of an Instagram DYI JSON export."""
    rng = random.Random(seed)
    now = now or datetime.now(UTC)
    base = int(now.timestamp())

    def ts() -> int:
        return base - rng.randint(1, 1500) * 86400

    root = "connections/followers_and_following"
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{root}/followers_1.json",
                    json.dumps([_entry_followers(u, ts()) for u in followers], indent=1))
        zf.writestr(f"{root}/following.json", json.dumps(
            {"relationships_following": [_entry_following(u, ts()) for u in following]},
            indent=1))
        zf.writestr("personal_information/personal_information/personal_information.json",
                    json.dumps({"profile_user": [{"string_map_data": {
                        "Username": {"value": own_username}, "Name": {"value": "Demo User"}}}]}))
        # 2025+ shape: label_values with Username/URL, timestamp on the entry.
        prng = random.Random(seed + 1)
        zf.writestr(f"{root}/pending_follow_requests.json", json.dumps([
            {"timestamp": base - prng.randint(0, 900) * 86400 - prng.randint(0, 86399),
             "media": [], "label_values": [
                 {"label": "URL", "value": f"https://www.instagram.com/{u}"},
                 {"label": "Name", "value": ""},
                 {"label": "Username", "value": u}]}
            for u in (pending or [])], indent=1))
    return path


def seed_demo(ctx, *, seed: int = 42, size: int = 120) -> dict[str, int]:  # type: ignore[no-untyped-def]
    """Populate *ctx* (a demo AppContext) with a realistic synthetic dataset."""
    rng = random.Random(seed)
    now = datetime.now(UTC)
    pool = demo_usernames(size + size // 3, rng)
    following = pool[:size]
    mutual = rng.sample(following, k=int(size * 0.55))
    fans = pool[size:]
    prng = random.Random(seed + 1)  # separate stream: keeps the main demo data unchanged
    taken = set(pool)
    pending: list[str] = []
    while len(pending) < max(5, size // 5):
        name = f"demo.req_{prng.choice(_ADJ)}_{prng.choice(_NOUN)}{prng.randint(1, 99)}"
        if name not in taken:
            taken.add(name)
            pending.append(name)
    # An earlier export, so the Changes page has something to compare: a few accounts you
    # since unfollowed, a few new follows, and followers gained and lost.
    gone = [f"demo.old_{prng.choice(_NOUN)}{i}" for i in range(3)]
    lost_fans = [f"demo.left_{prng.choice(_NOUN)}{i}" for i in range(4)]
    earlier = write_synthetic_export(
        ctx.paths.root / "demo_export_earlier.zip", following[:-5] + gone,
        mutual[: len(mutual) - 6] + fans + lost_fans, now=now, seed=seed + 2)
    if not ctx.importer.import_paths(earlier).ok:
        raise RuntimeError("demo baseline import failed")
    zip_path = write_synthetic_export(ctx.paths.root / "demo_export.zip", following,
                                      mutual + fans, now=now, seed=seed, pending=pending)
    report = ctx.importer.import_paths(zip_path)
    if not report.ok:
        raise RuntimeError(f"demo import failed: {report.error}")

    rows = {r.username: r for r in ctx.queries.accounts(following_only=True)}
    names = sorted(rows)
    rng.shuffle(names)
    src = ObservationSource.DEMO
    seen = ActivityObservationInput.seen_days_ago
    none = ActivityObservationInput.none_visible

    def inspect(u: str, act: list[ActivityObservationInput],
                prof: ProfileObservationInput | None = None) -> None:
        ctx.observations.record_inspection(rows[u].id, act, prof)

    buckets = {"story": names[0:12], "reel": names[12:24], "inactive": names[24:44],
               "partial": names[44:54], "empty": names[54:60], "spam": names[60:66],
               "clean": names[66:80]}
    for u in buckets["story"]:  # old posts, but a Story today → recently active
        inspect(u, [seen(ContentType.POST, rng.randint(200, 500), now=now, source=src),
                    seen(ContentType.STORY, 0, now=now, source=src, confidence="high")])
    for u in buckets["reel"]:  # regular Reels, stale photos → recently active
        inspect(u, [seen(ContentType.POST, rng.randint(90, 400), now=now, source=src),
                    seen(ContentType.REEL, rng.randint(1, 20), now=now, source=src)])
    for u in buckets["inactive"]:  # everything old, fully checked → potentially inactive
        acts = [seen(ContentType.POST, rng.randint(120, 900), now=now, source=src),
                seen(ContentType.REEL, rng.randint(150, 900), now=now, source=src)]
        if rng.random() < 0.6:
            acts.append(none(ContentType.STORY, now=now, source=src))
        inspect(u, acts)
    for u in buckets["partial"]:  # only old posts checked → insufficient evidence
        inspect(u, [seen(ContentType.POST, rng.randint(100, 700), now=now, source=src)])
    for u in buckets["empty"]:  # nothing visible (private/empty) → insufficient evidence
        inspect(u, [none(ContentType.POST, now=now, source=src),
                    none(ContentType.REEL, now=now, source=src)],
                ProfileObservationInput(is_private=True, has_profile_photo=False, post_count=0,
                                        observed_at=now))
    for u in buckets["spam"]:
        inspect(u, [seen(ContentType.POST, rng.randint(0, 10), now=now, source=src)],
                ProfileObservationInput(
                    bio=rng.choice(SPAM_BIOS), external_url=rng.choice(SPAM_LINKS),
                    has_profile_photo=rng.random() < 0.5, follower_count=rng.randint(3, 40),
                    following_count=rng.randint(2000, 7000), post_count=rng.randint(30, 300),
                    flags=frozenset({SuspicionFlag.REPETITIVE_PROMOTIONAL}), observed_at=now))
    for u in buckets["clean"]:
        inspect(u, [], ProfileObservationInput(
            bio=rng.choice(CLEAN_BIOS), has_profile_photo=rng.random() < 0.7,
            follower_count=rng.randint(5, 3000), following_count=rng.randint(50, 900),
            post_count=rng.randint(0, 400), observed_at=now))

    # Protected accounts — including ones that meet every cleanup condition.
    for u in buckets["inactive"][:2] + buckets["spam"][:1]:
        ctx.whitelist.add(u, reason="Demo: close friend", note="Synthetic demo entry")
    ctx.whitelist.add("demo.family_member1", reason="Demo: family (not yet imported)")

    queue = ctx.reviews.queue_account_ids()
    if len(queue) >= 6:
        ctx.reviews.apply(queue[0], ReviewAction.APPROVE, note="demo approval")
        ctx.reviews.apply(queue[1], ReviewAction.APPROVE)
        ctx.reviews.apply(queue[1], ReviewAction.COMPLETE, confirm_manual_unfollow=True,
                          note="demo: unfollowed manually")
        ctx.reviews.apply(queue[2], ReviewAction.REJECT, note="demo: keep")
        ctx.reviews.apply(queue[3], ReviewAction.SKIP)
    return {"following": len(following), "followers": len(mutual) + len(fans)}
