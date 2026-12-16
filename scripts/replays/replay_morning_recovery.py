"""Replay one shared-capital, three-stock recovery basket per day from saved SIP bars."""

import argparse
import csv
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from decimal import ROUND_CEILING, ROUND_DOWN, Decimal

from replay_breakout_limits import (
    CENT,
    Alpaca,
    ProviderRequestError,
    Store,
    check_waiting_quotes,
    quote,
    replay,
    resume_rows,
)

from quantlab.data.fx import usd_per_eur
from quantlab.strategies.morning_recovery import baskets


def simulate(pick, api):
    signal, following = pick
    stamp = signal.entry.isoformat()
    buy = quote(api, signal.symbol, stamp)
    ask = Decimal(str(buy["ap"]))
    target = Decimal(str(signal.opening_price)).quantize(CENT, rounding=ROUND_CEILING)
    if ask >= target:
        return None
    if not following or following[0].time != stamp or abs(float(ask) / following[0].open - 1) > .03:
        raise ValueError(f"Check quote and split alignment for {signal.symbol} {stamp}")
    budget = 100 * Decimal(str(usd_per_eur(signal.session)))
    quantity = (budget / ask).quantize(Decimal(".000001"), rounding=ROUND_DOWN)
    stop = ask * Decimal(".99")
    row = dict(symbol=signal.symbol, entry=stamp, entry_ask=ask, entry_bid=buy["bp"],
               quantity=quantity, stop=stop, morning_return=signal.change)
    exit_row = replay(row, following, 0, api, levels=(float(stop), float(target)))
    return check_waiting_quotes(exit_row, api)


def simulate_day(picks, api):
    results = []
    for pick in picks:
        for attempt in range(4):
            try:
                row = simulate(pick, api)
                break
            except ProviderRequestError as exc:
                if attempt == 3 or not exc.retryable:
                    raise
                time.sleep(45 if exc.status == 429 else 3)
        if row is None:
            return []
        results.append(row)
    return results


def report(rows, sessions):
    net = defaultdict(Decimal)
    accrual = defaultdict(Decimal)
    friction_base = Decimal(0)
    for r in rows:
        day = r["entry"][:10]
        qty = Decimal(str(r["quantity"]))
        purchase = qty * Decimal(str(r["entry_ask"]))
        sale = qty * Decimal(str(r["limit_price"]))
        net[day] += sale - purchase
        friction_base += purchase
        if r["limit_reason"] != "Limit":
            friction_base += sale
        accrual[day, "SEC"] += sale * Decimal(".0000206")
        accrual[day, "CAT"] += 2 * qty * Decimal(".000003")
        if day < "2026-10-01":
            accrual[day, "TAF"] += min(Decimal("9.79"), qty * Decimal(".000195"))
    for (day, _), amount in accrual.items():
        net[day] -= amount.quantize(CENT, rounding=ROUND_CEILING)
    total = sum(net.values(), Decimal(0))
    print("trades",len(rows),"sessions",sessions,"active",len(net),"winning days",sum(x>0 for x in net.values()),
          "net",round(total,2),"extra 4bps market fills",round(total-friction_base*Decimal(".0004"),2),
          "best day",round(max(net.values(),default=0),2),"worst day",round(min(net.values(),default=0),2),
          Counter(r["limit_reason"] for r in rows),flush=True)


def run(dataset):
    store = Store()
    meta = store.dataset(dataset)
    if (meta["timeframe"], meta["source"], meta["feed"]) != ("5Min","alpaca","sip"):
        raise ValueError("Select five-minute Alpaca SIP data")
    if not ("2026-04-04" <= meta["start"] <= meta["end"] <= "2026-12-31"):
        raise ValueError("Check regulatory fee rates outside the 2026 study window")
    bars = store.load_bars(dataset)
    days = {b.session for series in bars.values() for b in series}
    path = store.root / "runs" / f"{dataset}-morning-recovery.csv"
    print(dataset, meta["start"], path, flush=True)
    if path.exists():
        with path.open() as f:
            report(list(csv.DictReader(f)),len(days))
        return
    api = Alpaca()
    partial, rows = resume_rows(path)
    completed = {r["entry"][:10] for r in rows}
    pending = [picks for day,picks in baskets(bars) if day not in completed]
    with partial.open("a",newline="") as f, ThreadPoolExecutor(max_workers=2) as pool:
        for trades in pool.map(lambda picks: simulate_day(picks,api),pending):
            if not trades:
                continue
            writer = csv.DictWriter(f, fieldnames=trades[0])
            if not rows:
                writer.writeheader()
            writer.writerows(trades)
            rows.extend(trades)
            f.flush()
    if rows:
        partial.replace(path)
    report(rows,len(days))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("datasets",nargs="+")
    for dataset_id in parser.parse_args().datasets:
        run(dataset_id)
