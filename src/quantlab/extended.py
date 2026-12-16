"""Venue schedules and five-minute trade bars for the SIP 23/5 replay."""

import math
from datetime import date, datetime, time, timedelta, timezone

from .calendars import VERSION, sessions
from .data.providers import NY, Alpaca
from .domain import Bar, instant

FIRST_TRADE_DATE = date(2026, 12, 7)
INTERVAL = timedelta(minutes=5)
SIP_DELAY = timedelta(minutes=16)
VENUES = {
    "nasdaq": ("Nasdaq", "Q", time(3, 55)),
    "nyse_arca": ("NYSE Arca", "P", time(4)),
}
# Conservative subset of price-forming regular, ISO and extended-hours prints.
TRADE_CONDITIONS = {" ", "@", "F", "T"}
RISK = {"spread_bps": 20, "slippage_bps": 10}
OPEN_LIMIT_BPS = 50


def trade_date(timestamp):
    local = timestamp.astimezone(NY)
    return local.date() + timedelta(days=local.hour >= 21)


def at(day, clock):
    return datetime.combine(day, clock, NY).astimezone(timezone.utc)


def venue_sessions(venue, start, end):
    code = "XNAS" if venue == "nasdaq" else "XNYS"
    result = {}
    for day, (core_open, core_end) in sessions(code, start.isoformat(), end.isoformat()).items():
        day = date.fromisoformat(day)
        if day < FIRST_TRADE_DATE:
            continue
        night_open = at(day - timedelta(days=1), time(21))
        night_end = at(day, VENUES[venue][2])
        premarket = at(day, time(4))
        late_end = at(day, time(17 if core_end.astimezone(NY).hour < 16 else 20))
        result[day] = (
            (night_open, night_end),
            (premarket, core_open),
            (core_open, core_end),
            (core_end, late_end),
        )
    return result


def trade_bars(symbol, exchange, windows, cutoff, rows):
    buckets = {}
    for row in rows:
        if row.get("x") != exchange or not TRADE_CONDITIONS.issuperset(row.get("c") or ()):
            continue
        stamp = instant(row["t"])
        day = trade_date(stamp)
        segment_end = next(
            (end for start, end in windows.get(day, ()) if start <= stamp < end), None
        )
        if segment_end is None:
            continue
        bucket = stamp.replace(minute=stamp.minute // 5 * 5, second=0, microsecond=0)
        if bucket + INTERVAL > cutoff:
            continue
        price, size = float(row["p"]), float(row["s"])
        if not (math.isfinite(price) and math.isfinite(size) and price > 0 and size > 0):
            continue
        # Alpaca returns ascending trades, including across page boundaries.
        if bucket not in buckets:
            buckets[bucket] = [price, price, price, price, size, day, segment_end]
        else:
            values = buckets[bucket]
            values[1] = max(values[1], price)
            values[2] = min(values[2], price)
            values[3] = price
            values[4] += size
    return [
        Bar(symbol, stamp.isoformat(), o, h, low, c, volume, day.isoformat(), end.isoformat())
        for stamp, (o, h, low, c, volume, day, end) in sorted(buckets.items())
    ]


def snapshot(symbol, venue, period, start, end, as_of):
    cutoff = as_of - SIP_DELAY
    first = max(FIRST_TRADE_DATE, start)
    if end < first:
        raise ValueError("23/5 exchange data begins with the December 7, 2026 trade date.")
    windows = venue_sessions(venue, first, end)
    eligible = [
        (day, opened, closed)
        for day, blocks in windows.items()
        for opened, closed in blocks
        if opened + INTERVAL <= cutoff
    ]
    if not eligible:
        raise ValueError("No completed 23/5 bars are scheduled for these trade dates yet.")
    first_open = min(opened for _, opened, _ in eligible)
    last_day, last_open, last_close = max(eligible)
    expected_end = min(last_close, last_open + ((cutoff - last_open) // INTERVAL) * INTERVAL)
    label, exchange, _ = VENUES[venue]
    rows = Alpaca().sip_trades(symbol, first_open, expected_end)
    bars = trade_bars(symbol, exchange, windows, expected_end, rows)
    if not bars:
        raise ValueError(f"No eligible {label} SIP trade bars for {symbol} in this window.")
    latest = instant(bars[-1].time) + INTERVAL
    quality = [
        f"Five-minute bars built from {label} SIP trade prints using a 16-minute SIP delay.",
        "Prices are raw. Splits and other corporate actions can distort results. Empty intervals are omitted.",
        "Fills use a next-bar opening print and modeled costs. Quotes, queue position, fill size and auction participation are unverified.",
        f"Signals require a contiguous next bar in the same venue session. The opening-price limit is {OPEN_LIMIT_BPS} bps from the signal close, including modeled spread and slippage.",
        "End-of-test liquidation uses the last available bar close as a valuation proxy.",
    ]
    if latest < expected_end:
        quality.append(
            f"Latest eligible trade bar ended at {latest.isoformat()}; scheduled through {expected_end.isoformat()}."
        )
    if first != start:
        quality.append("The start was moved forward to the December 7, 2026 launch trade date.")
    metadata = {
        "name": f"Alpaca 23/5 · {label} · {symbol} · {period}",
        "source": "alpaca",
        "feed": "sip",
        "timeframe": "5Min",
        "currency": "USD",
        "adjustment": "raw",
        "session_mode": "23_5",
        "venue": venue,
        "calendar_version": VERSION,
        "quality": quality,
        "recent": {
            "period": period,
            "as_of": as_of.isoformat(),
            "cutoff": cutoff.isoformat(),
            "latest_bar_end": latest.isoformat(),
            "expected_bar_end": expected_end.isoformat(),
        },
    }
    spec = {
        "symbols": [symbol],
        "start": first.isoformat(),
        "end": last_day.isoformat(),
        "label": f"23/5 · {label} · {symbol} · {period}",
        "session_mode": "23_5",
        "venue": venue,
        "split": "recent",
        "risk": RISK,
    }
    return bars, metadata, spec
