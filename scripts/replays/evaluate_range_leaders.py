"""Reproduce the monthly basket tests on the saved daily SIP watchlist."""

import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.data.fx import usd_per_eur
from quantlab.engine import validate
from quantlab.jobs import Service
from quantlab.storage import Store

WINDOWS = (
    ("d4f50dfe13bf9c75", "2016-07-29", "2019-12-31"),
    ("0db51d833b6c0fcd", "2019-12-31", "2023-06-30"),
    ("58cf7a806d0b86ca", "2023-06-30", "2026-11-30"),
)


def compare(trades, bars, symbols):
    """Expected P/L of equally many random names held over each active month."""
    entries = Counter(t["entry_time"][:10] for t in trades)
    alternatives = defaultdict(list)
    for symbol in symbols:
        months = defaultdict(list)
        for bar in bars[symbol]:
            months[bar.session[:7]].append(bar)
        for day in entries:
            month = months[day[:7]]
            if not month or day != month[0].session:
                continue
            gain = month[-1].close * .9992 / (month[0].open * 1.0008) - 1
            alternatives[day].append(usd_per_eur(day) * 100 * gain - .02)
    return sum(count * mean(alternatives[day]) for day, count in entries.items())


def main():
    store = Store()
    service = Service(store)
    symbols = store.run("6cc903088379490f")["spec"]["symbols"]
    for dataset, start, end in WINDOWS:
        meta = store.dataset(dataset)
        spec = validate(dict(strategy="range_leaders", symbols=symbols, start=start, end=end,
                             params={"purchase_eur":100},
                             risk=dict(capital=10000, max_positions=10, position_fraction=.1,
                                       spread_bps=8, slippage_bps=4, commission=.01),
                             label=f"Range leaders · Up to 10 · {start} to {end}"), meta)
        run = store.create_run(spec)
        result = service.run_one(run, raise_errors=True)
        trades = result["trades"]
        metrics = result["metrics"]
        monthly = Counter()
        year = Counter()
        for trade in trades:
            monthly[trade["entry_time"][:7]] += trade["net_pnl"]
            year[trade["entry_time"][:4]] += trade["net_pnl"]
        print(run, start, end, "net", round(sum(monthly.values()), 2),
              "costs",round(metrics["costs"], 2),"drawdown",round(metrics["max_drawdown"], 5),
              "trades",len(trades),"winning/active months",sum(x > 0 for x in monthly.values()),len(monthly),
              "watchlist monthly benchmark",round(compare(trades,service.data(dataset),symbols),2),
              "annual P/L", {k:round(v,2) for k,v in sorted(year.items())},flush=True)


if __name__ == "__main__":
    main()
