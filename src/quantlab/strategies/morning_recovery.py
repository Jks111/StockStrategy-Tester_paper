"""Rank first-hour declines that stabilized in a narrower second half-hour."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from itertools import groupby
from zoneinfo import ZoneInfo

from ..domain import Bar, instant

NY = ZoneInfo("America/New_York")
FIVE = timedelta(minutes=5)


@dataclass(frozen=True)
class Candidate:
    symbol: str
    session: str
    entry: datetime
    opening_price: float
    change: float


def score(hour: list[Bar]):
    if len(hour) != 12:
        return None
    opening = datetime.combine(datetime.fromisoformat(hour[0].session).date(), time(9, 30), NY)
    if any(instant(b.time) != opening + i * FIVE for i, b in enumerate(hour)):
        return None
    if sum(b.volume * b.close for b in hour) < 10_000_000:
        return None
    early, late = hour[:6], hour[6:]
    high, low = max(b.high for b in late), min(b.low for b in late)
    if high - low >= max(b.high for b in early) - min(b.low for b in early):
        return None
    if not (high + low) / 2 < hour[-1].close < hour[0].open:
        return None
    return Candidate(hour[0].symbol, hour[0].session, instant(hour[-1].time) + FIVE,
                     hour[0].open, hour[-1].close / hour[0].open - 1)


def baskets(bars):
    ranked = defaultdict(list)
    for series in bars.values():
        for day, group in groupby(series, key=lambda b: b.session):
            daily = list(group)
            candidate = score(daily[:12])
            if candidate:
                ranked[day].append((candidate, daily[12:]))
    for day in sorted(ranked):
        picks = sorted(ranked[day], key=lambda x: (x[0].change, x[0].symbol))[:3]
        if len(picks) == 3:
            yield day, picks
