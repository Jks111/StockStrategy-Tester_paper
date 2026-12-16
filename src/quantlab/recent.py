"""Build fresh Alpaca snapshots for exploratory stock backtests."""

import re
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from itertools import groupby

from . import extended
from .calendars import sessions
from .capital import CAPITAL_USD
from .data.providers import NY, Alpaca
from .domain import Bar, instant
from .storage import STATE
from .strategies import definition

PERIOD_DAYS = {"today": 1, "1w": 7, "2w": 14, "3w": 21, "4w": 28}
PERIOD_MONTHS = {"1m": 1, "3m": 3, "6m": 6, "1y": 12}
BAR_INTERVAL = timedelta(minutes=5)


def daily_bars(bars, schedule, cutoff):
    for (symbol, session), rows in groupby(bars, key=lambda bar: (bar.symbol, bar.session)):
        open_time, close_time = schedule[session]
        if close_time > cutoff:
            continue
        rows = list(rows)
        yield Bar(
            symbol,
            open_time.isoformat(),
            rows[0].open,
            max(bar.high for bar in rows),
            min(bar.low for bar in rows),
            rows[-1].close,
            sum(bar.volume for bar in rows),
            session,
            close_time.isoformat(),
        )


def selection(raw):
    if not isinstance(raw, dict):
        raise ValueError("Expected a recent backtest request object")
    symbols = raw.get("symbols", [raw.get("symbol")])
    strategies = raw.get("strategies", [raw.get("strategy")])
    if not isinstance(symbols, list) or not symbols:
        raise ValueError("Choose at least one stock symbol")
    symbols = [s.strip().upper() if isinstance(s, str) else "" for s in symbols]
    if any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", s) for s in symbols):
        raise ValueError("Enter valid US ticker symbols")
    if not isinstance(strategies, list) or not strategies:
        raise ValueError("Choose at least one strategy")
    strategies = {s["id"]: s for s in map(definition, strategies)}
    period, feed = raw.get("period"), raw.get("feed")
    if not isinstance(period, str) or period not in PERIOD_DAYS.keys() | PERIOD_MONTHS.keys():
        raise ValueError("Choose today, 1w, 2w, 3w, 4w, 1m, 3m, 6m or 1y")
    if feed not in ("iex", "sip"):
        raise ValueError("Choose the IEX or SIP feed")
    return list(dict.fromkeys(symbols)), list(strategies.values()), period, feed


def session_venue(raw, feed):
    session_mode = raw.get("session_mode", "regular")
    if session_mode == "regular":
        return None
    if session_mode != "23_5":
        raise ValueError("Choose regular or 23/5 session mode.")
    if feed != "sip":
        raise ValueError("23/5 backtests require the SIP feed.")
    venue = raw.get("venue")
    if not isinstance(venue, str) or venue not in extended.VENUES:
        raise ValueError("Choose Nasdaq or NYSE Arca for 23/5 backtests.")
    return venue


def incompatibility(symbol, strategy, period, feed=None, *, venue=None):
    if venue:
        if strategy["family"] == "overnight_sip" or strategy["id"] == "buy_hold":
            return None
        return "Choose a 23/5 strategy or Buy and hold for the selected venue."
    if strategy["family"] == "overnight_sip":
        return "Select 23/5 SIP to run this strategy."
    if strategy["id"] == "highest_volume_day" and feed == "iex":
        return "Highest Volume Day needs consolidated premarket volume. Select the SIP feed."
    if strategy.get("family") == "spy_timing" and symbol != "SPY":
        return "This open-to-close model was trained for SPY. Select SPY to test it."
    if strategy["timeframe"] == "1Day" and period == "today":
        return "This strategy needs completed daily bars. Choose a longer period."
    if strategy["id"] == "residual_reversion" and symbol == "SPY":
        return "Residual reversion needs a stock other than the SPY benchmark."
    return None


def snapshot(raw, *, root=STATE):
    (symbol,), (strategy,), period, feed = selection(raw)
    venue = session_venue(raw, feed)
    reason = incompatibility(symbol, strategy, period, feed, venue=venue)
    if reason:
        raise ValueError(reason)
    bars, metadata, spec = snapshot_data(
        symbol, strategy, period, feed, datetime.now(timezone.utc), download, root=root, venue=venue
    )
    if venue:
        spec["label"] += f" · {strategy['name'].removeprefix('23/5 · ')}"
    return bars, metadata, {**spec, "strategy": strategy["id"]}


def download(symbols, start, end, feed, cutoff):
    return Alpaca().history(symbols, start, end, "5Min", feed, cutoff=cutoff)


def batch_history(extra_days=0):
    downloads = {}

    def history(symbols, start, end, feed, cutoff):
        for symbol in symbols:
            key = symbol, cutoff
            if key in downloads and (start < downloads[key][0] or end > downloads[key][1]):
                del downloads[key]
            if key not in downloads:
                earliest = (
                    (datetime.fromisoformat(start) - timedelta(days=extra_days)).date().isoformat()
                )
                try:
                    rows = download([symbol], earliest, end, feed, cutoff)
                except Exception as error:
                    rows = error
                downloads[key] = earliest, end, rows
            _, _, rows = downloads[key]
            if isinstance(rows, Exception):
                raise rows
            yield from (bar for bar in rows if start <= bar.session <= end)

    return history


