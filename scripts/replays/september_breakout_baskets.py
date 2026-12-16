"""Replay a September 2026 breakout cohort and isolate the two basket entry rules."""
import argparse
import csv
import math
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal

from replay_breakout_limits import (
    CENT,
    ROUND_CEILING,
    Alpaca,
    ProviderRequestError,
    Store,
    basket,
    check_waiting_quotes,
    quote,
    replay,
    resume_rows,
)
from test_breakout_entry_filter import features

from quantlab.data.fx import usd_per_eur


def audit(rows, sessions):
    pnl = Decimal(0)
    fees = defaultdict(Decimal)
    outcomes = Counter()
    days = set()
    daily = defaultdict(Decimal)
    for r in rows:
        day = r["entry"][:10]
        days.add(day)
        qty = Decimal(str(r["quantity"]))
        sell = qty * Decimal(str(r["limit_price"]))
        move = sell - qty * Decimal(str(r["entry_ask"]))
        pnl += move
        daily[day] += move
        fees[day, "SEC"] += sell * Decimal(".0000206")
        fees[day, "CAT"] += 2 * qty * Decimal(".000003")
        fees[day, "TAF"] += min(Decimal("9.79"), qty * Decimal(".000195"))
        outcomes[r["limit_reason"]] += 1
    for (day, _), fee in fees.items():
        daily[day] -= fee.quantize(CENT, rounding=ROUND_CEILING)
    fees = sum(f.quantize(CENT, rounding=ROUND_CEILING) for f in fees.values())
    assert abs(sum(daily.values()) - (pnl - fees)) < Decimal("0.000001")
    print("trades",len(rows),"days",len(days),"trades/session",round(len(rows)/sessions,2),
          "fees",fees,"net",round(pnl-fees,2),"exits",outcomes,
          "profitable days",sum(x>0 for x in daily.values()),
          "best day",round(max(daily.values(),default=0),2))


def main(run):
    store = Store()
    spec = store.run(run)["spec"]
    assert spec["start"] == "2026-09-01" and spec["params"]["purchase_eur"] == 100
    result = store.result(run)
    sessions = result["metrics"]["sessions"]
    path = store.root / "runs" / f"{run}-september-limit-audit.csv"
    if path.exists():
        with path.open() as f:
            rows = list(csv.DictReader(f))
    else:
        api = Alpaca()
        bars = store.load_bars(spec["dataset"])
        indices = {s:{datetime.fromisoformat(b.time):i for i,b in enumerate(v)} for s,v in bars.items()}

        def replay_one(t):
            sym, entry = t["symbol"], t["entry_time"]
            series = bars[sym]
            i = indices[sym][datetime.fromisoformat(entry)]
            for attempt in range(4):
                try:
                    buy = quote(api,sym,entry)
                    budget = min(100 * usd_per_eur(entry[:10]), t["quantity"] * t["entry_price"])
                    qty = math.floor(budget/buy["ap"]*1e6)/1e6
                    r = dict(symbol=sym, entry=entry, entry_ask=buy["ap"], quantity=qty,
                             close_location=features(series, i)["close_location"])
                    return check_waiting_quotes(replay(r,series,i,api),api)
                except ProviderRequestError as exc:
                    if "429" not in str(exc) or attempt == 3:
                        raise
                    time.sleep(60)

        partial, rows = resume_rows(path)
        done = {(r["symbol"],r["entry"]) for r in rows}
        pending = [t for t in result["trades"] if (t["symbol"],t["entry_time"]) not in done]
        with partial.open("a",newline="") as f, ThreadPoolExecutor(max_workers=2) as pool:
            writer = None
            for row in pool.map(replay_one,pending):
                if writer is None:
                    writer = csv.DictWriter(f,fieldnames=row)
                    if not rows:
                        writer.writeheader()
                writer.writerow(row)
                f.flush()
                rows.append(row)
                if len(rows) % 50 == 0:
                    print("Replayed",len(rows),"of",len(result["trades"]),flush=True)
        assert len(rows) == len(result["trades"])
        partial.replace(path)
    assert len(rows) == len(result["trades"])
    strong = [r for r in rows if float(r["close_location"]) >= .75]
    for minimum in (1,3):
        for label, eligible in (("all",rows),("strong",strong)):
            print(minimum, label, end=" ")
            audit(basket(eligible, minimum, True), sessions)
    def majority(group):
        return sum(float(r["close_location"]) >= .75 for r in group) * 2 > len(group)
    print("3 majority at start", end=" ")
    audit(basket(rows, 3, True, majority), sessions)
    print("sessions",sessions,"audit",path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    main(parser.parse_args().run)
