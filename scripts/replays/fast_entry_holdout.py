"""Fixed historical comparison. Run with --download once, then replay the local inputs offline."""

import argparse
import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from threading import Lock
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.calendars import sessions
from quantlab.data.providers import Alpaca, request_json
from quantlab.domain import Bar, Context, instant
from quantlab.storage import STATE
from quantlab.strategies import fast_dollar_exit

if __package__:
    from .replay_day_quotes import POLL, Quote, new_cache_file, simulate
else:
    from replay_day_quotes import POLL, Quote, new_cache_file, simulate

SYMBOLS = ("AAPL", "AMZN", "SPY")
START, HOLDOUT, END = "2026-01-01", "2026-02-01", "2026-04-30"
OUT = STATE / "experiments" / "fast-entry-2026-jan-apr"
BAR = timedelta(minutes=5)
FIELDS = (
    "day",
    "period",
    "symbol",
    "rule",
    "decision",
    "signal",
    "outcome",
    "net",
    "gross_mid",
    "spread_cost",
    "slippage",
    "fees",
    "stress_net",
    "quantity",
    "entry_time",
    "exit_time",
    "entry_bid",
    "entry_ask",
    "exit_bid",
    "exit_ask",
    "hold",
)


def confirmed_breakout(first, second):
    midpoint = (D(str(first.high)) + D(str(first.low))) / 2
    return first.close > first.open and D(str(second.low)) >= midpoint and second.close > first.high


class QuoteHistory:
    def __init__(self, download, feed="iex"):
        self.feed = feed
        self.output = OUT if feed == "iex" else OUT / "sip-holdout"
        self.headers = Alpaca().headers if download else None
        self.lock = Lock()
        self.next_request = 0.0

    def latest(self, symbol, observed):
        if self.headers is None:
            raise ValueError(f"Missing cached observation for {symbol} {observed}. Use --download.")
        params = dict(
            feed=self.feed,
            start=(observed - timedelta(minutes=1)).isoformat(),
            end=observed.isoformat(),
            sort="desc",
            limit=1,
        )
        # Leave room under Basic's 200 requests/min rate for the running worker.
        with self.lock:
            delay = max(0, self.next_request - time.monotonic())
            self.next_request = time.monotonic() + delay + 0.45
        time.sleep(delay)
        url = f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes?" + urlencode(params)
        for attempt in range(3):
            try:
                page = request_json(url, self.headers)
                break
            except (ValueError, TimeoutError, ConnectionError) as error:
                if attempt == 2 or "HTTP 40" in str(error):
                    raise
                time.sleep(2**attempt)
        rows = page["quotes"] or []
        if not rows:
            return None
        row = rows[0]
        if instant(row["t"]) > observed:
            raise ValueError("Quote is newer than the simulated polling time")
        return [row["t"], str(row["bp"]), str(row["ap"])]


def market_bars(download):
    path = OUT / "iex-5min-raw.json"
    if not path.exists():
        if not download:
            raise ValueError("Missing bar cache. Use --download.")
        warmup = "2025-12-15"
        cutoff = sessions("XNYS", END, END)[END][1]
        bars = Alpaca().history(
            list(SYMBOLS), warmup, END, "5Min", "iex", cutoff=cutoff, adjustment="raw"
        )
        if not bars:
            raise ValueError("Alpaca returned no regular-session bars")
        with new_cache_file(path) as tmp:
            tmp.write_text(json.dumps([asdict(b) for b in bars]), encoding="utf8")
    result = {s: [] for s in SYMBOLS}
    for row in json.loads(path.read_text(encoding="utf8")):
        result[row["symbol"]].append(Bar(**row))
    for series in result.values():
        series.sort(key=lambda b: instant(b.time))
        if len({instant(b.time) for b in series}) != len(series):
            raise ValueError("Duplicate timestamps in bar inputs")
    return result


@contextmanager
def day_observations(day, symbol, closing, source, directory):
    path = directory / f"{day}-{symbol}.json"
    cache = json.loads(path.read_text(encoding="utf8")) if path.exists() else {}
    old_size = len(cache)

    def observations(decision):
        tick = decision
        while tick < closing:
            key = tick.isoformat()
            if key not in cache:
                cache[key] = source.latest(symbol, tick)
            row = cache[key]
            yield (
                Quote(tick, instant(row[0]), D(row[1]), D(row[2]))
                if row
                else Quote(tick, tick, D(0), D(0))
            )
            tick += POLL

    try:
        yield observations
    finally:
        if len(cache) != old_size:
            with new_cache_file(path) as tmp:
                tmp.write_text(json.dumps(cache), encoding="utf8")


def fill_costs(details, net):
    qty = details["quantity"]
    mid_in = (details["entry_bid"] + details["entry_ask"]) / 2
    mid_out = (details["exit_bid"] + details["exit_ask"]) / 2
    gross = qty * (mid_out - mid_in)
    spread = qty * (details["entry_ask"] - mid_in + mid_out - details["exit_bid"])
    slip = qty * (details["entry_ask"] + details["exit_bid"]) * fast_dollar_exit.SLIPPAGE
    if abs(gross - spread - slip - fast_dollar_exit.FEES - net) > D("0.000001"):
        raise ValueError("Quote P/L does not reconcile")
    return dict(
        gross_mid=gross,
        spread_cost=spread,
        slippage=slip,
        fees=fast_dollar_exit.FEES,
        stress_net=net - slip,
    )


