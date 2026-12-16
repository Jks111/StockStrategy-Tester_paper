"""Reconcile saved simulation ledgers locally. No Store, jobs or provider calls."""

import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts" / "replays")]
from evaluate_range_leaders import WINDOWS, compare
from replay_breakout_limits import basket, summarize
from replay_morning_recovery import report
from september_breakout_baskets import audit

from quantlab.storage import read_bars
from quantlab.strategies.range_leaders import rank

RUNS = ROOT / "var/runs"
IDS = ("c301986915de4207", "feec4d92c24642e4", "66086cefec4b4ebd")


def monthly():
    totals = Counter()
    by_exit = defaultdict(Counter)
    months = Counter()
    for run, (dataset, start, end) in zip(IDS, WINDOWS, strict=True):
        result = json.loads((RUNS / run / "result.json").read_text(encoding="utf8"))
        spec = result["spec"]
        assert (spec["dataset"], spec["start"], spec["end"]) == (dataset, start, end)
        symbols = spec["symbols"]
        bars = read_bars(ROOT / "var/market" / f"{dataset}.csv.gz")
        index = {s: {b.session: i for i, b in enumerate(bars[s])} for s in symbols}
        trades = result["trades"]
        totals["watch"] += compare(trades, bars, symbols)
        eligible = {}
        for t in trades:
            s = t["symbol"]
            entry = t["entry_time"][:10]
            month = entry[:7]
            signal = t["signal_time"][:10]
            if entry not in eligible:
                alternatives = {}
                for name in symbols:
                    i = index[name].get(signal, -1)
                    if i < 126 or not rank(bars[name][i - 126 : i + 1]):
                        continue
                    series = bars[name][i + 1 : i + 24]
                    assert series[0].session == entry
                    close = [b.close for b in series if b.session[:7] == month][-1]
                    alternatives[name] = close * 0.9992 / (series[0].open * 1.0008) - 1
                eligible[entry] = alternatives
            base = t["entry_price"] * t["quantity"]
            held = base * eligible[entry][s] - 0.02
            totals["eligible_hold"] += base * mean(eligible[entry].values()) - 0.02
            net = t["net_pnl"]
            for row in (totals, by_exit[t["exit_reason"]]):
                row.update(
                    dict(
                        n=1,
                        net=net,
                        held=held,
                        exit_effect=net - held,
                        gross=t["gross_pnl"],
                        costs=t["total_cost"],
                    )
                )
            months[month] += net
            totals["position_days"] += index[s][t["exit_time"][:10]] - index[s][entry] + 1
        print(run, len(trades), round(sum(t["net_pnl"] for t in trades), 2))
    print(
        "active months",
        len(months),
        "2026",
        round(sum(v for k, v in months.items() if k.startswith("2026")), 2),
    )
    for label, row in [("total", totals), *by_exit.items()]:
        print(label, {k: round(v, 4) for k, v in row.items()})


def intraday():
    def rows(name):
        with (RUNS / name).open(newline="", encoding="utf8") as f:
            return list(csv.DictReader(f))

    sep = rows("02e478fd613c4e4e-september-limit-audit.csv")
    audit(basket([r for r in sep if float(r["close_location"]) >= 0.75], 3, True), 21)
    for run, sessions in (("6cc903088379490f", 22), ("925ad5ecf72b4e01", 20)):
        cohort = rows(f"{run}-limit-audit.csv")
        for limit in (False, True):
            summarize(basket(cohort, 1, limit), limit, sessions)
    summarize(basket(rows("925ad5ecf72b4e01-half-range-stop.csv"), 1, True), True, 20)
    for dataset, sessions in (
        ("69cd3ddba6c63758", 21),
        ("4349f164e0b53466", 21),
        ("5b062dcacd87992e", 22),
        ("2c0e4f2d673058f3", 20),
    ):
        print(dataset)
        report(rows(f"{dataset}-morning-recovery.csv"), sessions)


if __name__ == "__main__":
    monthly()
    intraday()
