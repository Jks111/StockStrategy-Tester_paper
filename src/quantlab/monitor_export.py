"""Opt-in local producer. No listener and no request path back from the viewer."""

import json
import logging
import os
import sqlite3
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from threading import Event, Thread

from .domain import instant
from .monitor.contract import REASONS, STATES, STEPS, encode
from .strategies import definition
from .worker_performance import performance

DECISIONS = {
    "holding": ("held", "Monitoring exit conditions"),
    "data": ("waiting", "Waiting for a valid market quote"),
    "window": ("waiting", "Waiting for the entry window"),
    "blocked": ("skipped", "Entry conditions not met"),
    "signal": ("skipped", "No eligible entry signal"),
    "recorded": ("recorded", "Already recorded"),
    "rejected": ("rejected", "Broker rejected the order"),
}
BROKER = {
    "filled": "filled",
    "partially_filled": "partial",
    "canceled": "canceled",
    "rejected": "rejected",
    "expired": "expired",
    "Manual/external sale": "external",
}
ISSUES = {
    "rejected": "Broker rejected the order",
    "unconfirmed": "Alpaca confirmation pending",
    "expired": "Order expired",
    "canceled": "Order canceled",
    "external": "External sale reconciled",
}


def stamp(value):
    return instant(value).strftime("%Y-%m-%dT%H:%M:%SZ") if value else None


@contextmanager
def ledger(path, account):
    # No creation, migration, broker lookup or historical fallback to the last account.
    # Mask legacy unscoped quotes even for the shared performance calculations.
    with closing(
        sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.5)
    ) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA temp_store=MEMORY")
        db.create_function("monitor_account", 0, lambda: account, deterministic=True)
        db.execute("""CREATE TEMP VIEW worker_journal AS SELECT * FROM main.worker_journal
                      WHERE json_extract(context, '$.account') = monitor_account()""")
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        yield db


def holdings(db, account):
    pairs = db.execute(
        """SELECT DISTINCT strategy,symbol FROM paper_basket_orders
                           WHERE account=? AND CAST(qty AS REAL)>0""",
        (account,),
    ).fetchall()
    strategies = sorted({row["strategy"] for row in pairs})
    symbols = sorted({row["symbol"] for row in pairs})
    results, _ = performance(db, account, strategies, symbols)
    lots = []
    for group in results:
        for h in group["holdings"]:
            mark = h["mark"]
            lots.append(
                dict(
                    symbol=h["symbol"],
                    strategy=group["name"],
                    qty=format(Decimal(h["qty"]), "f"),
                    entry=h["entry"],
                    bid=float(mark["bp"]) if mark else None,
                    quoteTime=stamp(mark["t"]) if mark else None,
                    pnl=h["pnl"],
                )
            )
    return lots


def describe(row, context):
    message = row["message"]
    kind = row["kind"]
    if kind == "decision":
        action, reason = DECISIONS.get(context.get("state"), (None, None))
        if "on hold: broker has" in message:
            return "mismatch", "Broker and ledger quantities differ"
        if message.endswith("waiting for open order confirmation"):
            return "waiting", "Waiting for open order confirmation"
        if message.startswith("Ask ") and "outside" in message:
            return "skipped", "Outside the opening price band"
        if message == "Holding · manual exit only":
            return "held", "Manual exit only"
        if message == "Holding · waiting for a quote after the entry fill":
            return "held", "Waiting for a quote after the fill"
        return action, message if message in REASONS else reason
    action = BROKER.get(message) if kind == "broker" else kind.removeprefix("order_")
    if action in ISSUES:
        return action, ISSUES[action]
    reason = row["reason"] or message
    fallback = {"buy": "Strategy entry", "sell": "Strategy exit"}.get(context.get("side"))
    return action, reason if reason in REASONS else fallback or "Strategy conditions met"


