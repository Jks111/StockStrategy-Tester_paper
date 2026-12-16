"""Research-only recurring pullback simulation on historical Alpaca market data."""

import argparse
import calendar
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D

if __package__:
    from . import fast_entry_holdout as hist
else:
    import fast_entry_holdout as hist
from quantlab.domain import Bar, Context, instant
from quantlab.strategies import intraday_reclaim

SIZES = (500, 1500, 5000)


def opportunities(schedule, download, directory, original, cutoff=None):
    path = directory / "iex-bars.json"
    partial = cutoff is not None and cutoff < schedule[max(schedule)][1]
    if path.is_file():
        bars = [Bar(**r) for r in json.loads(path.read_text(encoding="utf8"))]
    else:
        if not download:
            raise ValueError("Historical bars missing. Use --download.")
        bars = hist.Alpaca().history(
            list(hist.SYMBOLS),
            min(schedule),
            max(schedule),
            "5Min",
            "iex",
            cutoff=cutoff or schedule[max(schedule)][1],
            adjustment="raw",
        )
    grouped = defaultdict(list)
    for bar in bars:
        if cutoff is None or instant(bar.time) + hist.BAR <= cutoff:
            grouped[bar.session, bar.symbol].append(bar)
    for day, (opening, closing) in sorted(schedule.items()):
        for symbol in hist.SYMBOLS:
            series = sorted(grouped[day, symbol], key=lambda b: instant(b.time))
            available = min(cutoff or closing, closing)
            expected = (available - opening) // hist.BAR
            if len(series) != expected or any(
                instant(b.time) != opening + i * hist.BAR for i, b in enumerate(series)
            ):
                raise ValueError(f"Incomplete regular-session coverage: {day} {symbol}")
            signals = [
                instant(b.time) + hist.BAR
                for i, b in enumerate(series)
                if intraday_reclaim.evaluate(Context(series, i, [], {"require_headroom": original}))
            ]
            yield day, symbol, closing, available, signals
    if not partial and not path.is_file():
        with hist.new_cache_file(path) as tmp:
            tmp.write_text(json.dumps([asdict(b) for b in bars]), encoding="utf8")


def score(task, source, folder, sizes=SIZES):
    day, symbol, closing, available, signals = task
    rows = []
    with hist.day_observations(
        day, symbol, min(closing, available + hist.POLL), source, folder / "quotes"
    ) as quotes:
        for size in sizes:
            prev_exit = None
            for signal in signals:
                details = {}
                if prev_exit and signal <= prev_exit:
                    reason, net = "position occupied", None
                else:
                    reason, net = hist.simulate(
                        quotes(signal),
                        signal,
                        closing,
                        None,
                        True,
                        fast=True,
                        details=details,
                        notional=D(size),
                        entry_spread_ok=intraday_reclaim.narrow_spread,
                    )
                if (
                    available < closing
                    and reason in {"spread filter", "cost filter", "no entry quote"}
                    and signal + timedelta(minutes=1) > available
                ):
                    reason = "waiting for entry window to finish"
                if reason == "unresolved exit" and available < closing:
                    prev_exit = available
                    reason = "position open at cutoff"
                elif reason == "unresolved exit":
                    raise ValueError(f"Unresolved position: {day} {symbol} {signal}")
                costs = {}
                if net is not None:
                    prev_exit = instant(details["exit_time"])
                    costs = hist.fill_costs(details, net)
                rows.append(
                    dict(
                        day=day,
                        symbol=symbol,
                        size=size,
                        decision=signal.isoformat(),
                        outcome=reason,
                        net=net,
                        **details,
                        **costs,
                    )
                )
    return rows


