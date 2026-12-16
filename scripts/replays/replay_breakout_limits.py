"""Compare resting sell limits with the saved October and November €100 market exits."""
import argparse
import csv
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from itertools import groupby
from pathlib import Path
from urllib.parse import urlencode

from reprice_october_breakouts import FIVE, Alpaca, Store, quote, request_json

from quantlab.data.providers import ProviderRequestError

CENT = Decimal(".01")


def resume_rows(path):
    """Load a partial replay. Each caller decides which trades are complete."""
    partial = path.with_suffix(".partial.csv")
    if not partial.exists():
        return partial, []
    with partial.open() as f:
        return partial, list(csv.DictReader(f))


def replay(row, series, index, api, stop_fraction=Decimal(".25"), *, levels=None):
    start = datetime.fromisoformat(row["entry"])
    old_exit = datetime.fromisoformat(row["exit"]) if row.get("exit") else None
    if levels is None:
        box = series[index - 13:index - 1]
        high = max(Decimal(str(b.high)) for b in box)
        width = high - min(Decimal(str(b.low)) for b in box)
        limit = float((high + width).quantize(CENT, rounding=ROUND_CEILING))
        stop = float(high - width * stop_fraction)
    else:
        stop, limit = levels
    sym = row["symbol"]
    first = None

    def finish(when, price, reason, first_fill=False):
        return dict(row, limit=limit, limit_exit=when, limit_price=price, limit_reason=reason,
                    first_touch=first or "", filled_on_touch=int(first_fill))

    for i in range(index, len(series)):
        b = series[i]
        if b.session != start.date().isoformat():
            break
        begin = datetime.fromisoformat(b.time)
        end = begin + FIVE
        deadline = datetime.fromisoformat(b.session_end) - FIVE
        saved_market_exit = old_exit is not None and stop_fraction == Decimal(".25") and not row["reason"].startswith("Profit target")
        if saved_market_exit and begin > old_exit and first is None:
            return finish(row["exit"], row["exit_bid"], row["reason"])
        if b.high >= limit or b.low <= stop:
            if saved_market_exit and first is None and b.high < limit and begin <= old_exit <= end:
                return finish(row["exit"], row["exit_bid"], row["reason"])
            for tick in api.sip_trades(sym, begin, end - timedelta(microseconds=1)):
                p = tick["p"]
                if not b.low - 1e-8 <= p <= b.high + 1e-8:
                    continue
                stamp = tick["t"]
                if p <= stop + 1e-9:
                    book = quote(api, sym, stamp, wait_for_book=levels is not None)
                    return finish(stamp, book["bp"], "Stop")
                if p < limit:
                    continue
                initial = first is None
                if initial:
                    first = stamp
                if p > limit:
                    return finish(stamp, limit, "Limit", initial)
                # Later bid changes are checked in one paginated quote scan.
                if initial and quote(api, sym, stamp)["bp"] >= limit:
                    return finish(stamp, limit, "Limit", initial)
        if end >= deadline:
            return finish(end.isoformat(), quote(api, sym, end.isoformat())["bp"], "Scheduled exit")
    raise ValueError(f"No session exit for {sym} {start}")