def evaluate_day(task, source):
    day, symbol, closing, signals = task
    rows = []
    with day_observations(day, symbol, closing, source, source.output / "quotes") as observations:
        for name, decision, signal in signals:
            details = {}
            outcome, net = ("no signal", None)
            if signal:
                outcome, net = simulate(
                    observations(decision),
                    decision,
                    closing,
                    None,
                    True,
                    fast=True,
                    details=details,
                )
            row = dict(
                day=day,
                symbol=symbol,
                period="holdout" if day >= HOLDOUT else "reference",
                rule=name,
                decision=decision.isoformat(),
                signal=int(signal),
                outcome=outcome,
                net=net,
            )
            if net is not None:
                row.update(
                    **fill_costs(details, net),
                    **{k: v for k, v in details.items() if k in FIELDS},
                )
            rows.append(row)
    return rows


def write_csv(path, fields, rows):
    with new_cache_file(path) as tmp:
        with tmp.open("w", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)


def summarize(ledger, output):
    summaries = []
    paired = {}
    for row in ledger:
        day = row["day"]
        totals = paired.setdefault(day, {"day": day, "period": row["period"]})
        rule = row["rule"]
        totals[rule] = totals.get(rule, D(0)) + (row["net"] or D(0))
    for totals in paired.values():
        totals["difference"] = totals["confirmed_breakout"] - totals["opening_ema"]
    write_csv(
        output / "daily.csv",
        ("day", "period", "opening_ema", "confirmed_breakout", "difference"),
        [paired[d] for d in sorted(paired)],
    )
    for period in sorted({r["day"][:7] for r in ledger} | {r["period"] for r in ledger}):
        for rule in ("opening_ema", "confirmed_breakout"):
            rows = [
                r for r in ledger if r["rule"] == rule and period in (r["period"], r["day"][:7])
            ]
            fills = [r for r in rows if r["net"] is not None]
            outcomes = Counter(r["outcome"] for r in rows)
            equity = peak = drawdown = D(0)
            days = sorted({r["day"] for r in rows})
            for day in days:
                equity += paired[day][rule]
                peak = max(peak, equity)
                drawdown = max(drawdown, peak - equity)
            sums = {
                field: sum((r[field] for r in fills), D(0))
                for field in ("gross_mid", "spread_cost", "slippage", "fees", "net", "stress_net")
            }
            summaries.append(
                dict(
                    period=period,
                    rule=rule,
                    sessions=len(days),
                    decisions=len(rows),
                    signals=sum(r["signal"] for r in rows),
                    no_signal=outcomes["no signal"],
                    cost_filter=outcomes["cost filter"],
                    no_entry_quote=outcomes["no entry quote"],
                    trades=len(fills),
                    wins=sum(r["net"] > 0 for r in fills),
                    losses=sum(r["net"] < 0 for r in fills),
                    flat=sum(r["net"] == 0 for r in fills),
                    target=outcomes["target"],
                    trailing_stop=outcomes["trailing stop"],
                    timed_exit=outcomes["five-minute exit"],
                    max_daily_drawdown=drawdown,
                    **sums,
                )
            )
    write_csv(output / "summary.csv", summaries[0].keys(), summaries)


def experiment(download, feed):
    bars = market_bars(download)
    schedule = sessions("XNYS", HOLDOUT if feed == "sip" else START, END)
    tasks = []
    for symbol, series in bars.items():
        by_time = {instant(b.time): i for i, b in enumerate(series)}
        for day, (opening, closing) in sorted(schedule.items()):
            i = by_time.get(opening)
            j = by_time.get(opening + BAR)
            if i is None or i < 200 or j != i + 1:
                raise ValueError(f"Missing opening bars or warmup on {day} for {symbol}")
            baseline = bool(
                fast_dollar_exit.evaluate(Context(series[: i + 1], i, [], {"ema_length": 12}))
            )
            signals = [
                ("opening_ema", opening + BAR, baseline),
                ("confirmed_breakout", opening + 2 * BAR, confirmed_breakout(series[i], series[j])),
            ]
            tasks.append((day, symbol, closing, signals))
    source = QuoteHistory(download, feed)
    ledger = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for index, rows in enumerate(pool.map(lambda t: evaluate_day(t, source), sorted(tasks)), 1):
            ledger.extend(rows)
            if index % 25 == 0:
                print(f"Scored {index}/{len(tasks)} symbol-sessions", flush=True)
    if any(row["outcome"] == "unresolved exit" for row in ledger):
        raise ValueError("Unresolved exit requires review before reporting net results")
    write_csv(source.output / "ledger.csv", FIELDS, ledger)
    summarize(ledger, source.output)
    print(f"{len(ledger)} decisions written to {source.output / 'ledger.csv'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--download", action="store_true", help="Fetch missing read-only market data"
    )
    parser.add_argument(
        "--quote-feed",
        choices=("iex", "sip"),
        default="iex",
        help="IEX for the original study or SIP for the execution-feed holdout check",
    )
    args = parser.parse_args()
    experiment(args.download, args.quote_feed)
