"""Repeat the fixed three-symbol day-strategy experiment using cached files only."""

import argparse
import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.calendars import sessions
from quantlab.domain import instant
from quantlab.engine import backtest
from quantlab.features import atr
from quantlab.storage import STATE, read_bars
from quantlab.strategies import BAR_DAY_STRATEGIES
from quantlab.strategies.opening_ema_trailing import ATR_ID, TRAILING_STRATEGIES

SNAPSHOTS = {"AAPL": "dcc0b4592c72fd1b", "AMZN": "23ec097371ceeff3", "SPY": "a0d34cd22bafd7ff"}
EARLIER = {"AAPL": "d1a8981dcc41c9be", "AMZN": "b308e54021b6fc61", "SPY": "b83f4d726f66cf98"}
LATER = {"AAPL": "329e0cda16ee92dd", "AMZN": "e1ff24bb9c866f1a", "SPY": "a7cb8ab2668f008f"}
PERIODS = {
    "original": (SNAPSHOTS, "2026-10-09", "2026-11-19", "2026-10-09"),
    "earlier": (EARLIER, "2026-09-10", "2026-09-30", "2026-09-10"),
    "later": (LATER, "2026-11-03", "2026-11-23", "2026-11-19"),
}


def sample(period):
    snapshots, start, end, first_scored = PERIODS[period]
    bars = {}
    observed = defaultdict(set)
    for symbol, dataset in snapshots.items():
        path = STATE / "market" / f"{dataset}.csv.gz"
        if not path.is_file():
            raise SystemExit(f"Missing cached snapshot: {path}")
        bars[symbol] = read_bars(path)[symbol]
        for bar in bars[symbol]:
            observed[symbol, bar.session].add(instant(bar.time))
    days = set()
    for day, (opening, closing) in sessions("XNYS", start, end).items():
        count = (closing - opening) // timedelta(minutes=5)
        expected = {opening + timedelta(minutes=5 * i) for i in range(count)}
        if all(observed[s, day] == expected for s in snapshots):
            days.add(day)
    if not days:
        raise SystemExit("No common complete sessions")
    bars = {s: [b for b in series if b.session in days] for s, series in bars.items()}
    meta = dict(
        id="day-pattern-replay",
        source="alpaca",
        feed="iex",
        timeframe="5Min",
        symbols=sorted(bars),
        start=min(days),
        end=max(days),
        snapshots=snapshots,
    )
    return meta, bars, sorted(day for day in days if day >= first_scored)


def late_session_spy(bars, scored_days):
    """Paper event study with a fixed $1,500 allocation and one round trip per eligible day."""
    groups = defaultdict(list)
    for b in bars["SPY"]:
        groups[b.session].append(b)
    schedule = sessions("XNYS", min(groups), max(groups))
    previous = None
    events = []
    for day in sorted(schedule):
        today = groups.get(day)
        if today and previous and day in scored_days:
            # sample() requires a complete XNYS grid. Read only prices known at each event.
            morning = today[5].close / previous[-1].close - 1
            entry = today[-6].open
            exit_price = today[-2].close
            events.append((day, morning, entry, exit_price))
        previous = today
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(
        [
            "rule",
            "cost_case",
            "eligible_days",
            "trades",
            "wins",
            "losses",
            "gross_usd",
            "net_usd",
            "net_per_eligible_day",
        ]
    )
    for rule in ("every eligible day", "positive morning", "nonpositive morning"):
        subset = [
            e
            for e in events
            if rule == "every eligible day" or (e[1] > 0) == (rule == "positive morning")
        ]
        for case, cost in (("base", 0.0004), ("double", 0.0008)):
            net = []
            gross = []
            for _, _, entry, exit_price in subset:
                qty = math.floor(1500 / (entry * (1 + cost)) * 1_000_000) / 1_000_000
                gross.append(qty * (exit_price - entry))
                net.append(qty * (exit_price * (1 - cost) - entry * (1 + cost)) - 0.02)
            output.writerow(
                [
                    rule,
                    case,
                    len(events),
                    len(net),
                    sum(v > 0 for v in net),
                    sum(v < 0 for v in net),
                    f"{sum(gross):.2f}",
                    f"{sum(net):.2f}",
                    f"{sum(net) / len(events):.2f}" if events else "",
                ]
            )


def path_exit(series, fill, distance, high_first):
    """Exercise the same observed OHLC with two different within-bar paths."""
    stop, target = fill - distance, fill + 2.5 * distance
    for b in series:
        if b.open <= stop or b.open >= target:
            return b.open
        stop = max(stop, b.open - distance)
        points = (b.high, b.low, b.close) if high_first else (b.low, b.high, b.close)
        for price in points:
            if price <= stop:
                return stop
            if price >= target:
                return target
            stop = max(stop, price - distance)
        if instant(b.time) + timedelta(minutes=5) >= instant(b.session_end) - timedelta(minutes=5):
            return b.close
    raise ValueError("Missing session exit bar")


