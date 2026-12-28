"""Timing and conservative reservation checks for weekly paper entries."""

import json
from datetime import timedelta
from decimal import ROUND_UP, Decimal
from math import floor

from .calendars import schedule
from .data.providers import NY
from .worker_weekly import ENTRY_MINUTES, NAMES, week_dates

CADENCE = 5
CENT = Decimal(".01")
OPEN_BUY = {"new", "accepted", "pending_new", "partially_filled"}


def next_wait(now, elapsed, weekly, normal):
    """Align the opening checks with the exchange. Never queue missed ticks."""
    delay = max(1.0, normal - elapsed)
    if not weekly:
        return delay
    local = now.astimezone(NY)
    day = local.date().isoformat()
    hours = schedule("XNYS", local.year).get(day)
    if not hours or week_dates(day)[0] != day:
        return delay
    seconds = (now - hours[0]).total_seconds()
    if seconds < -30:
        return min(delay, max(0.1, -30 - seconds))
    if seconds < ENTRY_MINUTES * 60 + 10:
        return max(0.1, (floor(seconds / CADENCE) + 1) * CADENCE - seconds)
    return delay


def warm_names(weekly, session, now):
    """Refresh eligibility before the opening rush without delaying exit orders."""
    if weekly.plan.get("entry") != session or not weekly.enabled:
        return []
    hours = schedule("XNYS", int(session[:4])).get(session)
    if not hours or not timedelta(seconds=30) < hours[0] - now <= timedelta(minutes=10):
        return []
    if getattr(weekly, "eligibility_day", None) != session:
        weekly.eligibility_day = session
        weekly.assets.clear()
    names = {s for seq in weekly.plan["picks"].values() for s in seq}
    return sorted(names - weekly.assets.keys())[:4]


def weekly_claim(db, account, row, order):
    """A local intent and a matching broker order must both specify the original cap."""
    if (
        row["side"] != "buy"
        or row["strategy"] not in NAMES
        or row["status"] not in OPEN_BUY
        or not row.get("broker_id")
        or row.get("unconfirmed")
    ):
        return None
    local = db.execute(
        """SELECT context FROM worker_journal WHERE kind='intent'
           AND json_extract(context,'$.order_id')=? AND strategy=? AND symbol=?
           AND json_extract(context,'$.account')=?""",
        (row["cid"], row["strategy"], row["symbol"], account),
    ).fetchall()
    if len(local) != 1:
        return None
    try:
        intent = json.loads(local[0][0])
        total, limit = Decimal(intent["notional"]), Decimal(intent["limit_price"])
        qty, avg = Decimal(row["qty"]), Decimal(row["avg"])
        if (
            intent["side"] != "buy"
            or not all(n.is_finite() for n in (total, limit, qty, avg))
            or total <= 0
            or limit <= 0
            or qty < 0
            or avg < 0
            or avg > limit
            or (qty > 0) != (avg > 0)
            or (qty > 0) != (row["status"] == "partially_filled")
        ):
            return None
        remaining = (total - qty * avg).quantize(CENT, rounding=ROUND_UP)
        if remaining <= 0:
            return None
        expected = (
            row["cid"],
            row["broker_id"],
            row["symbol"],
            row["status"],
            total,
            limit,
            qty,
            avg,
        )
        if order_signature(order) == expected:
            return expected, remaining
    except (KeyError, TypeError, ArithmeticError, ValueError):
        return None
    return None


def order_signature(order):
    try:
        if (
            order["side"] != "buy"
            or order["type"] != "limit"
            or order["time_in_force"] != "day"
            or order.get("qty") is not None
            or order.get("replaced_by")
            or order.get("replaces")
            or order.get("legs")
        ):
            return None
        return (
            order["client_order_id"],
            order["id"],
            order["symbol"],
            order["status"],
            Decimal(order["notional"]),
            Decimal(order["limit_price"]),
            Decimal(order["filled_qty"]),
            Decimal(order["filled_avg_price"] or "0"),
        )
    except (KeyError, TypeError, ArithmeticError, ValueError):
        return None


def reservations(pending_buys, open_orders, now):
    """Require a one-to-one match, including partial fills, in both broker reads."""
    if not pending_buys:
        return {}
    day = now.astimezone(NY).date().isoformat()
    hours = schedule("XNYS", int(day[:4])).get(day)
    if (
        not hours
        or not 60 <= (now - hours[0]).total_seconds() < ENTRY_MINUTES * 60
        or week_dates(day)[0] != day
        or len(open_orders) >= 500
    ):
        return None
    orders = [o for o in open_orders if o.get("side") == "buy"]
    live = {o.get("client_order_id"): o for o in orders}
    if len(live) != len(orders) or len(orders) != len(pending_buys):
        return None
    result = {}
    for row in pending_buys:
        claim = row.get("weekly_claim")
        if not claim or row["day"] != day or row.get("unconfirmed"):
            return None
        order = live.pop(row["cid"], None)
        if order is None or order_signature(order) != claim[0]:
            return None
        result[row["cid"]] = claim[1]
    return result or None
