"""Factorial pullback experiment. The August holdout is scored only for the May-June winner."""

import argparse
import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from replay_intraday_reclaim import Bar, Context, hist, intraday_reclaim, opportunities, score

ARMS = {
    "baseline": (False, False),
    "scaled": (True, False),
    "spy": (False, True),
    "both": (True, True),
}
OUT = hist.STATE / "experiments" / "reclaim-vol-spy"


def beats_spy(stock, spy, i):
    # Input series have been checked for complete and matching exchange-session timestamps.
    return (
        stock[i].close / stock[i - 3].close > spy[i].close / spy[i - 3].close
        and stock[i - 1].close / stock[i - 2].close > spy[i - 1].close / spy[i - 2].close
    )


def month(start, end, names, download):
    directory = hist.STATE / "experiments" / f"intraday-reclaim-{start}_{end}"
    schedule = hist.sessions("XNYS", start, end)
    tasks = list(opportunities(schedule, download, directory, False))
    bars = defaultdict(list)
    for raw in json.loads((directory / "iex-bars.json").read_text()):
        b = Bar(**raw)
        bars[b.session, b.symbol].append(b)
    for series in bars.values():
        series.sort(key=lambda b: b.time)
    source = hist.QuoteHistory(download, "sip")

    def evaluate(task):
        day, symbol, close, available, _ = task
        series = bars[day, symbol]
        market = bars[day, "SPY"]
        rows = []
        for name in names:
            scaled, filtered = ARMS[name]
            signals = [
                hist.instant(b.time) + hist.BAR
                for i, b in enumerate(series)
                if intraday_reclaim.evaluate(Context(series, i, [], {"scale_pullback": scaled}))
                and (not filtered or symbol == "SPY" or beats_spy(series, market, i))
            ]
            for r in score(
                (day, symbol, close, available, signals), source, directory / "sip", sizes=(1500,)
            ):
                rows.append(dict(arm=name, **r))
        return rows

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = [r for batch in pool.map(evaluate, tasks) for r in batch]
    fields = dict.fromkeys(k for r in rows for k in r)
    hist.write_csv(OUT / f"{start}.csv", fields or ["arm", "day", "net"], rows)
    return rows


def total(rows, name):
    return sum(r["net"] for r in rows if r["arm"] == name and r["net"] is not None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    online = parser.parse_args().download
    rows = month("2026-05-01", "2026-05-31", ARMS, online) + month(
        "2026-06-01", "2026-06-30", ARMS, online
    )
    for name in ARMS:
        print(name, round(total(rows, name), 2), flush=True)
    winner = max(("scaled", "spy", "both"), key=lambda n: total(rows, n))
    test = month("2026-08-01", "2026-08-31", [winner], online)
    print("August", winner, round(total(test, winner), 2))