def path_sensitivity(bars, trades, strategy, cost):
    results = []
    for t in trades:
        entry_time = instant(t["entry_time"])
        history = bars[t["symbol"]]
        prior = [b for b in history if instant(b.time) < entry_time]
        session = [
            b
            for b in history
            if b.session == entry_time.date().isoformat() and instant(b.time) >= entry_time
        ]
        fill = t["entry_price"]
        distance = 2 * atr(prior) if strategy == ATR_ID else fill * 0.02
        prices = [path_exit(session, fill, distance, high_first) for high_first in (False, True)]
        results.append([t["quantity"] * (p * (1 - cost) - fill) - 0.02 for p in prices])
    return (
        sum(not math.isclose(a, b, abs_tol=1e-7) for a, b in results),
        sum(a for a, _ in results),
        sum(b for _, b in results),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=PERIODS, default="original")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--trades", action="store_true", help="Print each dated fill and net result")
    mode.add_argument(
        "--late-spy", action="store_true", help="Test the opening-to-closing momentum hypothesis"
    )
    mode.add_argument(
        "--paths",
        action="store_true",
        help="Compare low-first and high-first intrabar paths for the two trails",
    )
    args = parser.parse_args()
    meta, bars, days = sample(args.period)
    if not days:
        raise SystemExit("No complete sessions in scoring period")
    print(f"{len(days)} complete sessions, {days[0]} through {days[-1]}", file=sys.stderr)
    if args.late_spy:
        late_session_spy(bars, days)
        return
    output = csv.writer(sys.stdout, lineterminator="\n")
    if args.paths:
        output.writerow(
            [
                "strategy",
                "cost_case",
                "trades",
                "different_exits",
                "low_first_net",
                "high_first_net",
            ]
        )
    elif args.trades:
        output.writerow(
            [
                "strategy",
                "cost_case",
                "symbol",
                "entry_time",
                "exit_time",
                "qty",
                "entry",
                "exit",
                "reason",
                "gross",
                "costs",
                "net",
            ]
        )
    else:
        output.writerow(
            [
                "strategy",
                "cost_case",
                "trades",
                "wins",
                "losses",
                "flat",
                "winning_usd",
                "losing_usd",
                "gross_usd",
                "costs",
                "net_usd",
                "open_positions",
                "exit_counts",
            ]
        )
    for strategy in (
        TRAILING_STRATEGIES if args.paths else (*BAR_DAY_STRATEGIES, "opening_ema")
    ):
        for case, spread, slip in [("base", 4, 2), ("double", 8, 4)]:
            risk = dict(capital=7500, commission=0.01, spread_bps=spread, slippage_bps=slip)
            result = backtest(dict(strategy=strategy, risk=risk, start=days[0]), meta, bars, [])
            trades = result["trades"]
            winners = [t["net_pnl"] for t in trades if t["net_pnl"] > 0]
            losers = [t["net_pnl"] for t in trades if t["net_pnl"] < 0]
            net = sum(t["net_pnl"] for t in trades)
            if not result["open_positions"] and not math.isclose(
                net, result["metrics"]["end_equity"] - risk["capital"], abs_tol=1e-7
            ):
                raise ValueError("Closed trade P/L differs from the account equity change")
            if args.paths:
                different, low, high = path_sensitivity(
                    bars, trades, strategy, (spread / 2 + slip) / 10000
                )
                output.writerow(
                    [strategy, case, len(trades), different, f"{low:.2f}", f"{high:.2f}"]
                )
            elif args.trades:
                for t in trades:
                    output.writerow(
                        [
                            strategy,
                            case,
                            *(
                                t[k]
                                for k in (
                                    "symbol",
                                    "entry_time",
                                    "exit_time",
                                    "quantity",
                                    "entry_price",
                                    "exit_price",
                                    "exit_reason",
                                    "gross_pnl",
                                    "total_cost",
                                    "net_pnl",
                                )
                            ),
                        ]
                    )
            else:
                totals = [
                    sum(winners),
                    sum(losers),
                    sum(t["gross_pnl"] for t in trades),
                    sum(t["total_cost"] for t in trades),
                    net,
                ]
                output.writerow(
                    [
                        strategy,
                        case,
                        len(trades),
                        len(winners),
                        len(losers),
                        len(trades) - len(winners) - len(losers),
                        *(f"{v:.2f}" for v in totals),
                        len(result["open_positions"]),
                        dict(Counter(t["exit_reason"] for t in trades)),
                    ]
                )


if __name__ == "__main__":
    main()
