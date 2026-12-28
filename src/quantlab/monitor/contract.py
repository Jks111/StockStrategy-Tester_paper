"""Data allowed across the monitor boundary. Shared by the writer and standalone reader."""

import json
import math
import re
from datetime import datetime
from decimal import Decimal

LIMIT = 512 * 1024
WEEKLY_ARMS = {"weekly_followers", "weekly_independent", "weekly_coordinated", "weekly_adaptive"}
WEEKLY_CODES = {
    "filled", "partial", "pending", "expired", "rejected", "canceled", "quote", "opening",
    "budget", "asset", "sale", "opposing", "timeout", "band", "blocked", "mismatch", "unknown",
}
STATES = {
    "starting",
    "checking",
    "active",
    "orders",
    "closed",
    "exits",
    "stopping",
    "stopped",
    "retrying",
    "error",
    "rejected",
    "unavailable",
}
STEPS = {"account", "ledger", "session", "positions", "data", "rules"}
ACTIONS = {
    "held",
    "waiting",
    "skipped",
    "recorded",
    "signal",
    "submitted",
    "filled",
    "partial",
    "rejected",
    "unconfirmed",
    "expired",
    "canceled",
    "external",
    "mismatch",
}
# Only emit these literal reasons. Never pass provider errors, journal context or logs through.
REASONS = (
    "Scheduled weekly exit",
    "Leader and peer group trailed SPY",
    "Scheduled month-end exit",
    "Scheduled tenth-session insider exit",
    "Five-minute holding limit",
    "Entry fill time unavailable",
    "Observed range stop",
    "Observed range target",
    "Observed trailing stop",
    "Observed price target",
    "Observed stop price",
    "Observed cash target",
    "Mean recovered",
    "Holding time limit",
    "EMA momentum lost",
    "Next available session",
    "Session exit",
    "Scheduled near-close entry",
    "Price below rolling mean",
    "No eligible entry signal",
    "Insufficient completed bars",
    "Waiting for Friday",
    "Waiting for prior-session daily bars",
    "Waiting for the completed 09:30 IEX opening bar",
    "Order window or quote expired",
    "Order window or quote expired before submission",
    "Below minimum buy size after cash, ticker, or stop-risk limits",
    "Deferred opposing order in same check",
    "New entries paused for session after external sale",
    "Insider opening bar missing or ask outside 1% band",
    "Outside the opening price band",
    "Asset unavailable for fractional paper trading",
    "Waiting for a valid market quote",
    "Waiting for the entry window",
    "Monitoring exit conditions",
    "Manual exit only",
    "Waiting for a quote after the fill",
    "Entry conditions not met",
    "Already recorded",
    "Broker and ledger quantities differ",
    "Waiting for open order confirmation",
    "Alpaca confirmation pending",
    "Broker rejected the order",
    "External sale reconciled",
    "Order canceled",
    "Order expired",
    "Strategy entry",
    "Strategy exit",
    "Strategy conditions met",
)


def require(condition):
    if not condition:
        raise ValueError("Invalid monitor snapshot")


def timestamp(value):
    require(type(value) is str and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value))
    datetime.fromisoformat(value)


def number(value):
    require(type(value) in (float, int) and math.isfinite(value) and abs(value) < 1e15)


def position(row):
    require(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", row["symbol"]))
    require(re.fullmatch(r"[\w .·/$()+%&,:×–—-]{1,100}", row["strategy"]))


def validate_fast(data, count):
    require(type(data) is dict)
    extra = {"adjusted", "matched", "unfilled"} if "adjusted" in data else set()
    require(set(data) == extra | {
        "phase", "polls", "recordedPolls", "paper", "control", "fast", "recorded", "unchecked"
    })
    require(data["phase"] in ("live", "provisional", "audited", "backfill"))
    for k in ("polls", "recordedPolls", "unchecked"):
        require(type(data[k]) is int and 0 <= data[k] <= 64)
    if extra:
        require(type(data["matched"]) is int and type(data["unfilled"]) is int)
        require(0 <= data["unfilled"] <= data["matched"] <= count)
    for key in ("paper", "fast", "recorded", "control", "adjusted"):
        if key == "adjusted" and not extra:
            continue
        row = data[key]
        if row is None and key in ("recorded","control"):
            continue
        require(type(row) is dict and set(row) == {"fills","spent","net"})
        require(type(row["fills"]) is int and 0 <= row["fills"] <= count)
        require(type(row["spent"]) is int and 0 <= row["spent"] <= 100_000_000)
        require(row["net"] is None or (type(row["net"]) is int and abs(row["net"]) <= 100_000_000))


def validate_weekly(report):
    require(type(report) is dict and set(report) - {"simulation"} == {"day", "closed", "slots"})
    require(re.fullmatch(r"\d{4}-\d\d-\d\d", report["day"]))
    datetime.strptime(report["day"], "%Y-%m-%d")
    require(type(report["closed"]) is bool)
    require(type(report["slots"]) is list and 0 < len(report["slots"]) <= 64)
    if "simulation" in report:
        validate_fast(report["simulation"], len(report["slots"]))
    seen = set()
    for r in report["slots"]:
        require(type(r) is dict and set(r) == {"arm", "symbol", "reason"})
        require(r["arm"] in WEEKLY_ARMS and r["reason"] in WEEKLY_CODES)
        require(re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", r["symbol"]))
        key = r["arm"], r["symbol"]
        require(key not in seen)
        seen.add(key)


def encode(data):
    """Reject extra fields, invalid numbers and mismatched versions on both sides."""
    require(
        set(data) - {"weekly"}
        == {
            "version",
            "time",
            "heartbeat",
            "state",
            "step",
            "open",
            "nextOpen",
            "nextClose",
            "lots",
            "activity",
            "demo",
        }
    )
    require(type(data["version"]) is int and data["version"] == 1 and type(data["demo"]) is bool)
    require(data["state"] in STATES and (data["step"] is None or data["step"] in STEPS))
    require(type(data["open"]) is bool)
    timestamp(data["time"])
    for key in ("heartbeat", "nextOpen", "nextClose"):
        if data[key] is not None:
            timestamp(data[key])
    lots = data["lots"]
    require(lots is None or (type(lots) is list and len(lots) <= 1000))
    for lot in lots or []:
        require(set(lot) == {"symbol", "strategy", "qty", "entry", "bid", "quoteTime", "pnl"})
        position(lot)
        require(re.fullmatch(r"\d{1,15}(\.\d{1,18})?", lot["qty"]) and Decimal(lot["qty"]) > 0)
        number(lot["entry"])
        require(lot["entry"] > 0)
        if lot["bid"] is None:
            require(lot["pnl"] is None and lot["quoteTime"] is None)
        else:
            number(lot["bid"])
            require(lot["bid"] > 0)
            number(lot["pnl"])
            timestamp(lot["quoteTime"])
    require(type(data["activity"]) is list and len(data["activity"]) <= 64)
    for event in data["activity"]:
        require(set(event) == {"symbol", "strategy", "time", "action", "side", "reason"})
        position(event)
        timestamp(event["time"])
        require(event["side"] in ("buy", "sell", None) and event["action"] in ACTIONS)
        require(event["reason"] in REASONS)
    if "weekly" in data:
        require(lots is not None)
        validate_weekly(data["weekly"])
    body = json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    require(len(body) <= LIMIT)
    return body
