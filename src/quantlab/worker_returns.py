"""Worker P/L over Helsinki calendar periods using confirmed fills and recorded bids."""

from collections import Counter, defaultdict, deque
from datetime import date, timedelta
from decimal import Decimal as D

from .capital import CAPITAL_USD, PAPER_VERSION_START
from .worker_daily import account_key, confirmed_fills, day_bounds, local_day, sort_fill
from .worker_performance import CAT_RATE, SEC_RATE, allocate_fees, consume_lots, recorded_mark


def _valuation(db, account, lots, day):
    """Value unsold shares at the last available bid before this day starts."""
    cutoff = day_bounds(day)[0]
    marks, dates = {}, set()
    pnl = D(0)
    for (_, symbol), queue in lots.items():
        if not queue:
            continue
        if symbol not in marks:
            marks[symbol] = recorded_mark(db, account, symbol, cutoff)
        mark, stamp = marks[symbol]
        for qty, entry, opened, session in queue:
            if not mark or (stamp < opened if opened else stamp.date().isoformat() < session):
                return None, []
            dates.add(local_day(stamp))
            pnl += qty * (D(str(mark["bp"])) - entry)
    return pnl, sorted(dates)


def _comparison(db, account, boundaries, interval):
    """Compare cumulative P/L with a fixed fractional SPY holding at the same cutoffs."""
    history = []
    for i, boundary in enumerate(boundaries):
        mark, stamp = recorded_mark(db, account, "SPY", day_bounds(boundary)[0])
        price = D(str(mark["bp"])) if mark else None
        if i == 0:
            baseline = price
        history.append({
            "day": boundaries[i - 1] if i else None,  # Opening point precedes day one's result.
            "worker": interval(boundaries[0], boundary)["net"],
            "spy": float(CAPITAL_USD * (price / baseline - 1)) if price and baseline else None,
            "spy_price": float(price) if price else None,
            "spy_asof": local_day(stamp) if stamp else None,
        })
    return history


def periods(db, account, day, today):
    """Replay once, including earlier lots to preserve the cost of partial exits."""
    selected, current = date.fromisoformat(day), date.fromisoformat(today)
    if selected > current:
        raise ValueError("Choose today or an earlier date")
    monday = selected - timedelta(days=selected.weekday())
    week_end = min(monday + timedelta(days=6), current)
    days = [(monday + timedelta(days=i)).isoformat() for i in range((week_end - monday).days + 1)]
    after_week = (week_end + timedelta(days=1)).isoformat()
    start = date.fromisoformat(PAPER_VERSION_START)
    version_bounds = [(start + timedelta(days=i)).isoformat()
                      for i in range((current - start).days + 2)] if current >= start else []

    fills = deque(sorted(confirmed_fills(db, account), key=sort_fill))
    lots = defaultdict(deque)
    counts = Counter()
    snapshots = {}
    for boundary in sorted({*days, after_week, *version_bounds}):
        # Cutoffs are whole Helsinki days, so each day's fees can be allocated once.
        fees = defaultdict(lambda: defaultdict(D))
        while fills and fills[0]["day"] < boundary:
            fill = fills.popleft()
            strategy, symbol = fill["strategy"], fill["symbol"]
            queue = lots[strategy, symbol]
            qty, price = fill["quantity"], fill["price"]
            counts[fill["side"]] += 1
            fees[fill["day"], "cat"][strategy] += qty * CAT_RATE
            if fill["side"] == "buy":
                queue.append([qty, price, fill["time"], fill["day"]])
            else:
                profit, unmatched = consume_lots(queue, qty, price)
                counts["realized"] += profit
                counts["unmatched"] += bool(unmatched)
                fees[fill["day"], "sec"][strategy] += fill["value"] * SEC_RATE
        counts["fees"] += sum(allocate_fees(fees).values(), D(0))
        value, dates = _valuation(db, account, lots, boundary)
        snapshots[boundary] = counts.copy(), value, dates

    def interval(start, end):
        a, opening, first = snapshots[start]
        b, closing, last = snapshots[end]
        # Counter subtraction drops negative values, including actual losses.
        realized = b["realized"] - a["realized"] if b["unmatched"] == a["unmatched"] else None
        cost = b["fees"] - a["fees"]
        change = closing - opening if opening is not None and closing is not None else None
        net = realized - cost + change if realized is not None and change is not None else None
        return {
            "start": start, "buys": b["buy"] - a["buy"], "sells": b["sell"] - a["sell"],
            "realized": float(realized) if realized is not None else None,
            "fees": float(cost), "open_change": float(change) if change is not None else None,
            "opening_pnl": float(opening) if opening is not None else None,
            "closing_pnl": float(closing) if closing is not None else None,
            "net": float(net) if net is not None else None,
            "opening_dates": first, "closing_dates": last,
        }

    version = None
    if version_bounds:
        version = {
            **interval(PAPER_VERSION_START, version_bounds[-1]), "capital": CAPITAL_USD, "end": today,
            "history": _comparison(db, account, version_bounds, interval),
        }
    return {
        "version": version,
        "week": {**interval(days[0], after_week), "end": days[-1],
                 "days": [interval(a, b) for a, b in zip(days, days[1:] + [after_week])]},
    }


def returns_report(store, account, day):
    with store.connect() as db:
        db.execute("BEGIN")
        return periods(db, account_key(db, account), day, local_day())