def batch_clock():
    return datetime.now(timezone.utc)


def completed_batch_clock(feed):
    as_of = batch_clock()
    delay = timedelta(minutes=16 if feed == "sip" else 0)
    today = as_of.astimezone(NY).date()
    schedule = sessions("XNYS", (today - timedelta(days=14)).isoformat(), today.isoformat())
    return max(close + delay for _, close in schedule.values() if close + delay <= as_of)


def snapshot_data(
    symbol, strategy, period, feed, as_of, history, *, days_ago=0, root=STATE, venue=None
):
    daily = strategy["timeframe"] == "1Day"
    # Allow a margin over the 15-minute SIP restriction on basic Alpaca accounts.
    cutoff = as_of - timedelta(minutes=16) if feed == "sip" else as_of
    anchor = extended.trade_date(as_of) if venue else as_of.astimezone(NY).date()
    today = anchor - timedelta(days=days_ago)
    if period in PERIOD_MONTHS:
        month_index = today.year * 12 + today.month - 1 - PERIOD_MONTHS[period]
        year, month = divmod(month_index, 12)
        first_day = today.replace(year=year, month=month + 1, day=1)
        start_date = first_day.replace(day=min(today.day, monthrange(year, month + 1)[1]))
    else:
        start_date = today - timedelta(days=PERIOD_DAYS[period] - 1)
    if venue:
        return extended.snapshot(symbol, venue, period, start_date, today, as_of)
    warmup_days = 140 if daily else 14
    start = start_date.isoformat()
    warmup_start = (start_date - timedelta(days=warmup_days)).isoformat()
    schedule = sessions("XNYS", warmup_start, today.isoformat())
    eligible = [
        day
        for day, (open_time, close_time) in schedule.items()
        if day >= start and (close_time if daily else open_time + BAR_INTERVAL) <= cutoff
    ]
    if not eligible:
        raise ValueError("No completed US regular-session bars are available for this period yet")
    last_session = max(eligible)
    if strategy["id"] == "highest_volume_day":
        from .data.highest_volume_day import snapshot as hvd_snapshot

        bars, metadata = hvd_snapshot(symbol, start, last_session, cutoff, feed, root)
        return bars, metadata, {
            "symbols": [symbol], "start": start, "end": last_session,
            "split": "recent", "label": f"Highest Volume Day · {symbol} · {period}",
            "risk": {"capital": CAPITAL_USD},
        }
    open_time, close_time = schedule[last_session]
    expected_end = (
        close_time
        if close_time <= cutoff
        else open_time + ((cutoff - open_time) // BAR_INTERVAL) * BAR_INTERVAL
    )
    symbols = [symbol, "SPY"] if strategy["id"] == "residual_reversion" else [symbol]
    rows = sorted(
        (
            bar
            for bar in history(symbols, warmup_start, last_session, feed, cutoff)
            if bar.session in schedule
        ),
        key=lambda bar: (bar.symbol, bar.time),
    )
    latest = max(
        (
            instant(bar.time) + BAR_INTERVAL
            for bar in rows
            if bar.symbol == symbol and bar.session == last_session
        ),
        default=None,
    )
    if latest is None:
        raise ValueError(
            f"No {feed.upper()} bars for {symbol} in the latest session {last_session}"
        )
    if "SPY" in symbols and not any(bar.symbol == "SPY" for bar in rows):
        raise ValueError("No SPY benchmark bars were returned for residual reversion")
    quality = [
        "Recent exploratory window. Earlier bars are used for indicator warmup.",
        f"Latest {symbol} bar ended at {latest.isoformat()} UTC.",
    ]
    if daily:
        quality.append("Daily candles are aggregated from five-minute regular-session bars.")
    if feed == "iex":
        quality.append("IEX covers one exchange. Some intervals may have no reported trades.")
    else:
        quality.append("SIP uses a 16-minute delay for compatibility with basic Alpaca accounts.")
    if latest < expected_end:
        quality.append(
            f"No bar was returned for the final interval ending {expected_end.isoformat()} UTC."
        )
    metadata = {
        "name": f"Alpaca recent {symbol} · {period}",
        "source": "alpaca",
        "feed": feed,
        "timeframe": "1Day" if daily else "5Min",
        "currency": "USD",
        "adjustment": "split",
        "quality": quality,
        "recent": {
            "period": period,
            "as_of": as_of.isoformat(),
            "cutoff": cutoff.isoformat(),
            "latest_bar_end": latest.isoformat(),
            "expected_bar_end": expected_end.isoformat(),
            "warmup_start": warmup_start,
        },
    }
    spec = {
        "symbols": [symbol],
        "start": start,
        "end": last_session,
        "label": f"Recent {symbol} · {period} · {feed.upper()}",
        "split": "recent",
        "risk": {"capital": CAPITAL_USD},
    }
    return list(daily_bars(rows, schedule, cutoff)) if daily else rows, metadata, spec
