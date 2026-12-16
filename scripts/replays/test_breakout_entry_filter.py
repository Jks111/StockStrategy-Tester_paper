"""Fit one rule on the October entry cohort, then evaluate the November cohort."""
import argparse
import csv
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from statistics import median

from replay_breakout_limits import (
    Alpaca,
    ProviderRequestError,
    Store,
    basket,
    check_waiting_quotes,
    replay,
    summarize,
)

RUNS = {"October": ("6cc903088379490f", 22), "November": ("925ad5ecf72b4e01", 20)}


def features(series, index):
    prior = series[index-13:index-1]
    trigger = series[index-1]
    high = max(b.high for b in prior)
    width = high - min(b.low for b in prior)
    return {
        "volume": trigger.volume / median(b.volume for b in prior),
        "close_location": (trigger.close-trigger.low)/(trigger.high-trigger.low),
        "extension": (trigger.close-high)/width,
        "range_pct": 100*width/high,
    }


RULES = {"volume": lambda v: v >= 2, "close_location": lambda v: v >= .75,
         "extension": lambda v: v <= .25, "range_pct": lambda v: v >= 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("month", choices=RUNS)
    parser.add_argument("--rule", choices=RULES)
    args = parser.parse_args()
    store = Store()
    run, days = RUNS[args.month]
    folder = store.root / "runs"
    with (folder / f"{run}-limit-audit.csv").open() as f:
        rows = list(csv.DictReader(f))
    bars = store.load_bars(store.run(run)["spec"]["dataset"])
    ix = {s:{datetime.fromisoformat(b.time):i for i,b in enumerate(v)} for s,v in bars.items()}
    for r in rows:
        sym = r["symbol"]
        r.update(features(bars[sym], ix[sym][datetime.fromisoformat(r["entry"])]))
    if args.month == "October" and not args.rule:
        for key,predicate in RULES.items():
            groups = [[r[key] for r in rows if r["limit_reason"]=="Limit"],
                      [r[key] for r in rows if "stop" in r["limit_reason"].lower()]]
            subset = [r for r in rows if predicate(r[key])]
            print(key, "group medians", [round(median(g),4) for g in groups])
            summarize(subset, True, days)
        return
    if not args.rule:
        parser.error("Freeze an October rule before testing November")
    api = Alpaca()
    def widen(r):
        if "stop" not in r["limit_reason"].lower():
            return r.copy()
        for attempt in range(4):
            try:
                sym = r["symbol"]
                wide = replay(r,bars[sym],ix[sym][datetime.fromisoformat(r["entry"])],api,Decimal(".5"))
                return check_waiting_quotes(wide,api)
            except ProviderRequestError as exc:
                if attempt == 3 or "429" not in str(exc):
                    raise
                time.sleep(60)
    with ThreadPoolExecutor(max_workers=2) as pool:
        wider = list(pool.map(widen,rows))
    with (folder / f"{run}-half-range-stop.csv").open("w",newline="") as f:
        w = csv.DictWriter(f, fieldnames=wider[0])
        w.writeheader()
        w.writerows(wider)
    for fraction, cohort in ((.25,rows),(.5,wider)):
        for filtered in (False,True):
            eligible = [r for r in cohort if not filtered or RULES[args.rule](r[args.rule])]
            for minimum in (1,3):
                group = basket(eligible,minimum,True)
                print(fraction,filtered,minimum,Counter(r["limit_reason"] for r in group))
                summarize(group,True,days)


if __name__ == "__main__":
    main()
