"""Replay the Dec 1 frozen nine-stock selection in isolation using completed bars."""
import argparse
import gzip
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timedelta

import pandas as pd
from insider_recovery_008 import OUT, ROOT

from quantlab.calendars import sessions
from quantlab.data.providers import Alpaca
from quantlab.dataroma_strategy_forward import replay
from quantlab.domain import Bar, instant


def main(fetch):
    with closing(sqlite3.connect((ROOT/"var/research.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
        cohort, = [json.loads(v) for v, in db.execute("SELECT payload FROM dataroma_strategy_cohorts")
                   if json.loads(v)["entry_session"] == "2026-12-02"]
        ratings, = [json.loads(v) for v, in db.execute("SELECT payload FROM dataroma_cohorts")
                    if json.loads(v)["entry_session"] == cohort["entry_session"]]
    for item in (ratings,cohort):
        assert instant(item["registered_at_utc"]) < instant(item["entry_at_utc"])
    scores = {r["ticker"]:r["score"] for r in ratings["ratings"]}
    assert len(scores) == len(cohort["pairs"]) == 9
    start = (datetime.fromisoformat(cohort["entry_session"]) - timedelta(days=140)).date().isoformat()
    end = cohort["exits"]["5"]
    hours = sessions("XNYS", start, end)
    path = OUT/"pilot_20261202.json.gz"
    if fetch and not path.exists():
        bars = Alpaca().history(sorted([*scores,"SPY"]),start,end,"5Min",cohort["feed"],cutoff=hours[end][1])
        with gzip.open(path,"wt") as f:
            json.dump([asdict(b) for b in bars], f)
    prices = defaultdict(list)
    with gzip.open(path,"rt") as f:
        for b in json.load(f):
            prices[b["symbol"]].append(Bar(**b))
    for bars in prices.values():
        bars.sort(key=lambda b:b.time)
    rows = []
    for pair in cohort["pairs"]:
        assert pair["spec"]["strategy"] in ("overnight","opening_ema","overnight_weekend","failed_breakdown")
        assert pair["spec"]["risk"]["capital"] == pair["hold_risk"]["capital"] == 1000
        for n in ("1","5"):
            day = cohort["exits"][n]
            result = replay(None,cohort,pair,day,hours,prices,[])
            rows.append(dict(symbol=pair["symbol"],score=scores[pair["symbol"]],strategy=pair["spec"]["strategy"],
                             sessions=int(n),**result))
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT/"pilot.csv",index=False)
    print(summary[summary.sessions==5].iloc[:,:8].round(3).to_string(index=False))
    print("Nine $1,000 allocations plus $1,000 reserve, marked at close")
    print(summary.groupby("sessions")[["strategy_return","hold_return"]].sum()*10)
    print(summary.groupby(["sessions",summary.score>=8]).hold_return.mean())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch",action="store_true")
    main(parser.parse_args().fetch)
