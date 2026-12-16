"""Fixed-horizon exits, with optional one-poll bid confirmation. Historical data only."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import ROUND_DOWN
from decimal import Decimal as D

from replay_intraday_reclaim import hist, intraday_reclaim, opportunities

from quantlab.strategies.fast_dollar_exit import affordable_entry

OUT = hist.STATE / "experiments" / "reclaim-horizons"
ARMS = [(m, c) for m in (1, 3, 5, 10, 15) for c in (False, True)]


def study(start, end, arms, source):
    schedule = hist.sessions("XNYS", start, end)
    directory = hist.STATE / "experiments" / f"intraday-reclaim-{start}_{end}"
    tasks = list(opportunities(schedule, True, directory, False))

    def replay(task):
        day, symbol, closing, _, signals = task
        path = directory / "sip" / "quotes" / f"{day}-{symbol}.json"
        cache = json.loads(path.read_text()) if path.exists() else {}
        initial = len(cache)
        rows = []
        occupied = {}

        def quote(t):
            key = t.isoformat()
            if key not in cache:
                cache[key] = source.latest(symbol, t)
            raw = cache[key]
            if raw:
                q = hist.Quote(t, hist.instant(raw[0]), D(raw[1]), D(raw[2]))
                if q.usable():
                    return q

        def eligible(q):
            return (
                q
                and intraday_reclaim.narrow_spread(q.bid, q.ask)
                and affordable_entry(q.bid, q.ask, D(1500))
            )

        try:
            for signal in signals:
                first = None
                for i in range(4):
                    q = quote(signal + i * hist.POLL)
                    if eligible(q) and q.stamp >= signal:
                        first = q
                        break
                if not first:
                    continue
                for minutes, confirm in arms:
                    arm = minutes, confirm
                    if signal <= occupied.get(arm, signal - hist.POLL):
                        continue
                    entry = first
                    if confirm:
                        t = first.observed + hist.POLL
                        if t > signal + timedelta(minutes=1):
                            continue
                        entry = quote(t)
                        if not eligible(entry) or entry.bid <= first.bid:
                            continue
                    t = entry.observed + timedelta(minutes=minutes)
                    while t < closing:
                        exit_quote = quote(t)
                        if exit_quote:
                            break
                        t += hist.POLL
                    else:
                        raise ValueError("Unresolved exit")
                    occupied[arm] = t
                    price = entry.ask * D("1.0002")
                    qty = (D(1500) / price).quantize(D(".000001"), rounding=ROUND_DOWN)
                    net = qty * (exit_quote.bid * D(".9998") - price) - D(".02")
                    rows.append(
                        dict(
                            day=day,
                            symbol=symbol,
                            minutes=minutes,
                            confirm=confirm,
                            entry=entry.observed.isoformat(),
                            exit=t.isoformat(),
                            ask=entry.ask,
                            bid=exit_quote.bid,
                            qty=qty,
                            net=net,
                        )
                    )
        finally:
            if len(cache) != initial:
                with hist.new_cache_file(path) as tmp:
                    tmp.write_text(json.dumps(cache))
        return rows

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = [r for batch in pool.map(replay, tasks) for r in batch]
    hist.write_csv(
        OUT / f"{start}.csv",
        ("day", "symbol", "minutes", "confirm", "entry", "exit", "ask", "bid", "qty", "net"),
        rows,
    )
    return rows, len(schedule)


def total(rows, arm):
    return sum(r["net"] for r in rows if (r["minutes"], r["confirm"]) == arm)


if __name__ == "__main__":
    source = hist.QuoteHistory(True, "sip")
    training = []
    for start, end in [("2026-05-01", "2026-05-31"), ("2026-06-01", "2026-06-30")]:
        rows, _ = study(start, end, ARMS, source)
        training.extend(rows)
        print(start, "complete", flush=True)
    for arm in ARMS:
        print(arm, round(total(training, arm), 2), flush=True)
    best = max(ARMS, key=lambda a: total(training, a))
    rows, days = study("2026-07-01", "2026-07-31", [best], source)
    print(
        "July",
        best,
        days,
        len(rows),
        len({r["day"] for r in rows}),
        sum(r["net"] > 0 for r in rows),
        round(total(rows, best), 2),
    )
