"""Execution sensitivity for archived coordinated picks. Only --fetch reads remote market data."""
import argparse
import csv
import hashlib
import json
import sqlite3
import sys
import time
from collections import defaultdict
from contextlib import closing
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from quantlab.calendars import schedule
from quantlab.data.providers import Alpaca, request_json
from quantlab.domain import instant
from quantlab.paper_basket import MAX_SIZING_EQUITY, STRATEGY_LIMITS, slot_limit
from quantlab.worker_weekly import ENTRY_MINUTES, JOINT, Weekly, weekly_limit, within_open_band

OUT = ROOT / "var/experiments/weekly-entry-20261214"


def archived():
    groups = defaultdict(list)
    for folder in ("recent", "last"):
        path = ROOT / "var/experiments/ql-cycle-002" / folder / "trades.csv"
        with path.open() as f:
            for row in csv.DictReader(f):
                if "2025" <= row["entry"][:4] <= "2026":
                    if row["ticker"] == "BF-B":
                        row["ticker"] = "BF.B"
                    groups[row["entry"]].append(row)
    return groups


def fetch(groups):
    today = Weekly(ROOT / "var").plan
    assert today["entry"] == "2026-12-14"
    names = {day: sorted({r["ticker"] for r in rows}) for day, rows in groups.items()}
    names[today["entry"]] = sorted({t for picks in today["picks"].values() for t in picks})
    OUT.mkdir(parents=True, exist_ok=True)
    client = Alpaca()
    for day, symbols in names.items():
        path = OUT / (day + ".json")
        if path.exists():
            continue
        opening = schedule("XNYS", int(day[:4]))[day][0]
        params = dict(symbols=",".join(symbols), start=opening.isoformat(),
                      end=(opening + timedelta(minutes=15) - timedelta(seconds=1)).isoformat(),
                      timeframe="1Min", feed="iex", adjustment="raw", limit=10000)
        data = request_json("https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params),
                            client.headers)
        if data.get("next_page_token") or not isinstance(data.get("bars"), dict):
            raise ValueError(day)
        path.write_text(json.dumps(data["bars"], sort_keys=True))
        time.sleep(0.35)
    print("Cached sessions", len(names))


def load_minutes(day):
    opening = schedule("XNYS", int(day[:4]))[day][0]
    raw = (OUT / (day + ".json")).read_bytes()
    return raw, {s: {int((instant(b["t"]) - opening).total_seconds() // 60): b
                     for b in bars} for s, bars in json.loads(raw).items()}


def historical(groups, *, stress_delay=False):
    # IEX fills are proxies. Use prior completed close + costs as a simulated
    # ask and require the following print to be marketable before counting a fill.
    digest = hashlib.sha256()
    ledger = []
    scenarios = [(1, 5, False, 8), (1, 15, False, 8), (1, 15, True, 8)]
    if stress_delay:
        scenarios.extend([(8, 5, False, 8), (8, 15, False, 8), (8, 15, True, 8), (8, 15, True, 16)])
    for day, rows in sorted(groups.items()):
        raw, prices = load_minutes(day)
        digest.update(raw)
        budget = float(STRATEGY_LIMITS[JOINT]) / len(rows)
        for r in rows:
            bars = prices.get(r["ticker"], {})
            ref = D(str(bars[0]["o"])) if 0 in bars else None
            # Recover gross exit/open return from the original split-adjusted
            # coordinated exit. Anchor that ratio to the first IEX print.
            gross = (1 + (float(r["net"]) + .02) / float(r["budget"])) * 1.0008 / .9992
            for delay, window, band, bps in scenarios:
                minute, net = None, 0
                slip = D(bps) / 10000
                for i in range(delay, window):
                    if i-1 not in bars or i not in bars:
                        continue
                    ask = D(str(bars[i-1]["c"])) * (1 + slip)
                    if band and (not ref or not within_open_band(ref, ask)):
                        continue
                    fill = D(str(bars[i]["o"])) * (1 + slip)
                    if band and fill > weekly_limit(ref):
                        break
                    minute = i
                    if ref:
                        net = budget * (gross * float(ref * (1-slip) / fill) - 1) - .02 * bps / 8
                    break
                ledger.append(dict(day=day, ticker=r["ticker"], delay=delay, window=window,
                                   band=band, bps=bps, reference=bool(ref), minute=minute, net=net))
    target = "ledger.csv" if stress_delay else "standard_entries.csv"
    with (OUT / target).open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ledger[0])
        writer.writeheader()
        writer.writerows(ledger)
    print("IEX bars SHA256", digest.hexdigest())
    print("Year delay window band bps attempts missing_open eligible matched_net matched_week_end_DD")
    for year in ("2025","2026",""):
        totals = defaultdict(list)
        for row in ledger:
            if row["day"].startswith(year):
                totals[row["delay"],row["window"],row["band"],row["bps"]].append(row)
        for key, records in totals.items():
            pnl = defaultdict(float)
            for r in records:
                pnl[r["day"]] += r["net"]
            equity = peak = float(MAX_SIZING_EQUITY)
            dd = 0
            for change in pnl.values():
                equity += change
                peak = max(peak, equity)
                dd = max(dd, peak-equity)
            print(year or "all", *key, len(records), sum(not r["reference"] for r in records),
                  sum(r["minute"] is not None for r in records), round(sum(pnl.values()),2), round(dd,2))


def monday():
    day = "2026-12-14"
    raw, prices = load_minutes(day)
    picks = Weekly(ROOT / "var").plan["picks"]
    allowed = {}
    with closing(sqlite3.connect((ROOT / "var/research.sqlite").as_uri()+"?mode=ro", uri=True)) as db:
        for strategy, ticker, context in db.execute(
            """SELECT strategy,symbol,context FROM worker_journal
            WHERE kind='decision' AND strategy LIKE 'weekly_%'
              AND time >= '2026-12-14T14:37:50' AND time < '2026-12-14T14:45:00'
            ORDER BY id"""
        ):
            ev = json.loads(context)["evidence"]
            bar = prices.get(ticker, {}).get(0)
            if (not bar or not 1 <= ev["minutes_since_open"] < ENTRY_MINUTES
                    or not -2 <= ev.get("quote_age_seconds",100) <= 60):
                continue
            ask = D(str(ev["ask"]))
            if (0 < D(str(ev["bid"])) <= ask and within_open_band(D(str(bar["o"])), ask)):
                allowed.setdefault((strategy,ticker), slot_limit(strategy,picks))
    print("Monday bars SHA256",hashlib.sha256(raw).hexdigest())
    print("Eligible after SPY", len(allowed), len({s for _,s in allowed}), sum(allowed.values()))
    for strategy, names in picks.items():
        print(strategy, [s for s in names if (strategy,s) in allowed])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--stress-delay", action="store_true",
                        help="Also reproduce the archived eight-minute settlement stress case")
    args = parser.parse_args()
    groups = archived()
    if args.fetch:
        fetch(groups)
    else:
        historical(groups, stress_delay=args.stress_delay)
        monday()