def run(download, feeds, start, end, original, *, cutoff=None):
    schedule = hist.sessions("XNYS", start, end)
    if not schedule or (cutoff or schedule[max(schedule)][1]) > datetime.now(
        timezone.utc
    ) - timedelta(minutes=16):
        raise ValueError("Choose completed exchange sessions ending at least 16 minutes ago")
    root = hist.STATE / "experiments"
    directory = (
        root / "intraday-reclaim-shadow" / start
        if cutoff is not None
        else root / f"intraday-reclaim-{start}_{end}"
    )
    tasks = list(opportunities(schedule, download, directory, original, cutoff))
    print(
        f"{start} to {end}: {len(schedule)} sessions, {sum(len(t[4]) for t in tasks)} candidate signals",
        flush=True,
    )
    for feed in feeds:
        folder = directory / feed
        outputs = folder / ("original" if original else "revised")
        source = hist.QuoteHistory(download, feed)
        ledger = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            for i, rows in enumerate(pool.map(lambda t: score(t, source, folder), tasks), 1):
                ledger.extend(rows)
                if i % 15 == 0:
                    print(f"{feed}: {i}/{len(tasks)} symbol-days", flush=True)
        fields = (
            "day",
            "symbol",
            "size",
            "decision",
            "outcome",
            "net",
            "entry_time",
            "entry_bid",
            "entry_ask",
            "quantity",
            "filled",
            "target",
            "loss",
            "hold",
            "exit_time",
            "exit_bid",
            "exit_ask",
            "gross_mid",
            "spread_cost",
            "slippage",
            "fees",
            "stress_net",
        )
        hist.write_csv(outputs / "ledger.csv", fields, ledger)
        daily = []
        for day in sorted(schedule):
            for size in SIZES:
                signals = [r for r in ledger if r["day"] == day and r["size"] == size]
                fills = [r for r in signals if r["net"] is not None]
                daily.append(
                    dict(
                        day=day,
                        through=(cutoff or schedule[day][1]).isoformat(),
                        size=size,
                        signals=len(signals),
                        trades=len(fills),
                        wins=sum(r["net"] > 0 for r in fills),
                        net=sum(r["net"] for r in fills),
                    )
                )
        hist.write_csv(outputs / "daily.csv", daily[0].keys(), daily)
        summary = []
        for size in SIZES:
            by_day = [r for r in daily if r["size"] == size]
            trades = [r for r in ledger if r["size"] == size and r["net"] is not None]
            sums = {
                key: sum((r[key] for r in trades), D(0))
                for key in ("gross_mid", "spread_cost", "slippage", "fees", "net", "stress_net")
            }
            summary.append(
                dict(
                    size=size,
                    sessions=len(by_day),
                    signals=sum(r["signals"] for r in by_day),
                    completed_trades=len(trades),
                    wins=sum(r["net"] > 0 for r in trades),
                    trade_days=sum(r["trades"] > 0 for r in by_day),
                    max_trades_per_day=max(r["trades"] for r in by_day),
                    **sums,
                )
            )
        hist.write_csv(outputs / "summary.csv", summary[0].keys(), summary)


def follow(start, feeds, original):
    """Rebuild delayed simulations through each completed five-minute interval, including after restart."""
    checkpoint = (
        hist.STATE
        / "experiments"
        / (
            f"intraday-reclaim-follow-{start}-{'-'.join(feeds)}-{'original' if original else 'revised'}.json"
        )
    )
    progress = json.loads(checkpoint.read_text()) if checkpoint.exists() else {}
    while True:
        now = datetime.now(timezone.utc)
        available = now - timedelta(minutes=16)
        for day, (opening, closing) in sorted(
            hist.sessions("XNYS", start, now.date().isoformat()).items()
        ):
            if available < opening + hist.BAR:
                continue
            cutoff = min(closing, opening + ((available - opening) // hist.BAR) * hist.BAR)
            if progress.get(day, "") >= cutoff.isoformat():
                continue
            try:
                run(True, feeds, day, day, original, cutoff=cutoff)
            except (ValueError, OSError) as error:
                print(f"Simulation deferred for {day}: {error}", flush=True)
                if str(error).startswith("Incomplete regular-session coverage:"):
                    continue
                break
            progress[day] = cutoff.isoformat()
            with hist.new_cache_file(checkpoint) as tmp:
                tmp.write_text(json.dumps(progress), encoding="utf8")
        time.sleep(60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--feed", choices=("iex", "sip", "both"), default="sip")
    parser.add_argument(
        "--original", action="store_true", help="Require the original 25 basis points of headroom."
    )
    dates = parser.add_mutually_exclusive_group()
    dates.add_argument(
        "--month", nargs="+", default=["2026-05"], help="One or more completed months (YYYY-MM)"
    )
    dates.add_argument(
        "--session", type=date.fromisoformat, help="Replay one completed exchange session"
    )
    dates.add_argument(
        "--follow-from",
        type=date.fromisoformat,
        help="Continuously simulate from this date, using delayed read-only data",
    )
    args = parser.parse_args()
    spans = []
    feeds = ("iex", "sip") if args.feed == "both" else (args.feed,)
    if args.follow_from:
        follow(args.follow_from.isoformat(), feeds, args.original)
    elif args.session:
        spans.append((args.session.isoformat(), args.session.isoformat()))
    else:
        for month in args.month:
            first = date.fromisoformat(month + "-01")
            last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
            spans.append((first.isoformat(), last.isoformat()))
    for start, end in spans:
        run(args.download, feeds, start, end, args.original)
