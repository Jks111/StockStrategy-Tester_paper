"""Compare the ATR trail with and without its entry spread filter, using observed bid/ask quotes."""

import argparse
import csv
import gzip
import json
import sqlite3
import sys
from contextlib import closing, contextmanager
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
if __package__:
    from .replay_day_patterns import PERIODS, sample
else:
    from replay_day_patterns import PERIODS, sample
from quantlab.calendars import sessions
from quantlab.data.providers import Alpaca
from quantlab.data.quote_replay import (
    POLL as POLL,
)
from quantlab.data.quote_replay import (
    Quote as Quote,
)
from quantlab.data.quote_replay import (
    historical_updates as historical_updates,
)
from quantlab.data.quote_replay import (
    sample_updates as sample_updates,
)
from quantlab.data.quote_replay import (
    simulate as simulate,
)
from quantlab.domain import Bar, Context, instant
from quantlab.storage import STATE
from quantlab.strategies import fast_dollar_exit
from quantlab.strategies.opening_ema_trailing import evaluate_atr

CACHE = STATE / "experiments" / "day-quotes-v1"
D = Decimal


def journal_quotes(symbol, opening, end):
    uri = (STATE / "research.sqlite").resolve().as_uri() + "?mode=ro"
    last = None
    with closing(sqlite3.connect(uri, uri=True)) as db:
        for seen, encoded in db.execute(
            "SELECT time,json_extract(context,'$.quote') FROM worker_journal "
            "WHERE kind='decision' AND symbol=? AND time>=? AND time<? "
            "AND json_type(context,'$.quote')='object' ORDER BY time,id",
            (symbol, opening.isoformat(), end.isoformat()),
        ):
            q = json.loads(encoded)
            observed, stamp = instant(seen), instant(q["t"])
            # Several strategy decisions can log the same snapshot in a single check.
            if last and stamp == last.stamp and observed - last.observed < POLL / 2:
                continue
            last = Quote(observed, stamp, D(str(q["bp"])), D(str(q["ap"])))
            yield last


