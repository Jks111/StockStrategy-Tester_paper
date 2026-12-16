"""Build a reproducible pre-open screen separately from regular-session execution bars."""

import csv
import math
from collections import Counter, defaultdict
from datetime import date, timedelta

from ..calendars import sessions
from ..domain import instant
from ..storage import STATE
from .providers import Alpaca, credentials, request_json


def cap_records(root):
    path = root / "hvd-market-caps.csv"
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = {}
        for row in csv.DictReader(f):
            key = row["symbol"].upper(), date.fromisoformat(row["session"]).isoformat()
            if key in rows:
                raise ValueError(f"Duplicate historical cap for {key}")
            rows[key] = row
        return rows


def historical_cap(symbol, day, previous, opening, records):
    row = records.get((symbol, day))
    if row:
        if instant(row["available_at"]) >= opening or not row["source"].strip():
            raise ValueError(f"Cap for {symbol} {day} needs a source available before the open")
        cap = float(row["market_cap_usd"])
        source = row["source"]
        if not row["security_type"].strip():
            raise ValueError("Historical cap row needs security_type (CS for common shares)")
        common = row["security_type"] == "CS"
    else:
        key = credentials().get("MASSIVE_API_KEY")
        if not key:
            raise ValueError(
                f"Missing pre-open cap for {symbol} {day}. Supply var/hvd-market-caps.csv or MASSIVE_API_KEY (dated US ticker overview)."
            )
        # Authenticated requests reject redirects. Never put a credential in a URL.
        url = f"https://api.massive.com/v3/reference/tickers/{symbol}?date={previous}"
        info = request_json(url, {"Authorization": f"Bearer {key}"}).get("results", {})
        common = info.get("type") == "CS" and info.get("currency_name", "").lower() == "usd"
        if not info.get("type") or common and not info.get("market_cap"):
            raise ValueError(f"Missing dated security type or market cap for {symbol} {previous}")
        cap, source = float(info.get("market_cap") or 0), url
    if common and not (math.isfinite(cap) and cap > 0):
        raise ValueError(f"Invalid historical market cap for {symbol} {day}")
    return cap, source, common


def levels(pre, history, scale):
    """Freeze the first elevated tight box; reject a later premarket escape from it."""
    if len(pre) < 6:
        return None
    high = max(b.high for b in pre)
    peak_volume = max(b.volume for b in history)
    if any(b.volume >= 0.8 * peak_volume and b.low * scale > high for b in history):
        return None
    box = None
    for end in range(6, len(pre) + 1):
        window = pre[end - 6 : end]
        top, bottom = max(b.high for b in window), min(b.low for b in window)
        if (
            bottom < 1.10 * pre[0].open
            or top > 1.05 * bottom
            or instant(window[-1].time) - instant(window[0].time) != timedelta(minutes=25)
        ):
            continue
        if top == high and all(bottom <= b.low and b.high <= top for b in pre[end:]):
            box = window
        break
    band = box or pre[-6:]
    width = max(b.high for b in band) - min(b.low for b in band)
    if width <= 0:
        return None
    return {
        "high": high,
        "width": width,
        "box": bool(box),
        "stop": max(band, key=lambda b: b.volume).low * 0.999,
    }


def snapshot(symbol, start, end, cutoff, feed, root=STATE):
    if feed != "sip":
        raise ValueError("Highest Volume Day needs consolidated SIP volume. Select SIP.")
    first = (date.fromisoformat(start) - timedelta(days=400)).isoformat()
    schedule = sessions("XNYS", first, end)
    days = sorted(schedule)
    api = Alpaca()
    daily = {b.session: b for b in api.history([symbol], first, end, "1Day", feed, cutoff=cutoff)}
    raw = api.history(
        [symbol], start, end, "5Min", feed, cutoff=cutoff, premarket=True, adjustment="raw"
    )
    pre, regular = defaultdict(list), []
    for b in sorted(raw, key=lambda b: b.time):
        if instant(b.time) < schedule[b.session][0]:
            pre[b.session].append(b)
        else:
            regular.append(b)
    if not regular:
        raise ValueError(
            f"No completed regular-session SIP bars for {symbol} in the selected window"
        )
    traded_days = {b.session for b in regular}
    setups, counts = {}, Counter()
    records = cap_records(root)
    adjusted = None
    for i, day in enumerate(days):
        if day < start or schedule[day][0] + timedelta(minutes=5) > cutoff:
            continue
        counts["scheduled_sessions"] += 1
        if day not in traded_days:
            counts["no_regular_bars"] += 1
            continue
        rows = pre[day]
        volume = sum(b.volume for b in rows)
        if volume < 1_000_000:
            continue
        counts["million_premarket_shares"] += 1
        prior = days[max(0, i - 252) : i]
        if len(prior) < 252 or any(d not in daily for d in prior):
            counts["insufficient_daily_history"] += 1
            continue
        history = [daily[d] for d in prior]
        if adjusted is None:
            adjusted = {
                b.time: b
                for b in api.history(
                    [symbol], start, end, "5Min", feed, cutoff=cutoff, premarket=True
                )
            }
        # Translate adjusted historical volumes/prices to the share basis observed pre-open.
        last = rows[-1]
        if last.time not in adjusted:
            raise ValueError(f"Missing split-adjusted premarket reference for {symbol} {day}")
        scale = last.close / adjusted[last.time].close
        prior_max = max(b.volume for b in history) / scale
        if prior_max <= 0 or volume < 0.90 * prior_max:
            continue
        counts["near_record_volume"] += 1
        cap, source, common = historical_cap(symbol, day, prior[-1], schedule[day][0], records)
        if not common or cap >= 3_000_000_000:
            continue
        counts["small_cap"] += 1
        setup = levels(rows, history, scale)
        if setup:
            setups[day] = dict(
                setup,
                market_cap_usd=cap,
                cap_source=source,
                premarket_volume=volume,
                prior_max_volume=prior_max,
            )
            counts["baseline_setups"] += 1
            counts["qualified_boxes"] += int(setup["box"])
    return regular, {
        "name": f"Highest Volume Day · {symbol} · {start} to {end}",
        "source": "alpaca",
        "feed": feed,
        "currency": "USD",
        "timeframe": "5Min",
        "adjustment": "raw",
        "hvd": {symbol: setups},
        "hvd_counts": dict(counts),
        "quality": [
            "04:00–09:30 New York premarket; only regular-session bars execute. Prior 252 exchange sessions on a comparable share basis.",
            "Small-cap spread, halt, liquidity and partial-fill risks can exceed modeled costs. Results cover selected symbols only.",
            "Screen counts: " + ", ".join(f"{k}={v}" for k, v in counts.items()),
        ],
    }