def recent(db, account):
    # Keep order events visible even during bursts of routine checks.
    events = []
    seen = set()
    for kind, limit in (
        ("broker", 20),
        ("submitted", 8),
        ("signal", 8),
        ("order_rejected", 4),
        ("order_unconfirmed", 4),
        ("decision", 100),
    ):
        rows = db.execute(
            """
            SELECT j.id,j.time,j.kind,j.symbol,j.strategy,j.message,j.context,o.reason
            FROM worker_journal j LEFT JOIN paper_basket_orders o
              ON o.cid=json_extract(j.context,'$.order_id') AND o.account=?
            WHERE j.kind=? ORDER BY j.id DESC LIMIT ?""",
            (account, kind, limit),
        )
        for row in rows:
            if not row["symbol"] or not row["strategy"]:
                continue
            context = json.loads(row["context"])
            action, reason = describe(row, context)
            if not action:
                continue
            if kind == "decision":
                key = (row["strategy"], row["symbol"])
                if key in seen or len(seen) >= 20:
                    continue
                seen.add(key)
            try:
                name = definition(row["strategy"])["name"]
            except ValueError:
                continue
            side = context.get("side")
            events.append(
                (
                    row["id"],
                    dict(
                        symbol=row["symbol"],
                        strategy=name,
                        time=stamp(row["time"]),
                        action=action,
                        reason=reason,
                        side=side if side in ("buy", "sell") else None,
                    ),
                )
            )
    return [event for _, event in sorted(events, reverse=True)]


def snapshot(basket):
    from .paper_basket import scheduled_market

    now = datetime.now(timezone.utc)
    with basket.lock:
        thread, account, trace = basket.thread, basket.account_id, basket.trace
        heartbeat = basket.heartbeat
        state = basket.entry_gate["state"]
        if not (thread and thread.is_alive()):
            state = "error" if state == "error" else "stopped"
        elif basket.stop.is_set():
            state = "stopping"
    with trace.lock:
        stage = trace.steps[-1]["key"] if trace.steps and not trace.finished else None
    market = scheduled_market(now)
    data = dict(
        version=1,
        demo=False,
        time=stamp(now.isoformat()),
        heartbeat=stamp(heartbeat),
        state=state if state in STATES else "unavailable",
        step=stage if stage in STEPS and state == "checking" else None,
        open=market["is_open"],
        nextOpen=stamp(market["next_open"]),
        nextClose=stamp(market["next_close"]),
        lots=None,
        activity=[],
    )
    if account:
        with ledger(basket.store.db, account) as db:
            data["lots"] = holdings(db, account)
            data["activity"] = recent(db, account)
    with basket.lock:
        if account != basket.account_id or thread is not basket.thread:
            raise ValueError("Paper session changed during export")
    return data


class Publisher:
    def __init__(self, basket):
        self.basket = basket
        self.folder = basket.store.root / "monitor"
        self.path = self.folder / "snapshot.json"
        self.stop = Event()
        self.thread = Thread(target=self._run, name="monitor-export", daemon=True)

    def start(self):
        self.folder.mkdir(mode=0o700, exist_ok=True)
        if self.folder.resolve() != self.folder.absolute():
            raise ValueError("Monitor directory must not be a link")
        self.path.unlink(missing_ok=True)
        self.thread.start()

    def publish(self):
        data = encode(snapshot(self.basket))
        with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as output:
            temp = self.folder / output.name
            try:
                output.write(data)
                output.close()
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)

    def _run(self):
        while not self.stop.is_set():
            try:
                self.publish()
            except Exception:
                # A bad export must neither affect trading nor expose raw errors.
                logging.warning("Monitor export unavailable")
                self._invalidate()
            self.stop.wait(20)

    def _invalidate(self):
        try:
            self.path.unlink(missing_ok=True)
        except OSError:
            logging.warning("Monitor snapshot could not be removed")

    def close(self):
        self.stop.set()
        if self.thread.ident is not None:
            self.thread.join()
            self._invalidate()
