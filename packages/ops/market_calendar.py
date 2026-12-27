#!/usr/bin/env python3
"""NYSE/Nasdaq session calendar: holidays and 1 PM early closes.

Rule 2026-12-24. Until now the machinery knew weekdays only: the X
digest burned Grok quota on Thanksgiving (2026-11-26) ruling stale
posts, every weekday job was set to run again on Christmas Day and
New Year's Day, trigger evaluation treated 16:00 ET as the core-hours
bound even on a 13:00 early-close day (a latent extended-hours fire),
and converted-trigger session arithmetic counted holidays as sessions.

This module is the single source: discovery scripts skip closed days
(--force overrides for a manual run), triggers never fire on a closed
day or at/after that day's actual close, and session counting skips
holidays.

Dates verified 2026-12-24 against the NYSE/Nasdaq 2026-2027 lists
(TradeStation market-hours guide, checked against the exchange pages;
the board's market_events.yaml already carried Dec 24 early close /
Dec 25 closed / Jan 1 closed). Extend annually when the exchanges
publish the next year — beyond the table, weekdays are assumed to be
full sessions, so a stale table degrades to the old behaviour, never
to silently skipping a real session.
"""
from __future__ import annotations

from datetime import date as date_cls, timedelta

# Full-day closures (NYSE and Nasdaq observe the same list).
HOLIDAYS: dict[date_cls, str] = {
    date_cls(2026, 1, 1): "New Year's Day",
    date_cls(2026, 1, 19): "Martin Luther King Jr. Day",
    date_cls(2026, 2, 16): "Washington's Birthday",
    date_cls(2026, 4, 3): "Good Friday",
    date_cls(2026, 5, 25): "Memorial Day",
    date_cls(2026, 6, 19): "Juneteenth",
    date_cls(2026, 7, 3): "Independence Day (observed)",
    date_cls(2026, 9, 7): "Labor Day",
    date_cls(2026, 11, 26): "Thanksgiving Day",
    date_cls(2026, 12, 25): "Christmas Day",
    date_cls(2027, 1, 1): "New Year's Day",
    date_cls(2027, 1, 18): "Martin Luther King Jr. Day",
    date_cls(2027, 2, 15): "Washington's Birthday",
    date_cls(2027, 3, 26): "Good Friday",
    date_cls(2027, 5, 31): "Memorial Day",
    date_cls(2027, 6, 18): "Juneteenth (observed)",
    date_cls(2027, 7, 5): "Independence Day (observed)",
    date_cls(2027, 9, 6): "Labor Day",
    date_cls(2027, 11, 25): "Thanksgiving Day",
    date_cls(2027, 12, 24): "Christmas Day (observed)",
}

# Regular session ends 13:00 ET instead of 16:00 ET.
EARLY_CLOSES: dict[date_cls, str] = {
    date_cls(2026, 11, 27): "day after Thanksgiving",
    date_cls(2026, 12, 24): "Christmas Eve",
    date_cls(2027, 11, 26): "day after Thanksgiving",
}

FULL_CLOSE_HHMM = 1600
EARLY_CLOSE_HHMM = 1300


def _coerce(d: date_cls | str) -> date_cls:
    return date_cls.fromisoformat(d) if isinstance(d, str) else d


def is_trading_day(d: date_cls | str) -> bool:
    d = _coerce(d)
    return d.weekday() < 5 and d not in HOLIDAYS


def session_close_hhmm(d: date_cls | str) -> int | None:
    """HHMM ET the regular session ends, or None when closed all day."""
    d = _coerce(d)
    if not is_trading_day(d):
        return None
    return EARLY_CLOSE_HHMM if d in EARLY_CLOSES else FULL_CLOSE_HHMM


def closed_reason(d: date_cls | str) -> str | None:
    """Why there is no session, or None on a trading day."""
    d = _coerce(d)
    if d in HOLIDAYS:
        return f"market closed ({HOLIDAYS[d]})"
    if d.weekday() >= 5:
        return "market closed (weekend)"
    return None


def add_sessions(start: date_cls, n: int) -> date_cls:
    """start + n trading sessions (weekends and holidays skipped)."""
    d, added = start, 0
    while added < n:
        d += timedelta(days=1)
        if is_trading_day(d):
            added += 1
    return d
