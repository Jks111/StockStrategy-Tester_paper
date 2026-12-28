"""Post-session sensitivity test. Never an input to live decisions."""

import json
import sqlite3
from contextlib import closing
from datetime import timedelta
from decimal import Decimal
from statistics import median

from .domain import instant
from .weekly_trial import CUTOFF, Book, cents, confirmed


def evidence(path, account, session):
    """Align the account's own intents, send acknowledgements and observed broker updates."""
    opening = instant(session["opening"])

    def second(stamp):
        return (instant(stamp) - opening).total_seconds()

    orders = {}
    checks = []
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
    ) as db:
        db.execute("PRAGMA query_only=ON")
        source = db.execute(
            """
            SELECT time,kind,strategy,symbol,message,context FROM worker_journal
            WHERE time>=? AND time<? AND json_extract(context,'$.account')=?
              AND kind IN ('decision','intent','submitted','broker','order_rejected')
              AND strategy LIKE 'weekly_%' ORDER BY id""",
            (opening.isoformat(), (opening + timedelta(minutes=30)).isoformat(), account),
        )
        for stamp, kind, arm, symbol, message, raw in source:
            if symbol not in session["seed"]["picks"].get(arm, []):
                continue
            ctx = json.loads(raw)
            ev = ctx.get("evidence") or {}
            if kind == "decision" and ev.get("checked_at") and ev.get("held_shares") == "0":
                checked = second(ev["checked_at"])
                if 60 <= checked < CUTOFF and ctx.get("quote"):
                    checks.append(checked)
            if ctx.get("side") != "buy":
                continue
            cid = ctx.get("order_id")
            if not cid:
                continue
            t = second(stamp)
            if kind == "intent" and ev.get("checked_at") and ctx.get("limit_price"):
                tick = second(ev["checked_at"])
                if 60 <= tick < CUTOFF:
                    checks.append(tick)
                    orders[cid] = dict(
                        key=(arm, symbol),
                        check=tick,
                        amount=cents(ctx["notional"]),
                        limit=Decimal(ctx["limit_price"]),
                        intent=t,
                    )
            elif cid in orders:
                o = orders[cid]
                if kind == "submitted":
                    o["sent"] = t
                elif kind in ("broker", "order_rejected"):
                    o.setdefault("ack", t)
                    if kind == "order_rejected" or message in (
                        "canceled",
                        "expired",
                        "filled",
                        "rejected",
                    ):
                        o["terminal"] = t
    if not checks:
        return None
    samples = [o for o in orders.values() if "sent" in o and "ack" in o and o["ack"] >= o["sent"]]
    if not samples or len(samples) != len(orders):
        return None
    # Delays come from this same session. This is diagnostic, never a forward forecast.
    return dict(
        first=min(checks),
        delay=max(1.0, median(o["sent"] - o["check"] for o in samples)),
        ack=median(o["ack"] - o["sent"] for o in samples),
        orders={o["key"]: o for o in samples},
    )


def replay(session, frames, tape, paper, profile):
    """Hold outstanding cash through cutoff. Substitution cannot fund additional entries."""
    if not profile:
        return None
    by_key = {(p["arm"], p["symbol"]): p for p in paper}
    book = Book(session["seed"], "fast", set())
    resume = 0
    last = 0
    seen = {}
    polls = 0
    for frame in frames:
        sec = frame["second"]
        if sec < profile["first"] or sec < resume:
            continue
        if not 60 <= sec < CUTOFF or sec <= last:
            raise ValueError("Invalid execution clock")
        confirmed(book, tape, last, sec)
        prior = [f for f in session["frames"] if f["second"] <= sec]
        book.decide(dict(frame, assets=prior[-1].get("assets", {}) if prior else {}))
        polls += 1
        last = sec
        for row in book.pending():
            if row["decision"] != sec:
                continue
            key = row["arm"], row["symbol"]
            o = profile["orders"].get(key)
            actual = by_key.get(key)
            if (
                o
                and actual
                and o["amount"] == row["amount"]
                and o["limit"] == Decimal(row["limit"])
                and abs(o["check"] - sec) <= 5
                and "terminal" in o
            ):
                seen[key] = actual
                # Preserve the measured initial reconciliation wait. After that
                # a confirmed open order blocks only its ticker, with cash reserved.
                resume = max(resume, sec + max(0.0, o["ack"] - o["check"]))
                delay = max(1.0, o["sent"] - o["check"])
            else:
                delay = profile["delay"]
                resume = max(resume, sec + delay + profile["ack"])
            row["route_delay"] = delay
    if not polls:
        return None
    confirmed(book, tape, last, CUTOFF)
    book.request_expiry()
    for row in book.pending():
        book.confirm_expiry(row)
    rows = book.report()["rows"]
    unfilled = 0
    for r in rows:
        a = seen.get((r["arm"], r["symbol"]))
        if a is None:
            continue
        if a["spent"] > r["amount"] + 1:
            return None
        if not a["spent"]:
            unfilled += 1
        r.update(spent=a["spent"], qty=a["qty"], avg=a.get("avg"), source="paper")
    return dict(
        rows=rows,
        matched=len(seen),
        unfilled=unfilled,
        polls=polls,
        start=round(profile["first"] - 60, 2),
        delay=round(profile["delay"], 2),
        confirmation=round(profile["ack"], 2),
    )