@contextmanager
def new_cache_file(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
    try:
        yield temporary
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def opening_history(symbol, day, opening, download):
    path = CACHE / "iex-bars" / f"{symbol}-{day}.json"
    if not path.exists():
        if not download:
            raise ValueError(f"No cached IEX opening bars for {symbol} {day}. Use --download.")
        start = (opening.date() - timedelta(days=10)).isoformat()
        bars = sorted(
            Alpaca().history(
                [symbol],
                start,
                day,
                "5Min",
                "iex",
                cutoff=opening + timedelta(minutes=5),
                adjustment="raw",
            ),
            key=lambda b: instant(b.time),
        )
        if len(bars) < 15 or instant(bars[-1].time) != opening:
            raise ValueError(f"Incomplete opening bar or warmup for {symbol} {day}")
        with new_cache_file(path) as temporary:
            temporary.write_text(json.dumps([asdict(b) for b in bars]), encoding="utf8")
    return [Bar(**row) for row in json.loads(path.read_text(encoding="utf8"))]


def cached_quotes(symbol, feed, opening, end, download, window_minutes=None):
    path = CACHE / feed / f"{symbol}-{opening.date()}.csv.gz"
    if window_minutes and not path.is_file():
        end = min(end, opening + timedelta(minutes=window_minutes))
        path = path.with_name(f"{symbol}-{opening.date()}-open{window_minutes}m.csv.gz")
    if not path.exists():
        if not download:
            raise ValueError(
                f"No cached {feed} quotes for {symbol} {opening.date()}. Use --download."
            )
        if end > datetime.now(timezone.utc) - timedelta(minutes=16):
            raise ValueError("Download a completed session ending at least 16 minutes ago")
        print(
            f"Downloading {feed.upper()} quotes for {symbol} {opening.date()}",
            file=sys.stderr,
            flush=True,
        )
        with new_cache_file(path) as temporary:
            with gzip.open(temporary, "wt", newline="", encoding="utf8") as f:
                writer = csv.writer(f)
                count = 0
                updates = historical_updates(symbol, feed, opening, end)
                for q in sample_updates(updates, opening, end):
                    writer.writerow((q.observed.isoformat(), q.stamp.isoformat(), q.bid, q.ask))
                    count += 1
                if not count:
                    raise ValueError(f"No historical quotes returned for {symbol} {opening.date()}")
    with gzip.open(path, "rt", encoding="utf8") as f:
        for seen, stamp, bid, ask in csv.reader(f):
            yield Quote(instant(seen), instant(stamp), D(bid), D(ask))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--period", choices=PERIODS, default="later")
    parser.add_argument("--source", choices=("journal", "iex", "sip"), default="journal")
    parser.add_argument("--symbol", choices=("AAPL", "AMZN", "SPY"))
    parser.add_argument("--strategy", choices=("atr", "fast"), default="atr")
    parser.add_argument(
        "--date", type=date.fromisoformat, help="Replay one completed US session, YYYY-MM-DD"
    )
    parser.add_argument("--download", action="store_true", help="Cache missing historical quotes")
    args = parser.parse_args()
    symbols = [args.symbol] if args.symbol else ["AAPL", "AMZN", "SPY"]
    if args.date:
        day = args.date.isoformat()
        hours = sessions("XNYS", day, day).get(day)
        if not hours or hours[1] > datetime.now(timezone.utc) - timedelta(minutes=16):
            parser.error("Choose a completed US session ending at least 16 minutes ago")
        for name, (refs, _, end, scored) in PERIODS.items():
            if scored <= day <= end and all(
                (STATE / "market" / f"{v}.csv.gz").is_file() for v in refs.values()
            ):
                _, bars, complete = sample(name)
                if day in complete:
                    break
        else:
            bars = {s: opening_history(s, day, hours[0], args.download) for s in symbols}
        days = [day]
    else:
        _, bars, days = sample(args.period)
    schedule = sessions("XNYS", days[0], days[-1])
    writer = csv.writer(sys.stdout, lineterminator="\n")
    fast = args.strategy == "fast"
    columns = ("filled_value_usd", "target_usd", "loss_usd", "hold_seconds") if fast else ()
    writer.writerow(
        (
            "session",
            "symbol",
            "source",
            "strategy",
            "atr_distance",
            "entry_rule",
            "outcome",
            "net_usd",
            *columns,
        )
    )
    for day in days:
        opening, end = schedule[day]
        for symbol in symbols:
            history = bars[symbol]
            index = next(i for i, b in enumerate(history) if b.session == day)
            context = Context(history, index, [], {"ema_length": 12})
            signal = fast_dollar_exit.evaluate(context) if fast else evaluate_atr(context)
            if not signal:
                writer.writerow(
                    (
                        day,
                        symbol,
                        args.source,
                        args.strategy,
                        "",
                        "both",
                        "no opening signal",
                        "",
                        *[""] * len(columns),
                    )
                )
                continue
            distance = D(str(signal.stop_distance))
            if args.source == "journal":
                ticks = list(journal_quotes(symbol, opening, end))
            else:
                # Extend the download only if a position still needs an exit observation.
                for window in (12, 60, None):
                    ticks = list(
                        cached_quotes(symbol, args.source, opening, end, args.download, window)
                    )
                    if all(
                        simulate(
                            ticks, opening + timedelta(minutes=5), end, distance, f, fast=fast
                        )[0]
                        != "unresolved exit"
                        for f in (False, True)
                    ):
                        break
            for filtered in (False, True):
                details = {}
                outcome, net = simulate(
                    ticks,
                    opening + timedelta(minutes=5),
                    end,
                    distance,
                    filtered,
                    fast=fast,
                    details=details,
                )
                writer.writerow(
                    (
                        day,
                        symbol,
                        args.source,
                        args.strategy,
                        "" if fast else f"{distance:.4f}",
                        "filtered" if filtered else "unfiltered",
                        outcome,
                        f"{net:.2f}" if net is not None else "",
                        *(
                            f"{details[k]:.2f}" if k in details else ""
                            for k in (("filled", "target", "loss", "hold") if fast else ())
                        ),
                    )
                )


if __name__ == "__main__":
    main()
