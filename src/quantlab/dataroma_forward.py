"""Prospective Dataroma score cohorts measured on completed regular sessions."""

import json
from datetime import UTC, datetime, timedelta
from statistics import mean

from .calendars import sessions
from .data.providers import NY, Alpaca
from .dataroma import saved

HORIZONS = (1, 5, 20)
BENCHMARK = "SPY"


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS dataroma_cohorts (
        id TEXT PRIMARY KEY, payload TEXT NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS dataroma_outcomes (
        cohort TEXT, ticker TEXT, horizon INTEGER, stock REAL, benchmark REAL,
        PRIMARY KEY (cohort, ticker, horizon)
    )""")


def enroll(store, now=None):
    snapshot = saved(store.root)
    if not snapshot or not snapshot["ratings"]:
        return None
    now = now or datetime.now(UTC)
    if datetime.fromisoformat(snapshot["scored_at_utc"]) > now:
        raise ValueError("Dataroma scores have a future timestamp")
    start = now.astimezone(NY).date()
    upcoming = [(day, opens) for day, (opens, _) in sessions(
        "XNYS", str(start), str(start + timedelta(days=70)),
    ).items() if opens > now]
    entry, opens = upcoming[0]
    cohort = {"id": snapshot["fingerprint"], "registered_at_utc": now.isoformat(),
              "scored_at_utc": snapshot["scored_at_utc"], "source_url": snapshot["source_url"],
              "ratings": snapshot["ratings"], "entry_session": entry, "entry_at_utc": opens.isoformat(),
              "exits": {str(n): upcoming[n - 1][0] for n in HORIZONS}}
    with store.connect() as db:
        initialize(db)
        db.execute("INSERT OR IGNORE INTO dataroma_cohorts VALUES (?, ?)", (cohort["id"], json.dumps(cohort)))
    return cohort["id"]


def load(store):
    with store.connect() as db:
        initialize(db)
        cohorts = [json.loads(row[0]) for row in db.execute("SELECT payload FROM dataroma_cohorts ORDER BY rowid DESC")]
        results = {(row[0], row[1], row[2]): (row[3], row[4])
                   for row in db.execute("SELECT cohort,ticker,horizon,stock,benchmark FROM dataroma_outcomes")}
    return cohorts, results


def report(store):
    cohorts, results = load(store)
    for cohort in cohorts:
        for rating in cohort["ratings"]:
            rating["returns"] = {str(n): results.get((cohort["id"], rating["ticker"], n)) for n in HORIZONS}
        summary = []
        for horizon in HORIZONS:
            groups = {}
            for name, high in (("high", True), ("lower", False)):
                members = [r for r in cohort["ratings"] if (r["score"] >= 8) == high]
                completed = [r["returns"][str(horizon)] for r in members if r["returns"][str(horizon)] is not None]
                groups[name] = {"enrolled": len(members), "completed": len(completed),
                                "mean_return": mean(r[0] for r in completed) if completed else None,
                                "mean_excess": mean(r[0] - r[1] for r in completed) if completed else None}
            summary.append({"horizon": horizon, **groups})
        cohort["summary"] = summary
    return {"benchmark": BENCHMARK, "cohorts": cohorts}


def measure(store, now=None):
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(minutes=16)
    cohorts, results = load(store)
    due = []
    for cohort in cohorts:
        calendar = sessions("XNYS", cohort["entry_session"], cohort["exits"]["20"])
        due.extend((cohort, rating["ticker"], int(n), day) for n, day in cohort["exits"].items()
                   if calendar[day][1] <= cutoff for rating in cohort["ratings"]
                   if (cohort["id"], rating["ticker"], int(n)) not in results)
    if not due:
        return {"measured": 0, "missing_prices": 0}
    start = min(c["entry_session"] for c, *_ in due)
    end = max(day for *_, day in due)
    symbols = sorted({BENCHMARK, *(ticker for _, ticker, _, _ in due)})
    prices = {(bar.symbol, bar.session): bar for bar in Alpaca().history(symbols, start, end, "1Day", "sip", cutoff=cutoff)}
    outcomes = []
    for cohort, ticker, horizon, exit_day in due:
        entry = cohort["entry_session"]
        stock_start, stock_end, ref_start, ref_end = (prices.get(key) for key in (
            (ticker, entry), (ticker, exit_day), (BENCHMARK, entry), (BENCHMARK, exit_day),
        ))
        if not all((stock_start, stock_end, ref_start, ref_end)) or min(stock_start.open, ref_start.open) <= 0:
            continue
        outcomes.append((cohort["id"], ticker, horizon, 100 * (stock_end.close / stock_start.open - 1),
                         100 * (ref_end.close / ref_start.open - 1)))
    with store.connect() as db:
        db.executemany("INSERT OR IGNORE INTO dataroma_outcomes VALUES (?, ?, ?, ?, ?)", outcomes)
    return {"measured": len(outcomes), "missing_prices": len(due) - len(outcomes)}
