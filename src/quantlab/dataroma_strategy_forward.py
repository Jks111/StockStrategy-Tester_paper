"""Freeze Dataroma backtest winners before replaying their forward sessions."""

import json
from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from .calendars import sessions
from .data.highest_volume_day import snapshot as volume_snapshot
from .data.providers import NY, Alpaca
from .dataroma_backtest import ranked_results
from .dataroma_forward import HORIZONS
from .domain import instant
from .engine import backtest
from .recent import BAR_INTERVAL, daily_bars
from .storage import digest
from .strategies import definition


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS dataroma_strategy_cohorts (
        id TEXT PRIMARY KEY, payload TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS dataroma_strategy_outcomes (
        cohort TEXT, ticker TEXT, horizon INTEGER, payload TEXT NOT NULL,
        PRIMARY KEY (cohort, ticker, horizon)
    )""")


def enroll(store, batch_id, now=None):
    with store.connect() as db:
        initialize(db)
        existing = db.execute(
            "SELECT payload FROM dataroma_strategy_cohorts WHERE id=?", (batch_id,),
        ).fetchone()
    if existing:
        return json.loads(existing[0])
    batch = store.stock_batch(batch_id)
    if batch.get("study") != "dataroma":
        raise ValueError("Choose a saved Dataroma strategy comparison")
    now = now or datetime.now(UTC)
    today = now.astimezone(NY).date()
    upcoming = [(date, opens) for date, (opens, _) in sessions(
        "XNYS", today.isoformat(), (today + timedelta(days=70)).isoformat(),
    ).items() if opens > now]
    entry, opens = upcoming[0]
    pairs = []
    for row in ranked_results(batch):
        symbol, winner = row["symbol"], row["winner"]
        if not winner:
            continue
        outcome = next(result for result in batch["outcomes"] if result.get("run_id") == winner["run_id"])
        baseline = next(ref for ref in outcome["comparisons"] if ref["symbol"] == symbol)
        if entry <= winner["end"]:
            raise ValueError("The forward entry must follow the end of the backtest")
        spec = store.run(winner["run_id"])["spec"]
        pairs.append({
            "symbol": symbol, "winner": winner, "spec": spec,
            "timeframe": definition(spec["strategy"])["timeframe"],
            "baseline_run": baseline["run_id"],
            "hold_risk": store.run(baseline["run_id"])["spec"]["risk"],
        })
    if not pairs:
        raise ValueError("No strategies with trades and a matched buy-and-hold result")
    cohort = {
        "id": batch_id, "feed": batch["feed"], "registered_at_utc": now.isoformat(),
        "entry_session": entry, "entry_at_utc": opens.isoformat(), "pairs": pairs,
        "exits": {str(n): upcoming[n - 1][0] for n in HORIZONS},
    }
    with store.connect() as db:
        db.execute("INSERT OR IGNORE INTO dataroma_strategy_cohorts VALUES (?, ?)", (batch_id, json.dumps(cohort)))
        return json.loads(db.execute(
            "SELECT payload FROM dataroma_strategy_cohorts WHERE id=?", (batch_id,),
        ).fetchone()[0])


def report(store):
    with store.connect() as db:
        initialize(db)
        cohorts = [json.loads(row[0]) for row in db.execute(
            "SELECT payload FROM dataroma_strategy_cohorts ORDER BY rowid DESC"
        )]
        results = {(row[0], row[1], row[2]): json.loads(row[3]) for row in db.execute(
            "SELECT cohort,ticker,horizon,payload FROM dataroma_strategy_outcomes"
        )}
    for cohort in cohorts:
        for pair in cohort["pairs"]:
            pair["returns"] = {str(n): results.get((cohort["id"], pair["symbol"], n)) for n in HORIZONS}
    return cohorts


def hold_return(open_price, close_price, risk):
    capital = risk["capital"]
    entry_cost = (risk["spread_bps"] / 2 + risk["slippage_bps"]) / 10000
    qty = (capital - risk["commission"]) / (open_price * (1 + entry_cost))
    if risk["share_mode"] == "whole":
        qty = int(qty)
    invested = qty * open_price * (1 + entry_cost) + (risk["commission"] if qty else 0)
    return 100 * (qty * close_price - invested) / capital


def replay(store, cohort, pair, day, schedule, prices, events):
    entry, feed, symbol = cohort["entry_session"], cohort["feed"], pair["symbol"]
    spec = {**pair["spec"], "start": entry, "end": day, "split": "dataroma_forward"}
    through = schedule[day][1]
    symbol_bars = [bar for bar in prices[symbol] if bar.session <= day]
    first = next((bar for bar in symbol_bars if bar.session == entry), None)
    last = next((bar for bar in reversed(symbol_bars) if bar.session == day), None)
    observed = {bar.session for bar in symbol_bars if entry <= bar.session}
    if any(entry <= session <= day and session not in observed for session in schedule):
        raise ValueError("A trading session is missing on the study feed")
    if (first is None or last is None or first.open <= 0 or instant(first.time) != schedule[entry][0]
            or instant(last.time) + BAR_INTERVAL < through):
        raise ValueError("Opening or closing bar unavailable on the study feed")
    warmed = (datetime.fromisoformat(entry) - timedelta(days=140 if pair["timeframe"] == "1Day" else 14)).date().isoformat()
    series = {symbol: [bar for bar in symbol_bars if warmed <= bar.session]}
    if spec["strategy"] == "residual_reversion":
        series["SPY"] = [bar for bar in prices["SPY"] if warmed <= bar.session <= day]
    if pair["timeframe"] == "1Day":
        series = {ticker: list(daily_bars(bars, schedule, through)) for ticker, bars in series.items()}
    meta = {"source": "alpaca", "feed": feed, "timeframe": pair["timeframe"], "symbols": list(series)}
    if spec["strategy"] == "highest_volume_day":
        bars, meta = volume_snapshot(symbol, entry, day, through, feed, store.root)
        series = {symbol: bars}
        meta["symbols"] = [symbol]
    meta["id"] = digest({ticker: [asdict(bar) for bar in bars] for ticker, bars in series.items()})
    known_events = [event for event in events if event.symbol == symbol and event.available_at
                    and instant(event.available_at) <= through]
    result = backtest(spec, meta, series, known_events, liquidate_end=False)
    capital = spec["risk"]["capital"]
    return {
        "strategy_return": 100 * (result["metrics"]["end_equity"] / capital - 1),
        "hold_return": hold_return(first.open, last.close, pair["hold_risk"]),
        "closed_trades": result["metrics"]["trades"], "open_positions": len(result["open_positions"]),
        "data_hash": meta["id"], "hold_open": first.open, "hold_close": last.close,
        "engine_hash": result["manifest"]["code_hash"],
        "events_hash": result["manifest"]["events_hash"],
    }


def measure(store, now=None):
    now = now or datetime.now(UTC)
    measured, pending = 0, []
    for cohort in report(store):
        cutoff = now - timedelta(minutes=16 if cohort["feed"] == "sip" else 0)
        entry = cohort["entry_session"]
        start = (datetime.fromisoformat(entry) - timedelta(days=140)).date().isoformat()
        schedule = sessions("XNYS", start, cohort["exits"]["20"])
        due = [(pair, n, day) for pair in cohort["pairs"] for n, day in cohort["exits"].items()
               if pair["returns"][n] is None and schedule[day][1] <= cutoff]
        if not due:
            continue
        symbols = {pair["symbol"] for pair, _, _ in due}
        if any(pair["spec"]["strategy"] == "residual_reversion" for pair, _, _ in due):
            symbols.add("SPY")
        history = defaultdict(list)
        end = max(day for _, _, day in due)
        for bar in Alpaca().history(sorted(symbols), start, end, "5Min", cohort["feed"], cutoff=cutoff):
            if bar.session in schedule:
                history[bar.symbol].append(bar)
        for bars in history.values():
            bars.sort(key=lambda bar: bar.time)
        events = store.events()
        outcomes = []
        for pair, n, day in due:
            try:
                result = replay(store, cohort, pair, day, schedule, history, events)
            except ValueError as error:
                pending.append({"symbol": pair["symbol"], "horizon": int(n), "message": str(error)})
                continue
            result.update(measured_at_utc=now.isoformat(), exit_session=day)
            outcomes.append((cohort["id"], pair["symbol"], int(n), json.dumps(result, allow_nan=False)))
        with store.connect() as db:
            cursor = db.executemany("INSERT OR IGNORE INTO dataroma_strategy_outcomes VALUES (?, ?, ?, ?)", outcomes)
            measured += cursor.rowcount
    return {"measured": measured, "pending": pending}
