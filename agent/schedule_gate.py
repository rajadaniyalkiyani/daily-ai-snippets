"""Decides whether the hourly workflow run should generate today's snippet.

The cron fires every hour. Each day gets one deterministic target hour inside a
window (derived from the date + repo name). A run proceeds only when the target
hour has been reached and nothing was generated yet today. Using ">=" instead of
"==" means a delayed or dropped scheduled run is simply caught up later.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import os


def today_utc() -> dt.date:
    """Today in UTC. AGENT_TODAY=YYYY-MM-DD overrides it (handy for testing)."""
    override = os.environ.get("AGENT_TODAY")
    if override:
        return dt.date.fromisoformat(override)
    return dt.datetime.now(dt.timezone.utc).date()


def target_hour(day: dt.date, seed: str, start: int, end: int) -> int:
    digest = hashlib.sha256(f"{day.isoformat()}|{seed}".encode()).hexdigest()
    return start + int(digest, 16) % (end - start)


def should_run(history: dict, seed: str, start: int, end: int,
               now: dt.datetime | None = None) -> bool:
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.date()
    if history.get("last_run_date") == today.isoformat():
        return False
    return now.hour >= target_hour(today, seed, start, end)