def check_waiting_quotes(row, api):
    """A buyer can appear between prints while the touched limit is still working."""
    if not row["first_touch"] or int(row["filled_on_touch"]):
        return row
    symbol = row["symbol"]
    params = dict(feed="sip", start=row["first_touch"], end=row["limit_exit"], limit=10000, sort="asc")
    while True:
        page = request_json(f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes?{urlencode(params)}", api.headers)
        for q in page.get("quotes") or ():
            if (float(row["limit"]) <= q["bp"] <= q["ap"] and q["bs"] > 0 and q["as"] > 0):
                # Stops take precedence at an indistinguishable timestamp.
                if row["limit_reason"] == "Stop" and q["t"] == row["limit_exit"]:
                    return row
                return dict(row, limit_exit=q["t"], limit_reason="Limit", limit_price=row["limit"])
        if not page.get("next_page_token"):
            return row
        params["page_token"] = page["next_page_token"]


def basket(rows, minimum, limit, start_check=None):
    selected, active = [], []
    exit_key = "limit_exit" if limit else "exit"
    for stamp, simultaneous in groupby(sorted(rows, key=lambda r: (r["entry"], r["symbol"])), key=lambda r: r["entry"]):
        when = datetime.fromisoformat(stamp)
        active = [r for r in active if datetime.fromisoformat(r[exit_key]) > when]
        entries = list(simultaneous)[:10-len(active)]
        if not active and (len(entries) < minimum or (start_check and not start_check(entries))):
            continue
        selected.extend(entries)
        active.extend(entries)
    return selected


def summarize(rows, limit, sessions):
    fees = defaultdict(Decimal)
    pnl = 0
    names = defaultdict(set)
    events = defaultdict(list)
    for r in rows:
        day = r["entry"][:10]
        q = Decimal(r["quantity"])
        px = Decimal(str(r["limit_price"] if limit else r["exit_bid"]))
        pnl += q * (px - Decimal(r["entry_ask"]))
        fees[day,"SEC"] += q * px * Decimal(".0000206")
        fees[day,"CAT"] += q * 2 * Decimal(".000003")
        names[day].add(r["symbol"])
        for key, delta in (("entry", 1), ("limit_exit" if limit else "exit", -1)):
            events[day].append((datetime.fromisoformat(r[key]), delta))
    peaks = []
    invested = diversified = holding_seconds = 0.
    for pairs in events.values():
        count = peak = 0
        previous = None
        for stamp, changes in groupby(sorted(pairs), key=lambda x:x[0]):
            if previous and count:
                seconds = (stamp - previous).total_seconds()
                invested += seconds
                holding_seconds += seconds * count
                if count >= 3:
                    diversified += seconds
            count += sum(delta for _,delta in changes)
            peak = max(peak,count)
            previous = stamp
        peaks.append(peak)
    pnl -= sum(f.quantize(CENT, rounding=ROUND_CEILING) for f in fees.values())
    touched = [r for r in rows if r["first_touch"]]
    print("limit",limit,"trades",len(rows),"pnl",round(pnl,2),"stocks",len({r["symbol"] for r in rows}),
          "mean names/day",sum(map(len,names.values()))/sessions,"days 3 names",sum(len(n)>=3 for n in names.values()),
          "days 3 concurrent",sum(p>=3 for p in peaks),"max concurrent",max(peaks,default=0),
          "mean holdings while invested",round(holding_seconds / invested, 2) if invested else 0,
          "pct invested time with 3+",round(100 * diversified / invested, 1) if invested else 0,
          "touches",len(touched),"at first touch",sum(int(r["filled_on_touch"]) for r in touched),
          "eventual exits after touch",Counter(r["limit_reason"] for r in touched),flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--month", choices=["October", "November"])
    args = parser.parse_args()
    store = Store()
    api = Alpaca()
    for run, sessions in (("6cc903088379490f",22), ("925ad5ecf72b4e01",20)):
        if args.month and args.month != ("October" if sessions == 22 else "November"):
            continue
        folder = Path(store.root) / "runs"
        with (folder / f"{run}-sip-repricing.csv").open() as f:
            cohort = list(csv.DictReader(f))
        bars = store.load_bars(store.run(run)["spec"]["dataset"])
        positions = {s:{datetime.fromisoformat(b.time):i for i,b in enumerate(v)} for s,v in bars.items()}
        def replay_one(r):
            sym = r["symbol"]
            for attempt in range(3):
                try:
                    row = replay(r,bars[sym],positions[sym][datetime.fromisoformat(r["entry"])],api)
                    return check_waiting_quotes(row, api)
                except ProviderRequestError as error:
                    if "429" not in str(error) or attempt == 2:
                        raise
                    time.sleep(60)
        with ThreadPoolExecutor(max_workers=2) as pool:
            rows = list(pool.map(replay_one,cohort))
        with (folder / f"{run}-limit-audit.csv").open("w",newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)
        for minimum in (1,3):
            print(run,"minimum basket start",minimum,flush=True)
            for limit in (False,True):
                summarize(basket(rows,minimum,limit),limit,sessions)
