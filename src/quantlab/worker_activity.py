"""Read-only execution trace and a bounded projection of the paper journal."""

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic

# Only show excerpts from the version loaded by this process. A saved line number
# from a different revision must never point at an unrelated branch after an update.
_FILE = Path(__file__).with_name("paper_basket.py")
try:
    _SOURCE = _FILE.read_text(encoding="utf-8")
except OSError:
    _SOURCE = ""
_VERSION = hashlib.sha256(_SOURCE.encode()).hexdigest()[:16]
_LINES = _SOURCE.splitlines()


def journal_site():
    """Record the calling branch, stepping past shared logging helpers."""
    frame = sys._getframe(2)
    if frame.f_code.co_name in ("note", "report"):
        frame = frame.f_back
    if frame and frame.f_globals.get("__name__") == "quantlab.paper_basket":
        return [_VERSION, frame.f_lineno]


def excerpt(site):
    if not site or site[0] != _VERSION or not 1 <= site[1] <= len(_LINES):
        return None
    line = site[1]
    start = max(line - 3, 1)
    return {"start": start, "line": line, "lines": _LINES[start - 1:line + 3]}


class CheckTrace:
    """Keep the last check in memory, including short steps between UI polls."""

    def __init__(self):
        self.lock = Lock()
        self.steps = []
        self.started = self.finished = self.result = self.outcome = None
        self.failed = False

    def begin(self):
        with self.lock:
            self.steps = []
            self.started = datetime.now(timezone.utc).isoformat()
            self.finished = self.result = self.outcome = None
            self.failed = False

    def step(self, key, detail):
        # Mark the next statement in cycle as the start of this stage.
        line = sys._getframe(1).f_lineno + 1
        with self.lock:
            now = monotonic()
            if self.steps:
                self.steps[-1]["end"] = now
            self.steps.append({"key": key, "detail": detail, "start": now, "line": line})

    def detail(self, text):
        with self.lock:
            self.steps[-1]["detail"] = text

    def finish(self, result, failed=False):
        with self.lock:
            if self.steps:
                self.steps[-1]["end"] = monotonic()
            self.finished = datetime.now(timezone.utc).isoformat()
            self.result, self.failed = result, failed

    def snapshot(self):
        with self.lock:
            now = monotonic()
            return {
                "started": self.started, "finished": self.finished, "result": self.result,
                "failed": self.failed,
                "steps": [
                    {"key": s["key"], "detail": s["detail"],
                     "ms": round((s.get("end", now) - s["start"]) * 1000),
                     "code": excerpt((_VERSION, s["line"]))}
                    for s in self.steps
                ],
            }


# Reserve space for less frequent events even after a weekend of market checks.
_LIMITS = {"decision": 100, "worker": 16, "signal": 20, "intent": 12, "submitted": 12,
           "broker": 20, "order_rejected": 10, "order_unconfirmed": 10}
_FIELDS = """side qty notional filled_qty fill_delta average_fill executed_at bid ask quote_time
    quote_age_seconds held_shares entry_price gross_pnl_at_bid stop_price target_price target_bid
    estimated_net_usd gain_budget_usd loss_budget_usd exit_deadline entry_window friday_required
    session minutes_since_open minutes_until_close feed bars_available timeframe bar_session bar_close
    atr14 rolling_mean z_score ema12 ranking_feed signal_day scheduled_exit adaptive_choice
    stop_distance risk_cap order_budget minimum_order ticker_room cash_available shared_budget
    remaining_shared_budget reserve_pct strategy_room slot_cap entry_cap
    open_price open_move_pct max_open_move_pct limit_price""".split()


def _event(row, data):
    evidence = data.get("evidence") or {}
    values = {k: data.get(k, evidence.get(k)) for k in _FIELDS}
    return {
        **{key: row[key] for key in ("id", "time", "kind", "strategy", "symbol", "message")},
        "state": data.get("state"), "code": excerpt(data.get("site")),
        "values": {k: v for k, v in values.items() if isinstance(v, (int, float, str))},
    }


def activity(basket, cursor=None):
    with basket.lock:
        account = basket.account_id
        alive = bool(basket.thread and basket.thread.is_alive())
        wake = basket.next_check
        result = {
            "running": alive, "stopping": alive and basket.stop.is_set(),
            "message": basket.message, "gate": basket.entry_gate, "market": basket.market,
            "next_in": max(0, round(wake - monotonic())) if alive and wake else None,
            "check": basket.trace.snapshot(),
            "scoped": account is not None,
        }
    with basket.store.connect() as db:
        latest = db.execute("SELECT max(id) FROM worker_journal").fetchone()[0] or 0
        scope = hashlib.sha256(str(account).encode()).hexdigest()[:12]
        result["cursor"] = f"{latest}-{scope}"
        if cursor != result["cursor"]:
            events = []
            for kind, limit in _LIMITS.items():
                rows = db.execute(
                    """SELECT * FROM worker_journal WHERE kind=? AND id<=?
                       ORDER BY id DESC LIMIT ?""", (kind, latest, limit)
                )
                for row in rows:
                    data = json.loads(row["context"])
                    if account is None or data.get("account") in (None, account):
                        events.append(_event(row, data))
            result["events"] = sorted(events, key=lambda event: event["id"], reverse=True)
    return result
