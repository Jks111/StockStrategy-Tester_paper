"""Persist Helsinki-day snapshots of Paper Worker activity and settled results."""

import json
from collections import Counter, defaultdict, deque
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal as D
from zoneinfo import ZoneInfo

from .domain import instant
from .storage import now
from .strategies import definition
from .worker_performance import CAT_RATE, SEC_RATE, allocate_fees, consume_lots

HELSINKI = ZoneInfo("Europe/Helsinki")


def local_day(stamp=None):
    return (stamp or datetime.now(UTC)).astimezone(HELSINKI).date().isoformat()


def day_bounds(day):
    day = date.fromisoformat(day)
    start = datetime.combine(day, time.min, HELSINKI)
    return tuple(value.astimezone(UTC).isoformat() for value in (start, start + timedelta(days=1)))


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS worker_daily_reports (
        account TEXT NOT NULL, day TEXT NOT NULL, generated_at TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(account, day)
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS worker_journal_time ON worker_journal(time)")


def account_key(db, account):
    if account is not None:
        return account
    latest = db.execute("SELECT account FROM paper_basket_orders ORDER BY rowid DESC LIMIT 1").fetchone()
    return latest[0] if latest else ""


def saved_report(store, account, day):
    day = date.fromisoformat(day).isoformat()
    with store.connect() as db:
        account = account_key(db, account)
        choices = db.execute(
            "SELECT day,generated_at FROM worker_daily_reports WHERE account=? ORDER BY day DESC", (account,),
        ).fetchall()
        row = db.execute("SELECT payload FROM worker_daily_reports WHERE account=? AND day=?", (account, day)).fetchone()
    return {"day": day, "today": local_day(), "saved": [dict(choice) for choice in choices],
            "report": json.loads(row[0]) if row else None}


def confirmed_fills(db, account):
    """Convert cumulative broker quantities and average prices to individual fills."""
    for order in db.execute(
        "SELECT rowid, * FROM paper_basket_orders WHERE account=? AND CAST(qty AS REAL)>0 ORDER BY rowid", (account,),
    ):
        cumulative = notional = D(0)
        fields = {key: order[key] for key in ("cid", "strategy", "symbol", "side", "reason")}
        states = db.execute("""
            SELECT id,time,context FROM worker_journal
            WHERE kind='broker' AND json_extract(context,'$.order_id')=? ORDER BY id
            """, (order["cid"],)).fetchall()
        for state in states:
            data = json.loads(state["context"])
            qty, avg = D(data.get("filled_qty") or "0"), D(data.get("average_fill") or "0")
            delta, change = qty - cumulative, qty * avg - notional
            if delta <= 0 or change <= 0:
                continue
            stamp = instant(data.get("executed_at") or state["time"])
            yield {**fields, "time": stamp, "day": local_day(stamp),
                   "sequence": state["id"], "source": "execution time" if data.get("executed_at") else "broker observation",
                   "quantity": delta, "price": change / delta, "value": change}
            cumulative, notional = qty, qty * avg
        delta = D(order["qty"]) - cumulative
        change = D(order["qty"]) * D(order["avg"]) - notional
        if delta > 0 and change > 0:
            yield {**fields, "time": None, "day": order["day"], "sequence": order["rowid"],
                   "source": "order session only", "quantity": delta, "price": change / delta, "value": change}


def sort_fill(fill):
    # Older fills lack a timestamp. Keep their buys before and sells after timed activity.
    fallback = datetime.min if fill["side"] == "buy" else datetime.max
    return fill["day"], fill["time"] or fallback.replace(tzinfo=UTC), fill["sequence"]


def build(db, account, day, generated_at):
    bounds = day_bounds(day)
    events = [dict(row) for row in db.execute("""
        SELECT j.time,j.kind,j.strategy,j.symbol,j.message,j.context FROM worker_journal j
        WHERE j.time>=? AND j.time<? AND (
            j.kind IN ('decision','signal','submitted') OR (j.kind='intent' AND EXISTS (
                SELECT 1 FROM paper_basket_orders o
                WHERE o.cid=json_extract(j.context,'$.order_id') AND o.account=?
                  AND (CAST(o.qty AS REAL)>0 OR o.status IN ('accepted','new','pending_new'))
            ) AND NOT EXISTS (
                SELECT 1 FROM worker_journal s
                WHERE s.kind='submitted' AND json_extract(s.context,'$.order_id')=json_extract(j.context,'$.order_id')
            ))
        ) ORDER BY j.id
        """, (*bounds, account))]
    decisions = Counter()
    activity = []
    strategies = defaultdict(Counter)
    restored = set()
    for event in events:
        context = json.loads(event.pop("context"))
        if context.get("account") not in (None, account):
            continue
        if event["kind"] == "decision":
            decisions[event["message"]] += 1
            continue
        if event["kind"] == "intent":
            order_id = context["order_id"]
            if order_id in restored:
                continue
            restored.add(order_id)
            event["kind"] = "submitted"
            event["message"] += " · recovered from order history"
        if event["strategy"]:
            strategies[event["strategy"]][event["kind"]] += 1
        activity.append({**event, "side": context.get("side")})

    lots = defaultdict(deque)
    fees = defaultdict(lambda: defaultdict(D))
    today_fills = []
    for fill in sorted(confirmed_fills(db, account), key=sort_fill):
        if fill["day"] > day:
            break
        strategy, symbol = fill["strategy"], fill["symbol"]
        qty, price = fill["quantity"], fill["price"]
        realized, unmatched = None, D(0)
        if fill["side"] == "buy":
            lots[strategy, symbol].append([qty, price])
        else:
            realized, unmatched = consume_lots(lots[strategy, symbol], qty, price)
        if fill["day"] != day:
            continue
        fees["cat"][strategy] += qty * CAT_RATE
        if fill["side"] == "sell":
            fees["sec"][strategy] += fill["value"] * SEC_RATE
        result = strategies[strategy]
        result[fill["side"]] += 1
        result["realized"] += realized if realized is not None else D(0)
        result["unmatched"] += bool(unmatched)
        today_fills.append({
            **{key: fill[key] for key in ("cid", "strategy", "symbol", "side", "reason", "source")},
            "time": fill["time"].isoformat() if fill["time"] else None,
            "quantity": str(qty), "price": float(price), "value": float(fill["value"]),
            "realized": float(realized) if realized is not None and not unmatched else None,
        })

    by_strategy = []
    fee_totals = allocate_fees(fees)
    for strategy, counts in sorted(strategies.items()):
        realized = None if counts["unmatched"] else float(counts["realized"])
        by_strategy.append({
            "strategy": strategy, "name": definition(strategy)["name"],
            "signals": counts["signal"], "submitted": counts["submitted"],
            "buys": counts["buy"], "sells": counts["sell"],
            "realized": realized, "fees": float(fee_totals[strategy]),
        })
    holdings = [{"strategy": strategy, "symbol": symbol, "quantity": str(sum(qty for qty, _ in queue)),
                 "cost": float(sum(qty * price for qty, price in queue))}
                for (strategy, symbol), queue in sorted(lots.items()) if queue]
    realized = None if any(row["realized"] is None for row in by_strategy) else sum(
        (counts["realized"] for counts in strategies.values()), D(0),
    )
    fee_total = sum(fee_totals.values(), D(0))
    return {
        "day": day, "generated_at": generated_at,
        "summary": {
            "signals": sum(row["signals"] for row in by_strategy),
            "submitted": sum(row["submitted"] for row in by_strategy),
            "buys": sum(row["buys"] for row in by_strategy), "sells": sum(row["sells"] for row in by_strategy),
            "realized": None if realized is None else float(realized), "fees": float(fee_total),
            "net": None if realized is None else float(realized - fee_total), "checks": sum(decisions.values()),
            "positions": len(holdings),
        },
        "strategies": by_strategy, "fills": today_fills, "holdings": holdings,
        "decisions": decisions.most_common(),
        "activity": activity[-100:],
    }


def save_report(store, account, day):
    day = date.fromisoformat(day).isoformat()
    if day > local_day():
        raise ValueError("Choose today or an earlier date")
    generated_at = now()
    with store.connect() as db:
        db.execute("BEGIN")
        account = account_key(db, account)
        report = build(db, account, day, generated_at)
    with store.connect() as db:
        db.execute("""
            INSERT INTO worker_daily_reports VALUES (?,?,?,?)
            ON CONFLICT(account,day) DO UPDATE SET generated_at=excluded.generated_at,payload=excluded.payload
            WHERE excluded.generated_at>=worker_daily_reports.generated_at
            """, (account, day, generated_at, json.dumps(report, allow_nan=False)))
    return saved_report(store, account, day)
