"""Account-scoped weekly entry evidence for the two read-only views."""

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from .monitor.contract import WEEKLY_ARMS, validate_fast, validate_weekly

MESSAGES = {
    "Waiting for a fresh quote": "quote",
    "Waiting for the completed 09:30 IEX opening bar": "opening",
    "Below minimum buy size after cash, ticker, or stop-risk limits": "budget",
    "Asset unavailable for fractional paper trading": "asset",
    "New entries paused for session after external sale": "sale",
    "Deferred opposing order in same check": "opposing",
    "Order window or quote expired before submission": "timeout",
}


def decision(message):
    if message.startswith("Ask ") and "outside" in message and "IEX open" in message:
        return "band"
    if message.endswith("waiting for open order confirmation"):
        return "blocked"
    if "on hold: broker has" in message:
        return "mismatch"
    return MESSAGES.get(message, "unknown")


def summarize(db, account, session, now):
    day = session["day"]
    opening = datetime.fromisoformat(session["opening"]).astimezone(timezone.utc)
    start, end = opening + timedelta(seconds=60), opening + timedelta(seconds=300)
    if opening.date().isoformat() != day or session["seed"]["entry"] != day:
        raise ValueError("Inconsistent plan")
    slots = {
        (arm, symbol): "unknown"
        for arm, symbols in session["seed"]["picks"].items()
        for symbol in symbols
    }
    # Exclude generic post-cutoff decisions. Never substitute a simulated reason.
    for arm, symbol, message in db.execute(
        """SELECT strategy,symbol,message FROM main.worker_journal
           WHERE time>=? AND time<? AND kind='decision'
           AND json_extract(context,'$.account')=? ORDER BY id""",
        (start.isoformat(), end.isoformat(), account),
    ):
        if (arm, symbol) in slots:
            slots[arm, symbol] = decision(message)
    for arm, symbol, qty, status in db.execute(
        """SELECT strategy,symbol,qty,status FROM paper_basket_orders
           WHERE account=? AND day=? AND side='buy' ORDER BY rowid""",
        (account, day),
    ):
        key = arm, symbol
        if key not in slots or slots[key] == "filled":
            continue
        if Decimal(qty or 0) > 0:
            slots[key] = "filled" if status == "filled" else "partial"
        elif slots[key] != "partial":
            slots[key] = status if status in ("expired", "rejected", "canceled") else "pending"
    report = dict(
        day=day,
        closed=now >= end,
        slots=[dict(arm=a, symbol=s, reason=r) for (a, s), r in slots.items()],
    )
    validate_weekly(report)
    return report


def fast_result(root, account, day, plan):
    if not account or not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
        return None
    scope = hashlib.sha256(json.dumps(account, sort_keys=True).encode()).hexdigest()
    path = root / "bc-shadow" / scope / f"{day}.json"
    try:
        if path.stat().st_size > 150_000:
            return None
        result = json.loads(path.read_bytes())
        if result["version"] == "bc-033-v1" and result["day"] == day and result["plan"] == plan:
            return result
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def projection(result, slots):
    if not result:
        return None
    try:
        if {(r["arm"], r["symbol"]) for r in result["rows"]} != {
            (r["arm"], r["symbol"]) for r in slots
        }:
            return None
        brief = {
            k: result[k]
            for k in (
                "phase",
                "polls",
                "recordedPolls",
                "unchecked",
                "control",
                "paper",
                "fast",
                "recorded",
            )
        }
        if result.get("adjusted"):
            brief["adjusted"] = result["adjusted"]
            brief["matched"] = result["latency"]["matched"]
            brief["unfilled"] = result["latency"]["unfilled"]
        validate_fast(brief, len(slots))
        if brief["paper"]["fills"] != sum(r["reason"] in ("filled", "partial") for r in slots):
            return None
        return brief
    except (ValueError, KeyError, TypeError):
        return None


def read_weekly(db, account, root, day=None, now=None):
    """Use only the active account's saved observation, even if another is newer."""
    if not account:
        return None
    try:
        scope = hashlib.sha256(json.dumps(account, sort_keys=True).encode()).hexdigest()
        folder = root / "weekly-observations" / scope
        if day is None:
            day = max((p.stem for p in folder.glob("????-??-??.json")), default="")
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", day):
            return None
        path = folder / (day + ".json")
        if path.stat().st_size > 2_000_000:
            return None
        session = json.loads(path.read_bytes())
        if session["day"] != day or not set(session["seed"]["picks"]) <= WEEKLY_ARMS:
            return None
        report = summarize(db, account, session, now or datetime.now(timezone.utc))
        sim = projection(fast_result(root, account, day, session.get("plan")), report["slots"])
        if sim:
            report["simulation"] = sim
        return report
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        InvalidOperation,
    ):
        return None
