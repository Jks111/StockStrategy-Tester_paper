"""Forward execution for the dashboard's fixed, long-only Alpaca paper basket."""

import hashlib
import json
import math
import re
import sqlite3
import urllib.error
import urllib.request
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, ROUND_UP
from decimal import Decimal as D
from http.client import HTTPException
from threading import Event, Lock, Thread
from time import monotonic

from . import machine, weekly_execution, weekly_watch
from . import worker_insiders as insider
from .calendars import schedule, sessions
from .capital import CAPITAL_USD
from .data.providers import NY, Alpaca, ProviderRequestError, _RejectRedirects, request_json
from .domain import Context, instant
from .errors import PublicError, public_error
from .features import atr, ema, zscore

# Old saved replays import these names from paper_basket.
from .legacy_sizing import entry_sizing as entry_sizing
from .legacy_sizing import released_budget as released_budget
from .strategies import OPTIONAL_DAY_STRATEGIES, definition, fast_dollar_exit, load, range_leaders
from .strategies.insiders import NAMES as INSIDERS
from .strategies.insiders import POOL, PULLBACK, RECOVERY
from .strategies.opening_ema_trailing import (
    ATR_ID,
    TRAILING_STRATEGIES,
    exit_levels,
)
from .weekly_outcomes import UNSENT
from .worker_activity import CheckTrace, journal_site
from .worker_daily import day_bounds, initialize, local_day, save_report
from .worker_performance import performance
from .worker_weekly import (
    ADAPTIVE,
    ENTRY_MINUTES,
    FOLLOW,
    JOINT,
    MAX_OPEN_MOVE,
    MIX,
    Weekly,
    week_dates,
    weekly_limit,
    within_open_band,
)
from .worker_weekly import NAMES as WEEKLY

LIMIT_ENTRIES = {**dict.fromkeys(WEEKLY, ENTRY_MINUTES), **dict.fromkeys(INSIDERS, insider.ENTRY_MINUTES)}

SYMBOLS = ("AAPL", "AMZN", "SPY")
MONITORED_TRAILS = (*TRAILING_STRATEGIES, fast_dollar_exit.ID)
STRATEGIES = ("mean_reversion", "overnight_weekend")
BUY_HOLD = "buy_hold"
PAPER_STRATEGIES = (*STRATEGIES, BUY_HOLD)
EXIT_ONLY = ("overnight", "profit_target", range_leaders.ID)
# Limits at cost. The final $300 covers manual/staged holdings, or stays in cash.
STRATEGY_LIMITS = {
    ADAPTIVE: D("3000"), MIX: D("1800"), FOLLOW: D("1500"), JOINT: D("1200"),
    "mean_reversion": D("900"), "overnight_weekend": D("300"), BUY_HOLD: D("300"),
}
RETIRED_INTRADAY = ("opening_ema", *OPTIONAL_DAY_STRATEGIES)
MAX_SIZING_EQUITY = D(CAPITAL_USD)
DEFAULT_RESERVE = 10
MIN_ORDER_USD = D("1")
MAX_ORDER_FRACTION = D(".10")
TICKER_CAP_FRACTION = D(".20")
STOP_RISK_FRACTION = D(".0012")
BASE = "https://paper-api.alpaca.markets/v2"
FAILED = {"canceled", "expired", "rejected"}
DONE = {"filled", *FAILED}
CENT = D(".01")
POLL_SECONDS = 20
MAX_QUOTE_AGE_SECONDS = 60
QUOTE_CLOCK_SKEW_SECONDS = 2


def quote_values(quote, now, clock_start):
    """Validate a single IEX quote and bound its lifetime by elapsed broker time."""
    if not isinstance(quote, dict) or not isinstance(quote.get("t"), str):
        raise ValueError("Waiting for a fresh quote")
    try:
        age = (now - instant(quote["t"])).total_seconds()
    except (ValueError, OverflowError):
        raise ValueError("Waiting for a fresh quote") from None
    age_now = age + monotonic() - clock_start
    if not -QUOTE_CLOCK_SKEW_SECONDS <= age_now < MAX_QUOTE_AGE_SECONDS:
        raise ValueError("Waiting for a fresh quote")
    try:
        bid, ask = (D(str(quote[k])) for k in ("bp", "ap"))
        if not (math.isfinite(bid) and math.isfinite(ask) and 0 < bid <= ask):
            raise ValueError
    except (KeyError, ArithmeticError, ValueError, TypeError):
        raise ValueError("Invalid bid/ask spread") from None
    return bid, ask, age_now, clock_start + MAX_QUOTE_AGE_SECONDS - age


def submission_deadline(strategy, side, opening, closing, now, clock_start):
    """A slow request or database write must never extend an entry window."""
    cutoff = closing
    if side == "buy":
        if strategy in LIMIT_ENTRIES:
            cutoff = min(closing, opening + timedelta(minutes=LIMIT_ENTRIES[strategy]))
        elif strategy.startswith("overnight"):
            cutoff = closing - timedelta(seconds=30)
        elif strategy == "mean_reversion":
            cutoff = min(closing, opening + timedelta(minutes=5))
    return clock_start + (cutoff - now).total_seconds()


def shared_budget(account, reserve, invested, *, capital_limit=MAX_SIZING_EQUITY):
    capital = min(capital_limit, max(D(0), D(account["equity"])))
    floor = capital * D(reserve) / 100
    pool = capital - floor
    remaining = max(D(0), pool - invested)
    cash = max(D(0), D(account["cash"]) - floor)
    return {
        "capital": capital, "reserve_cash": floor, "shared_budget": pool, "invested": invested,
        "remaining": remaining, "cash_above_reserve": cash, "available": min(remaining, cash),
        "minimum_order": MIN_ORDER_USD,
        "maximum_order": capital * MAX_ORDER_FRACTION,
        "ticker_cap": capital * TICKER_CAP_FRACTION,
    }


def shared_entry_sizing(funds, ticker_exposure, *, ask=None, distance=0):
    ticker_room = max(D(0), funds["ticker_cap"] - ticker_exposure)
    risk_cap = (
        funds["capital"] * STOP_RISK_FRACTION * ask / D(str(distance))
        if distance > 0 else None
    )
    cash_for_order = max(D(0), funds["cash_above_reserve"] - CENT)
    constraints = [funds["maximum_order"], funds["available"], cash_for_order, ticker_room]
    if risk_cap is not None:
        constraints.append(risk_cap)
    cap = min(constraints).quantize(CENT, rounding=ROUND_DOWN)
    return {
        "base": funds["maximum_order"], "cap": cap, "remaining": funds["remaining"],
        "minimum": funds["minimum_order"], "ticker_room": ticker_room, "risk_cap": risk_cap,
        "budget": cap if cap >= funds["minimum_order"] else D(0),
    }


def slot_limit(strategy, picks):
    if strategy in INSIDERS:
        return insider.SLOTS[strategy]
    count = len(picks.get(strategy, ())) if strategy in WEEKLY else 1 if strategy == BUY_HOLD else len(SYMBOLS)
    if not count:
        return D(0)
    return (STRATEGY_LIMITS.get(strategy, D(0)) / count).quantize(CENT, rounding=ROUND_DOWN)


def strategy_sizing(funds, ticker_exposure, strategy, used, picks, *, ask=None, distance=0):
    sizing = shared_entry_sizing(funds, ticker_exposure, ask=ask, distance=distance)
    room = max(D(0), (insider.MAXIMUM if strategy in INSIDERS else STRATEGY_LIMITS.get(strategy, D(0))) - used)
    slot = slot_limit(strategy, picks)
    cap = min(sizing["cap"], room, slot).quantize(CENT, rounding=ROUND_DOWN)
    sizing.update(cap=cap, strategy_room=room, slot=slot, budget=cap if cap >= MIN_ORDER_USD else D(0))
    return sizing


def manual_buy_limit(account, reserve, rows, positions, ask):
    """Reconcile the whole account before committing cash for one share."""
    shares = defaultdict(D)
    prices = {}
    for row in rows:
        if row["status"] not in DONE:
            raise ValueError("Wait for the pending order in the Worker ledger to settle")
        key = row["strategy"], row["symbol"]
        qty = D(row["qty"])
        if row["side"] == "buy" and qty:
            prices[key] = D(row["avg"])
        shares[key] += qty if row["side"] == "buy" else -qty

    owned = defaultdict(D)
    invested = manual = D(0)
    for key, qty in shares.items():
        if not qty:
            continue
        if qty < 0 or prices.get(key, D(0)) <= 0:
            raise ValueError("Reconcile paper holdings and fill prices before buying")
        owned[key[1]] += qty
        invested += qty * prices[key]
        if key[0] == BUY_HOLD:
            manual += qty * prices[key]
    actual = {p["symbol"]: D(p["qty"]) for p in positions}
    if owned != actual:
        raise ValueError("Reconcile broker positions with the Worker ledger before buying")
    funds = shared_budget(account, reserve, invested)
    sizing = strategy_sizing(funds, D(0), BUY_HOLD, manual, {})
    price = ask.quantize(CENT, rounding=ROUND_UP)
    if not funds["minimum_order"] <= price <= sizing["budget"]:
        raise ValueError("One share exceeds the available budget or falls below the minimum "
                         f"(available ${sizing['budget']:.2f}, cash reserve {reserve}%)")
    return price


class OrderRejected(ValueError):
    """Alpaca explicitly rejected the request."""


class OrderUnconfirmed(ValueError):
    """Submission may have reached Alpaca and needs reconciliation."""


class SharesUnavailable(OrderRejected):
    """Alpaca rejected a sell because another order used the shares."""


def consistent_fill(row, order):
    """Never retire an order on a response that loses confirmed shares."""
    try:
        if not isinstance(order, dict) or not isinstance(order.get("status"), str) or not order["status"]:
            return False
        if any(order.get(field, row[key]) != row[key] for field, key in (
            ("client_order_id", "cid"), ("symbol", "symbol"), ("side", "side")
        )):
            return False
        qty = D(str(order["filled_qty"]))
        avg = D(str(order["filled_avg_price"] or "0"))
        return (
            qty.is_finite() and avg.is_finite()
            and qty >= D(row["qty"]) and qty >= 0 and avg >= 0
            and (qty > 0) == (avg > 0)
            and (qty > 0 or order["status"] not in {"filled", "partially_filled"})
        )
    except (KeyError, ArithmeticError, TypeError, ValueError):
        return False


class Broker(Alpaca):
    def recent_orders(self, pending):
        """One reconciliation read for a batch. Missing IDs still require direct lookup."""
        if len(pending) < 2:
            return {}
        try:
            orders = self.get("/orders?status=all&limit=500&direction=desc")
        except ProviderRequestError as error:
            if not error.retryable and error.status != 404:
                raise
            # Individual lookups can still confirm cancellations and unrelated exits.
            return {}
        if not isinstance(orders, list):
            return {}
        known = {}
        for item in orders:
            if not isinstance(item, dict):
                return {}
            cid = item.get("client_order_id")
            if not isinstance(cid, str) or cid not in pending:
                continue
            row = pending[cid]
            if (cid in known or not item.get("id") or item.get("symbol") != row["symbol"]
                    or item.get("side") != row["side"] or not consistent_fill(row, item)):
                known[cid] = None  # Require an independent client-ID lookup.
            else:
                known[cid] = item
        return known

    def get(self, path):
        return request_json(BASE + path, self.headers)

    def cancel(self, order_id):
        machine.require_paper()
        request = urllib.request.Request(
            BASE + "/orders/" + order_id, headers=self.headers, method="DELETE"
        )
        try:
            with urllib.request.build_opener(_RejectRedirects()).open(request, timeout=15):
                pass
        except urllib.error.HTTPError as error:
            status = error.code
            error.close()
            if status != 422:  # A fill can race a cancellation. Reconcile on the next poll.
                raise ProviderRequestError.http(status) from None
        except (OSError, HTTPException):
            raise ProviderRequestError(
                "Alpaca did not confirm the cancellation request.", retryable=True
            ) from None

    def order(self, body):
        machine.require_paper()
        request = urllib.request.Request(
            BASE + "/orders",
            json.dumps(body).encode(),
            {**self.headers, "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.build_opener(_RejectRedirects()).open(
                request, timeout=15
            ) as response:
                order = json.load(response)
        except urllib.error.HTTPError as error:
            with error:
                status = error.code
                try:
                    detail = error.read(4096).lower()
                except (OSError, HTTPException):
                    raise OrderUnconfirmed(f"Alpaca returned an incomplete HTTP {status} response.") from None
            order_id_mentioned = b"client_order_id" in detail or b"client order id" in detail
            duplicate = order_id_mentioned and any(
                word in detail for word in (b"unique", b"duplicate", b"already")
            )
            if duplicate or status not in (400, 401, 403, 422):
                raise OrderUnconfirmed(f"Alpaca returned HTTP {status} without confirming this order.") from None
            if body["side"] == "sell" and any(
                text in detail for text in (b"insufficient qty", b"insufficient quantity")
            ):
                raise SharesUnavailable("Shares unavailable for sale") from None
            if b"buying power" in detail:
                reason = "Insufficient buying power"
            elif status == 401:
                reason = "Check the Alpaca paper credentials"
            elif b"wash trade" in detail:
                reason = "Order conflicts with another open order"
            else:
                reason = "Alpaca declined the request"
            raise OrderRejected(f"{reason} (HTTP {status}).") from None
        except TimeoutError:
            raise OrderUnconfirmed("The order request timed out.") from None
        except (OSError, HTTPException, json.JSONDecodeError, UnicodeDecodeError):
            raise OrderUnconfirmed("Alpaca did not return a readable order confirmation.") from None
        if not isinstance(order, dict) or order.get("client_order_id") != body["client_order_id"]:
            raise OrderUnconfirmed("Alpaca did not confirm the client order ID.")
        if order.get("status") == "rejected":
            raise OrderRejected("Alpaca returned a rejected order.")
        if not order.get("id") or not order.get("status"):
            raise OrderUnconfirmed("Alpaca returned incomplete order details.")
        return order


def scheduled_market(now):
    day = now.astimezone(NY).date()
    calendar = sessions("XNYS", day.isoformat(), (day + timedelta(days=14)).isoformat())
    current_close = next((close for opens, close in calendar.values() if opens <= now < close), None)
    next_open = next((opens for opens, _ in calendar.values() if opens > now), None)
    return {
        "is_open": current_close is not None,
        "next_close": current_close.isoformat() if current_close else None,
        "next_open": next_open.isoformat() if next_open else None,
    }


class PaperBasket:
    def __init__(self, store, broker=Broker):
        self.store, self.broker = store, broker
        self.lock, self.stop = Lock(), Event()
        self.thread = None
        self.trace = CheckTrace()
        self.next_check = None
        self.heartbeat = None
        self.message = "Stopped"
        self.reserve = DEFAULT_RESERVE
        self.research_pairs = ()
        self.research_only = False
        self.tracked_symbols = SYMBOLS
        self.weekly = Weekly(store.root)
        self.trial_seed = None
        self.insiders = insider.InsiderPlans(store.root)
        self.pair_status = {}
        self.entry_gate = {"state": "starting"}
        self.market = None
        self.events = deque(maxlen=90)
        self.cache = {}
        self.account_summary = None
        self.account_id = None
        with store.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS paper_basket_orders (
                cid TEXT PRIMARY KEY, account TEXT, strategy TEXT, symbol TEXT, day TEXT,
                side TEXT, status TEXT, qty TEXT, avg TEXT, distance REAL, reason TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS paper_budget (
                id INTEGER PRIMARY KEY CHECK(id=1), reserve INTEGER NOT NULL CHECK(reserve BETWEEN 10 AND 90),
                manual_revision INTEGER NOT NULL)""")
            db.execute("INSERT OR IGNORE INTO paper_budget VALUES (1, ?, 0)", (DEFAULT_RESERVE,))
            db.execute("""CREATE TABLE IF NOT EXISTS paper_basket_trails
                (cid TEXT PRIMARY KEY, stop REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS paper_external_sales
                (account TEXT, broker_id TEXT, symbol TEXT, day TEXT,
                 PRIMARY KEY(account,broker_id))""")

            db.execute("""CREATE TABLE IF NOT EXISTS worker_journal (
                id INTEGER PRIMARY KEY, time TEXT NOT NULL, kind TEXT NOT NULL, strategy TEXT,
                symbol TEXT, message TEXT NOT NULL, context TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS journal_time ON worker_journal(time)")
            db.execute("CREATE INDEX IF NOT EXISTS journal_kind ON worker_journal(kind,id)")
            db.execute("""CREATE INDEX IF NOT EXISTS journal_intent_order ON
                       worker_journal(json_extract(context,'$.order_id')) WHERE kind='intent'""")
            db.execute("""CREATE INDEX IF NOT EXISTS journal_decision_symbol ON
                       worker_journal(symbol,id) WHERE kind='decision'""")
            db.execute("""CREATE INDEX IF NOT EXISTS journal_bid_history ON
                       worker_journal(symbol,time) WHERE kind='decision'
                       AND json_extract(context,'$.quote.bp')>0""")
            db.execute("""CREATE INDEX IF NOT EXISTS journal_broker_order ON
                       worker_journal(json_extract(context,'$.order_id'),id) WHERE kind='broker'""")
            db.execute("""CREATE INDEX IF NOT EXISTS journal_order_issues ON
                       worker_journal(json_extract(context,'$.order_id'),id)
                       WHERE kind IN ('order_rejected','order_unconfirmed')""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS journal_signal_key ON
                       worker_journal(json_extract(context,'$.key')) WHERE kind='signal'""")
            initialize(db)
            for row in reversed(
                db.execute(
                    "SELECT time,message FROM worker_journal WHERE kind='worker' ORDER BY id DESC LIMIT 90"
                ).fetchall()
            ):
                self.events.appendleft(dict(row))

    def journal(self, kind, message, strategy=None, symbol=None, db=None, **context):
        site = journal_site()
        if site:
            context.setdefault("site", site)
        if self.account_id is not None:
            context.setdefault("account", self.account_id)
        values = (
            datetime.now(timezone.utc).isoformat(),
            kind,
            strategy,
            symbol,
            message,
            json.dumps(context),
        )
        verb = "INSERT OR IGNORE" if kind == "signal" else "INSERT"
        sql = f"{verb} INTO worker_journal(time,kind,strategy,symbol,message,context) VALUES(?,?,?,?,?,?)"
        if db is None:
            with self.store.connect() as connection:
                connection.execute(sql, values)
        else:
            db.execute(sql, values)

    def journal_day(self, day):
        with self.store.connect() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM worker_journal WHERE time>=? AND time<? ORDER BY id", day_bounds(day)
                )
            ]

    def alerts(self, after=None):
        direction = "DESC" if after is None else "ASC"
        with self.store.connect() as db:
            rows = db.execute(f"""
                SELECT j.id,j.time,j.kind,j.symbol,j.strategy,j.message,j.context,
                       o.reason AS order_reason,o.side AS order_side
                FROM worker_journal j
                LEFT JOIN paper_basket_orders o ON o.cid=json_extract(j.context,'$.order_id')
                WHERE j.id > ? AND (
                    j.kind IN ('signal','submitted','order_rejected','order_unconfirmed') OR (
                        j.kind='broker' AND (j.message IN ('canceled','expired','rejected') OR
                            CAST(COALESCE(json_extract(j.context,'$.fill_delta'),
                            CASE WHEN j.message IN ('filled','partially_filled') THEN
                                json_extract(j.context,'$.filled_qty') END, 0) AS REAL)>0
                    ))
                )
                ORDER BY j.id {direction} LIMIT 50
                """, (after or 0,)).fetchall()
        alerts = []
        for row in reversed(rows) if after is None else rows:
            context = json.loads(row["context"])
            stage = row["kind"]
            reason = row["order_reason"] or row["message"]
            if stage == "broker":
                if row["message"] in {"canceled", "expired", "rejected"}:
                    stage = "order_" + row["message"]
                    reason = f"Alpaca marked the order {row['message']}."
                else:
                    stage = "filled" if row["message"] == "filled" else "partial_fill"
            elif stage in {"order_rejected", "order_unconfirmed"}:
                reason = row["message"]
            alerts.append({
                "id": row["id"], "time": context.get("executed_at") or row["time"], "stage": stage,
                "symbol": row["symbol"], "strategy": row["strategy"], "side": context.get("side") or row["order_side"],
                "reason": reason, "quantity": context.get("filled_qty"),
                "price": context.get("average_fill"),
            })
        return alerts

    def note(self, message, *, site=None):
        self.journal("worker", message, **({"site": site} if site else {}))
        with self.lock:
            self.events.appendleft(
                {"time": datetime.now(timezone.utc).isoformat(), "message": message}
            )

    def stop_warnings(self):
        warnings = []
        now = datetime.now(timezone.utc)
        local = now.astimezone(NY)
        hours = schedule("XNYS", local.year).get(local.date().isoformat())
        if hours and hours[0] <= now < hours[1]:
            warnings.append("The US regular trading session is still open.")
        with self.store.connect() as db:
            outstanding = db.execute("""SELECT COUNT(*) FROM paper_basket_orders WHERE status NOT IN
                                ('filled','canceled','expired','rejected')""").fetchone()[0]
        if outstanding:
            warnings.append(f"{outstanding} local order(s) await final broker confirmation.")
        try:
            broker = self.broker()
            if broker.get("/orders?status=open&limit=1"):
                warnings.append("Alpaca has open paper orders.")
            if broker.get("/positions"):
                warnings.append(
                    "The paper account holds positions. Automated exits need the worker running."
                )
        except Exception:
            warnings.append("Could not verify paper orders and positions with Alpaca.")
        return warnings

    def entry_plan(self):
        preset = () if self.research_only else STRATEGIES
        defaults = tuple((strategy, symbol) for strategy in preset for symbol in SYMBOLS)
        staged = tuple(p for p in self.research_pairs if p[0] in PAPER_STRATEGIES)
        combinations = tuple(dict.fromkeys((*defaults, *staged)))
        if not self.research_only:
            if self.weekly.enabled:
                preset += tuple(self.weekly.names)
                combinations += tuple((s,t) for s,tickers in self.weekly.plan.get("picks",{}).items()
                                      for t in tickers)
            if self.insiders.enabled:
                preset += tuple(INSIDERS)
                combinations += tuple(self.insiders.picks)
        return preset, combinations

    def set_entry_gate(self, state, detail=None):
        with self.lock:
            self.entry_gate = {"state": state, "detail": detail}

    def strategy_usage(self):
        with self.lock:
            running = bool(self.thread and self.thread.is_alive() and not self.stop.is_set())
            assigned = set(self.entry_plan()[1]) if running else set()
            account = self.account_id
        with self.store.connect() as db:
            if account is None:
                latest = db.execute("SELECT account FROM paper_basket_orders ORDER BY rowid DESC LIMIT 1").fetchone()
                account = latest[0] if latest else None
            quantities = defaultdict(D)
            for strategy, symbol, side, qty in db.execute(
                "SELECT strategy,symbol,side,qty FROM paper_basket_orders WHERE account=?", (account,),
            ):
                quantities[strategy, symbol] += D(qty) * (1 if side == "buy" else -1)
        used = assigned | {pair for pair, quantity in quantities.items() if quantity > 0}
        counts = defaultdict(int)
        for strategy, _ in used:
            counts[strategy] += 1
        return dict(counts)

    def view(self):
        with self.store.connect() as db:
            db.execute("BEGIN")
            latest = db.execute(
                "SELECT account FROM paper_basket_orders ORDER BY rowid DESC LIMIT 1"
            ).fetchone()
            account = self.account_id or (latest[0] if latest else None)
            past = {
                r[0]
                for r in db.execute(
                    "SELECT DISTINCT strategy FROM paper_basket_orders WHERE account=?", (account,)
                )
            }
            visible = STRATEGIES + tuple(s for s in INSIDERS if self.insiders.enabled or s in past) + tuple(
                s for s in WEEKLY if (self.weekly.enabled and s in self.weekly.names) or s in past
            ) + tuple(
                s for s in (*EXIT_ONLY, *RETIRED_INTRADAY, BUY_HOLD) if s in past
                or any(pair[0] == s for pair in self.research_pairs)
            )
            ledger_symbols = (r[0] for r in db.execute(
                "SELECT DISTINCT symbol FROM paper_basket_orders WHERE account=? AND CAST(qty AS REAL)>0",
                (account,),
            ))
            symbols = tuple(dict.fromkeys((*self.tracked_symbols, *ledger_symbols)))
            results, sell_profits = performance(db, account, visible, symbols)
            # Unary + removes TEXT affinity so SQLite can use the order-id
            # expression indexes for these correlated journal lookups.
            orders = [
                dict(r)
                for r in db.execute(
                    """
                    SELECT o.cid,o.strategy,o.symbol,o.day,o.side,o.status,o.qty,o.avg,o.reason,
                      (SELECT j.message FROM worker_journal j
                       WHERE json_extract(j.context,'$.order_id')=+o.cid
                         AND j.kind IN ('order_rejected','order_unconfirmed')
                         AND ((o.status='intent' AND j.kind='order_unconfirmed')
                              OR (o.status='rejected' AND j.kind='order_rejected'))
                       ORDER BY j.id DESC LIMIT 1) AS issue,
                      (SELECT json_extract(j.context,'$.evidence') FROM worker_journal j
                       WHERE j.kind='intent' AND json_extract(j.context,'$.order_id')=+o.cid
                       LIMIT 1) AS evidence,
                      (SELECT json_extract(j.context,'$.executed_at') FROM worker_journal j
                       WHERE j.kind='broker' AND json_extract(j.context,'$.order_id')=+o.cid
                         AND json_extract(j.context,'$.executed_at') IS NOT NULL
                       ORDER BY j.id DESC LIMIT 1) AS executed_at,
                      (SELECT j.time FROM worker_journal j
                       WHERE j.kind='broker' AND json_extract(j.context,'$.order_id')=+o.cid
                         AND CAST(json_extract(j.context,'$.filled_qty') AS REAL)>0
                       ORDER BY j.id DESC LIMIT 1) AS observed_at
                    FROM paper_basket_orders o WHERE o.account=? ORDER BY o.rowid DESC LIMIT 20
                    """,
                    (account,),
                )
            ]
            closed_profits = []
            for order in orders:
                if order["evidence"]:
                    order["evidence"] = json.loads(order["evidence"])
                profit = sell_profits.get(order["cid"]) if order["status"] in DONE else None
                order["realized_pnl"] = float(profit) if profit is not None else None
                if profit is not None:
                    closed_profits.append(profit)
        with self.lock:
            _, entry_pairs = self.entry_plan()
            return {
                "running": bool(self.thread and self.thread.is_alive()),
                "stopping": self.stop.is_set(),
                "entry_gate": self.entry_gate,
                "market": self.market,
                "scheduled_market": scheduled_market(datetime.now(timezone.utc)),
                "entry_pairs": entry_pairs,
                "default_symbols": SYMBOLS,
                "default_strategies": STRATEGIES,
                "weekly": self.weekly.view(self.research_only),
                "insiders": self.insiders.view(),
                "monthly_strategy": {"id": range_leaders.ID, "enabled": False,
                                     "symbols": [], "scan_day": None},
                "message": self.message,
                "events": list(self.events),
                "pairs": list(self.pair_status.values()),
                "heartbeat": self.heartbeat,
                "reserve": self.reserve,
                "research_pairs": self.research_pairs,
                "research_only": self.research_only,
                "account": self.account_summary,
                "budget_rules": {
                    "capital_limit": CAPITAL_USD,
                    "strategy_limits": {s: float(n) for s, n in STRATEGY_LIMITS.items()},
                    "slot_limits": {s: float(slot_limit(s, self.weekly.plan.get("picks", {})))
                                    for s in STRATEGY_LIMITS},
                    "exit_only": EXIT_ONLY,
                    "default_reserve": DEFAULT_RESERVE,
                    "minimum_fraction": 0,
                    "minimum_order": float(MIN_ORDER_USD),
                    "maximum_fraction": float(MAX_ORDER_FRACTION),
                    "ticker_fraction": float(TICKER_CAP_FRACTION),
                },
                "orders": orders,
                "recent_realized_pnl": float(sum(closed_profits)) if closed_profits else None,
                "performance": results,
            }

    def command(self, body):
        with self.lock:
            if body["action"] == "stop":
                self.stop.set()
                return
            if body["action"] != "start" or self.thread and self.thread.is_alive():
                raise PublicError("A paper session is already running or the action is invalid")
            machine.require_paper()
            reserve = int(body.get("reserve", DEFAULT_RESERVE))
            if not DEFAULT_RESERVE <= reserve <= 90:
                raise PublicError("Choose a cash reserve between 10% and 90%")
            if body.get("day_strategies"):
                raise ValueError("Intraday strategies have been retired from the worker")
            pairs = self.accept_research_pairs(body.get("research_pairs", []))
            only = body.get("research_only", False)
            if not isinstance(only, bool) or (only and not pairs):
                raise ValueError("Select staged entries for a research-only paper session")
            with self.store.connect() as db:
                db.execute("UPDATE paper_budget SET reserve=? WHERE id=1", (reserve,))
            self.research_pairs = pairs
            self.research_only = only
            self.cache.clear()
            self.pair_status.clear()
            self.reserve = reserve
            self.heartbeat = None
            self.market = None
            self.account_summary = None
            self.account_id = None
            self.trial_seed = None
            self.trace = CheckTrace()
            self.entry_gate = {"state": "starting"}
            self.stop.clear()
            self.message = "Connecting to Alpaca paper"
            self.thread = Thread(target=self.run, daemon=True)
            self.thread.start()

    @staticmethod
    def accept_research_pairs(items):
        if not isinstance(items, list) or len(items) > 12:
            raise ValueError("Choose at most 12 research paper entries")
        pairs = []
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("Invalid research paper entry")
            strategy, symbol = item["strategy"], item["symbol"]
            if strategy not in PAPER_STRATEGIES or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", symbol):
                raise ValueError("Invalid research paper strategy or ticker")
            if (strategy, symbol) not in pairs:
                pairs.append((strategy, symbol))
        return tuple(pairs)

    def run(self):
        last_report = None

        def capture_report(force=False):
            nonlocal last_report
            if self.account_id is None:
                return
            stamp = datetime.now(timezone.utc)
            day = local_day(stamp)
            if not force and last_report and last_report[0] == day and stamp - last_report[1] < timedelta(minutes=5):
                return
            try:
                if last_report and last_report[0] != day:
                    save_report(self.store, self.account_id, last_report[0])
                save_report(self.store, self.account_id, day)
            except (ValueError, ArithmeticError, sqlite3.Error) as error:
                self.note(f"Daily report could not be saved: {error}")
            last_report = (day, stamp)

        try:
            machine.require_paper()
            broker = self.broker()
            staged_symbols = sorted({ticker for _, ticker in self.research_pairs})
            while not self.stop.is_set():
                started = monotonic()
                delay = POLL_SECONDS
                try:
                    for symbol in staged_symbols:
                        try:
                            asset = broker.get("/assets/" + symbol)
                        except ProviderRequestError as error:
                            if error.status == 404:
                                raise PublicError(f"{symbol} is unavailable for trading on Alpaca Paper") from None
                            raise
                        if asset.get("status") != "active" or asset.get("tradable") is not True:
                            raise PublicError(f"{symbol} is unavailable for trading on Alpaca Paper")
                    staged_symbols = []
                    self.message = self.cycle(broker)
                except ProviderRequestError as error:
                    if not error.retryable:
                        raise
                    self.message = f"Alpaca check interrupted. Retrying in {POLL_SECONDS} seconds. {error}"
                    self.set_entry_gate("retrying", self.message)
                    self.note(self.message)
                else:
                    self.note(self.message, site=self.trace.outcome)
                    self.heartbeat = datetime.now(timezone.utc).isoformat()
                    capture_report()
                    delay = weekly_execution.next_wait(
                        datetime.now(timezone.utc), monotonic()-started,
                        self.weekly.enabled and not self.research_only, POLL_SECONDS
                    )
                self.next_check = monotonic() + delay
                stopping = self.stop.wait(delay)
                self.next_check = None
                if stopping:
                    break
        except Exception as error:
            detail = public_error(error)
            self.message = f"Monitoring stopped: {detail}"
            self.set_entry_gate("error", detail)
            self.note(self.message)
        else:
            self.message = "Stopped"
            self.set_entry_gate("stopped")
        finally:
            self.next_check = None
            capture_report(force=True)

    def ledger(self, broker, account, *, order_id=None):
        with self.store.connect() as db:
            rows = [
                dict(r)
                for r in db.execute(
                    """SELECT * FROM paper_basket_orders
                       WHERE account=? AND (? IS NULL OR cid=?) ORDER BY rowid""",
                    (account, order_id, order_id),
                )
            ]
            lookup = {}
            if isinstance(broker, Broker):
                lookup = broker.recent_orders({
                    r["cid"]: r for r in rows if r["status"] not in DONE | {"prepared"}
                })
            for r in rows:
                if r["status"] in DONE:
                    continue
                if r["status"] == "prepared":
                    retired = db.execute(
                        "UPDATE paper_basket_orders SET status='canceled',reason=? WHERE cid=? AND status='prepared'",
                        (UNSENT, r["cid"]),
                    ).rowcount
                    if retired:
                        r["status"] = "canceled"
                        r["reason"] = UNSENT
                        self.journal(
                            "broker",
                            UNSENT,
                            r["strategy"],
                            r["symbol"],
                            db=db,
                            order_id=r["cid"],
                            filled_qty="0",
                        )
                        continue
                try:
                    order = lookup.get(r["cid"]) or broker.get(
                        "/orders:by_client_order_id?client_order_id=" + r["cid"]
                    )
                except ProviderRequestError as error:
                    if error.status == 404 or error.retryable:
                        # An unacknowledged submit may still arrive. Retain the intent for lookup.
                        r["unconfirmed"] = True
                        continue
                    raise
                if not consistent_fill(r, order):
                    # Preserve the last confirmed state, including partially sold lots.
                    # The normal unconfirmed gate holds purchases until a later read.
                    r["unconfirmed"] = True
                    self.journal("worker", "Conflicting fill · retaining confirmed shares",
                                 r["strategy"], r["symbol"], db=db, order_id=r["cid"])
                    continue
                r["broker_id"] = order.get("id")
                previous = (r["status"], r["qty"], r["avg"])
                r.update(
                    status=order["status"],
                    qty=str(order["filled_qty"]),
                    avg=str(order["filled_avg_price"] or "0"),
                )
                current = (r["status"], r["qty"], r["avg"])
                if r["strategy"] in WEEKLY and r["side"] == "buy" and r["status"] not in DONE:
                    r["weekly_claim"] = weekly_execution.weekly_claim(db, account, r, order)
                if previous != current:
                    changed = db.execute(
                        """UPDATE paper_basket_orders SET status=?,qty=?,avg=?
                           WHERE cid=? AND status IS ? AND qty IS ? AND avg IS ?""",
                        (*current, r["cid"], *previous),
                    ).rowcount
                    if not changed:
                        persisted = db.execute(
                            "SELECT status,qty,avg FROM paper_basket_orders WHERE cid=?", (r["cid"],)
                        ).fetchone()
                        r.update(dict(persisted))
                        r.pop("weekly_claim", None)
                        continue
                    self.journal(
                        "broker",
                        r["status"],
                        r["strategy"],
                        r["symbol"],
                        db=db,
                        order_id=r["cid"],
                        side=r["side"],
                        filled_qty=r["qty"],
                        fill_delta=str(max(D(0), D(r["qty"]) - D(previous[1]))),
                        average_fill=r["avg"],
                        executed_at=order.get("filled_at"),
                    )
        return rows

    def retire_unsent(self, cid):
        with self.store.connect() as db:
            db.execute(
                "UPDATE paper_basket_orders SET status='canceled',reason=? WHERE cid=? AND status='intent'",
                (UNSENT, cid),
            )

    def send_order(self, broker, cid, strategy, symbol, side, reason, amount):
        try:
            broker.order({
                "symbol": symbol,
                "side": side,
                "type": "limit" if "limit_price" in amount else "market",
                "time_in_force": "day",
                "client_order_id": cid,
                **({"position_intent": "sell_to_close"} if side == "sell" else {}),
                **amount,
            })
        except OrderRejected as error:
            with self.store.connect() as db:
                db.execute(
                    "UPDATE paper_basket_orders SET status='rejected',reason=? WHERE cid=?",
                    ("Shares unavailable" if isinstance(error, SharesUnavailable) else reason, cid),
                )
                self.journal("order_rejected", str(error), strategy, symbol, db=db, order_id=cid, side=side)
            raise
        except OrderUnconfirmed as error:
            self.journal("order_unconfirmed", str(error), strategy, symbol, order_id=cid, side=side)
            raise
        self.journal("submitted", reason, strategy, symbol, side=side, order_id=cid)

    def one_share(self, symbol, reference, *, submit=False):
        """Submit one explicit paper share, or reconcile the same persisted request."""
        if submit:
            machine.require_paper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", symbol):
            raise ValueError("Enter a US stock ticker")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", reference):
            raise ValueError("Use 1–60 letters, digits, underscores or hyphens for the request ID")
        broker = self.broker()
        account = broker.get("/account")
        self.account_id = account["id"]
        identity = f"{self.account_id}/one-share/{symbol}/{reference}"
        cid = "ql-" + hashlib.sha256(identity.encode()).hexdigest()[:32]
        with self.store.connect() as db:
            existing = db.execute(
                "SELECT 1 FROM paper_basket_orders WHERE cid=? AND account=?", (cid, self.account_id)
            ).fetchone()
        if existing is None:
            if not submit:
                raise ValueError("No matching one-share paper order in this workspace")
            if account.get("trading_blocked") or account.get("account_blocked"):
                raise PublicError("Alpaca paper account is blocked")
            asset = broker.get("/assets/" + symbol)
            if asset.get("class") != "us_equity" or asset.get("status") != "active" or not asset.get("tradable"):
                raise ValueError(f"{symbol} is unavailable as a US stock on Alpaca Paper")
            clock_start = monotonic()
            clock = broker.get("/clock")
            if not clock.get("is_open"):
                raise ValueError("One-share paper orders require an open US regular session")
            if self.symbol_position(broker, symbol):
                raise ValueError(f"{symbol} already has a position or open order on Alpaca Paper")
            if broker.get("/orders?status=open&limit=1") != []:
                raise ValueError("Wait for open paper orders to settle before buying one share")
            positions = broker.get("/positions")
            if not isinstance(positions, list):
                raise ValueError("Broker positions are unavailable. Retry after reconciliation.")
            # The first account read identifies the request. Refresh cash after looking
            # up positions so a fill during those calls cannot leave a stale balance.
            account = broker.get("/account")
            if account["id"] != self.account_id or account.get("trading_blocked") or account.get("account_blocked"):
                raise ValueError("Paper account changed or became blocked. Recheck the account.")
            now = instant(clock["timestamp"]).astimezone(NY)
            session = now.date().isoformat()
            opening, closing = schedule("XNYS", now.year)[session]
            response = broker.quotes([symbol])
            quotes = response.get("quotes") if isinstance(response, dict) else None
            raw = quotes.get(symbol) if isinstance(quotes, dict) else None
            _, ask, _, expires = quote_values(raw, now, clock_start)
            deadline = min(
                expires, submission_deadline(BUY_HOLD, "buy", opening, closing, now, clock_start)
            )
            reason = "Requested one-share paper buy"
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                rows = db.execute(
                    "SELECT * FROM paper_basket_orders WHERE account=? ORDER BY rowid",
                    (self.account_id,),
                ).fetchall()
                prior = [r for r in rows if r["symbol"] == symbol]
                if any(row["cid"] == cid for row in prior):
                    return {"client_order_id": cid, "symbol": symbol, "status": "already_recorded"}
                shares = sum((D(row["qty"]) * (1 if row["side"] == "buy" else -1) for row in prior), D(0))
                if shares or any(row["status"] not in DONE for row in prior):
                    raise ValueError(f"{symbol} already has a position or pending order in the Worker ledger")
                reserve = max(self.reserve, db.execute("SELECT reserve FROM paper_budget WHERE id=1").fetchone()[0])
                price = manual_buy_limit(account, reserve, rows, positions, ask)
                amount = {"qty": "1", "limit_price": str(price)}
                db.execute("UPDATE paper_budget SET manual_revision=manual_revision+1 WHERE id=1")
                # Persist the client ID before calling Alpaca. A restart can only look up this intent.
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (cid, self.account_id, BUY_HOLD, symbol, session, "buy", "intent", "0", "0", 0, reason),
                )
                self.journal("intent", reason, BUY_HOLD, symbol, db=db, order_id=cid, side="buy",
                             reserve_pct=reserve, **amount)
            if monotonic() >= deadline:
                self.retire_unsent(cid)
                return {"client_order_id": cid, "symbol": symbol, "status": "canceled", "detail": UNSENT}
            try:
                self.send_order(broker, cid, BUY_HOLD, symbol, "buy", reason, amount)
            except OrderRejected as error:
                return {"client_order_id": cid, "symbol": symbol, "status": "rejected", "detail": str(error)}
            except OrderUnconfirmed as error:
                return {"client_order_id": cid, "symbol": symbol, "status": "awaiting_confirmation", "detail": str(error)}
            return {"client_order_id": cid, "symbol": symbol, "status": "submitted"}

        order, = self.ledger(broker, self.account_id, order_id=cid)
        position = self.symbol_position(broker, symbol)
        with self.store.connect() as db:
            ledger_rows = db.execute(
                "SELECT side,qty FROM paper_basket_orders WHERE account=? AND symbol=?",
                (self.account_id, symbol),
            )
            ledger_position = sum(
                (D(row["qty"]) * (1 if row["side"] == "buy" else -1) for row in ledger_rows), D(0)
            )
            fills = db.execute(
                """SELECT COUNT(*) FROM worker_journal
                   WHERE kind='broker' AND json_extract(context,'$.order_id')=?
                     AND CAST(json_extract(context,'$.fill_delta') AS REAL)>0""",
                (cid,),
            ).fetchone()[0]
        return {
            "client_order_id": cid,
            "symbol": symbol,
            "status": "awaiting_confirmation" if order.get("unconfirmed") else order["status"],
            "filled_qty": order["qty"],
            "filled_avg_price": order["avg"],
            "fill_records": fills,
            "ledger_position_qty": str(ledger_position),
            "broker_position_qty": str(position),
            "position_reconciled": order["status"] in DONE and ledger_position == position,
        }

    @staticmethod
    def symbol_position(broker, symbol):
        try:
            return D(broker.get("/positions/" + symbol)["qty"])
        except ProviderRequestError as error:
            if error.status == 404:
                return D(0)
            raise

    def request_cancel(self, broker, order):
        try:
            broker.cancel(order["broker_id"])
        except ProviderRequestError as error:
            if error.status != 404 and not error.retryable:
                raise
            self.note(f"Cancellation unconfirmed for {order['symbol']} ({order['cid']}), checking again")
            return False
        return True

    def history(self, broker, day, frame, bucket, now, *, required_daily=(), expected_sessions=()):
        def complete(symbol, series):
            if symbol not in required_daily:
                return True
            return [bar.session for bar in series[-len(expected_sessions):]] == expected_sessions

        key = (day, frame, bucket, self.tracked_symbols)
        cached = {s: rows for s, rows in self.cache.get(key, {}).items() if complete(s, rows)}
        missing = [s for s in self.tracked_symbols if s not in cached]
        if not missing:
            return cached
        start = now.date() - timedelta(days=120 if frame == "1Day" else 10)
        try:
            bars = broker.history(missing, start.isoformat(), day, frame, "iex", cutoff=now)
        except ProviderRequestError as error:
            if not error.retryable:
                raise
            self.note(f"Historical data unavailable, retrying: {error}")
            return cached
        result = dict(cached)
        for symbol in missing:
            series = sorted(
                (b for b in bars if b.symbol == symbol and (frame != "1Day" or b.session < day)),
                key=lambda b: b.time,
            )
            # A gap anywhere in the signal window invalidates this ticker only.
            if complete(symbol, series):
                result[symbol] = series
        self.cache = {k: v for k, v in self.cache.items() if k[0] == day and k[1] != frame}
        self.cache[key] = result
        return result

    def import_external_sales(self, broker, account, symbol, missing, rows, quantities):
        """Import only terminal external sells that exactly explain the share deficit."""
        history = broker.get(f"/orders?status=closed&symbols={symbol}&limit=500")
        local = [
            r
            for r in rows
            if r["symbol"] == symbol and D(r["qty"]) > 0 and not r["cid"].startswith("external-")
        ]
        if not local or len(history) >= 500:
            return False
        known = {r["cid"] for r in rows}
        anchor = next(
            (o.get("filled_at") for o in history if o.get("client_order_id") == local[-1]["cid"]),
            None,
        )
        if not anchor:
            return False
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            seen = {
                r[0]
                for r in db.execute(
                    "SELECT broker_id FROM paper_external_sales WHERE account=? AND symbol=?",
                    (account, symbol),
                )
            }
            sales = []
            for order in history:
                if (
                    order.get("symbol") != symbol
                    or order.get("client_order_id") in known
                    or order["id"] in seen
                ):
                    continue
                qty = D(order.get("filled_qty") or "0")
                if not qty:
                    continue
                stamp = order.get("filled_at") or order.get("updated_at")
                if not stamp:
                    return False
                if instant(stamp) <= instant(anchor):
                    continue
                price = D(order.get("filled_avg_price") or "0")
                if order.get("side") != "sell" or order.get("status") not in DONE or price <= 0:
                    return False
                sales.append((instant(stamp), order["id"], qty, price))
            if sum(q for _, _, q, _ in sales) != missing:
                return False
            # Each strategy holds at most one open lot per ticker. Oldest entry first.
            entry_order = {r["strategy"]: i for i, r in enumerate(local) if r["side"] == "buy"}
            available = {s: quantities[s, symbol] for s in sorted(entry_order, key=entry_order.get)}
            for stamp, broker_id, qty, price in sorted(sales):
                day = stamp.astimezone(NY).date().isoformat()
                db.execute(
                    "INSERT INTO paper_external_sales VALUES(?,?,?,?)",
                    (account, broker_id, symbol, day),
                )
                for strategy in available:
                    take = min(available[strategy], qty)
                    if take <= 0:
                        continue
                    cid = f"external-{account}-{broker_id}-{strategy}"
                    db.execute(
                        "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            cid,
                            account,
                            strategy,
                            symbol,
                            day,
                            "sell",
                            "filled",
                            str(take),
                            str(price),
                            0,
                            "Manual/external sale",
                        ),
                    )
                    self.journal(
                        "broker",
                        "Manual/external sale",
                        strategy,
                        symbol,
                        db=db,
                        order_id=cid,
                        side="sell",
                        filled_qty=str(take),
                        average_fill=str(price),
                        broker_order_id=broker_id,
                        executed_at=stamp.isoformat(),
                    )
                    available[strategy] -= take
                    qty -= take
        return True

    def observation_context(self):
        """A read-only snapshot for the observer thread. No broker or order handles."""
        if (self.stop.is_set() or not self.thread or not self.thread.is_alive()
                or not self.account_id or self.research_only or not self.weekly.enabled):
            return None
        account = self.account_id
        source = self.trial_seed
        seed = source[1] if source and source[0] == account else None
        return account, seed, frozenset(self.weekly.failed), self.weekly.checked, self.weekly.assets.copy()

    def preload_assets(self, broker, names):
        if not names:
            return
        with ThreadPoolExecutor(max_workers=4) as readers:
            jobs = [readers.submit(broker.get, "/assets/" + s) for s in names]
            for name, job in zip(names, jobs):
                try:
                    self.weekly.cache_asset(name, job.result())
                except ProviderRequestError:
                    continue  # Standard on-demand eligibility check still applies.

    def cycle(self, broker):
        # Offline replays supply a simulated broker and never reach Alpaca.
        if isinstance(broker, Broker):
            machine.require_paper()
        self.trace.begin()
        try:
            result = self._check(broker)
        except Exception as error:
            self.trace.finish(public_error(error), failed=True)
            raise
        self.trace.finish(result)
        return result

    def _check(self, broker):
        def wait(state, detail):
            self.trace.outcome = journal_site()
            self.set_entry_gate(state, detail)
            return detail

        self.set_entry_gate("checking", "Checking the paper account and reconciling orders")
        self.note("Reconciling paper account and order fills")
        self.trace.step("account", "Reading Alpaca balance")
        with self.store.connect() as db:
            revision = db.execute("SELECT manual_revision FROM paper_budget WHERE id=1").fetchone()[0]
        acct = broker.get("/account")
        preset, combinations = self.entry_plan()
        entry_pairs = set(combinations)
        active = tuple(dict.fromkeys((*preset, *(s for s, _ in self.research_pairs))))
        account = acct["id"]
        self.account_id = account
        self.trace.detail(f"{self.reserve}% cash reserve")
        self.trace.step("ledger", "Checking recorded orders")
        rows = self.ledger(broker, account)
        pending = [r for r in rows if r["status"] not in DONE]
        self.trace.detail(f"{len(rows)} recorded · {len(pending)} pending")
        held_once = {
            r["symbol"] for r in rows
            if r["strategy"] == BUY_HOLD and r["side"] == "buy" and D(r["qty"]) > 0
        }
        quantities = defaultdict(D)
        buys = {}
        triggered_exits = {}
        for r in rows:
            q = D(r["qty"])
            sign = 1 if r["side"] == "buy" else -1
            key = (r["strategy"], r["symbol"])
            quantities[key] += sign * q
            if sign == 1 and q:
                buys[key] = r
                triggered_exits.pop(key, None)
            elif (
                sign == -1
                and (
                    r["strategy"] in MONITORED_TRAILS
                    or (q > 0 and r["status"] in FAILED and not r["reason"].startswith(insider.PREFIX))
                )
                and not r["cid"].startswith("external-")
            ):
                triggered_exits[key] = r["reason"]
        symbols = tuple(dict.fromkeys((*SYMBOLS, *(t for _, t in self.research_pairs),
                                      *(t for (_, t), qty in quantities.items() if qty > 0))))
        self.tracked_symbols = symbols
        day_holdings = {
            key for key, qty in quantities.items() if key[0] in RETIRED_INTRADAY and qty > 0
        }
        ticker_used = defaultdict(D)
        strategy_used = defaultdict(D)
        for key, qty in quantities.items():
            if qty > 0:
                exposure = qty * D(buys[key]["avg"])
                ticker_used[key[1]] += exposure
                strategy_used[key[0]] += exposure
        funds = shared_budget(acct, self.reserve, sum(ticker_used.values(), D(0)))
        self.account_summary = {
            "readAt": datetime.now(timezone.utc).isoformat(),
            "equity": float(acct["equity"]),
            "cash": float(acct["cash"]),
            **{name: float(value) for name, value in funds.items()},
        }
        exit_holdings = {
            key for key, qty in quantities.items() if qty > 0 and key[0] != BUY_HOLD
        }
        monitor_exits = exit_holdings or any(r["strategy"] in RETIRED_INTRADAY for r in pending)
        # A confirmed sale can only reduce our long exposure. Its unfilled shares
        # still count at cost above. Only verified weekly buys can reserve independently.
        pending_exits = {(r["cid"], r["symbol"]) for r in pending
                         if r["side"] == "sell" and not r.get("unconfirmed")
                         and r["status"] in {"new", "accepted", "pending_new", "partially_filled", "pending_cancel"}}
        pending_entries = [r for r in pending if r["strategy"] in LIMIT_ENTRIES and r["side"] == "buy"]
        clock = None
        if pending_entries:
            clock_start = monotonic()
            clock = broker.get("/clock")
            local = instant(clock["timestamp"]).astimezone(NY)
            for order in pending_entries:
                hours = schedule("XNYS", int(order["day"][:4])).get(order["day"])
                if (order.get("broker_id") and order["status"] != "pending_cancel" and hours
                        and local >= hours[0] + timedelta(minutes=LIMIT_ENTRIES[order["strategy"]])):
                    clock = None  # Recheck the time after a potentially slow cancellation.
                    if not self.request_cancel(broker, order):
                        continue
                    self.journal("worker", "Requested cancellation of expired opening limit",
                                 order["strategy"], order["symbol"], order_id=order["cid"])
        pending_buys = [r for r in pending if r["side"] == "buy"]
        allow_weekly = (bool(pending_buys) and self.weekly.enabled and not self.research_only
                        and all(r.get("weekly_claim") for r in pending_buys))
        unsafe_pending = len(pending_exits) + (len(pending_buys) if allow_weekly else 0) != len(pending)
        if unsafe_pending and not monitor_exits:
            unknown = next((r for r in pending if r.get("unconfirmed")), None)
            detail = (
                f"Unconfirmed {unknown['symbol']} {unknown['side']} · {unknown['cid']} · checking Alpaca before any new orders"
                if unknown else "Waiting for paper order settlement"
            )
            return wait("orders", detail)
        self.trace.step("session", "Checking clock & orders")
        if clock is None:
            clock_start = monotonic()
            clock = broker.get("/clock")
        with self.lock:
            self.market = {k: clock.get(k) for k in ("timestamp", "is_open", "next_open", "next_close")}
        if acct.get("trading_blocked") or acct.get("account_blocked"):
            raise PublicError("Alpaca paper account is blocked")
        open_orders = broker.get("/orders?status=open&limit=500")
        self.trace.detail("Market open" if clock["is_open"] else "Market closed")
        now = instant(clock["timestamp"]).astimezone(NY)
        claims = weekly_execution.reservations(pending_buys, open_orders, now) if allow_weekly else {}
        if claims is None:
            unsafe_pending = True
            claims = {}
        unsafe_pending = unsafe_pending or any(
            not (o.get("side") == "buy" and o.get("client_order_id") in claims)
            and (o.get("side") != "sell" or not o.get("symbol") or
                 ((o.get("client_order_id"), o["symbol"]) not in pending_exits
                  and o.get("position_intent") != "sell_to_close"))
            for o in open_orders
        )
        if claims:
            # Filled cost is already in exposure. Hold the outstanding balance
            # against both caps and spendable cash until the next reconciliation.
            reserved = sum(claims.values(), D(0))
            for r in pending_buys:
                ticker_used[r["symbol"]] += claims[r["cid"]]
                strategy_used[r["strategy"]] += claims[r["cid"]]
            funds["remaining"] = max(D(0), funds["remaining"] - reserved)
            funds["cash_above_reserve"] = max(D(0), funds["cash_above_reserve"] - reserved - CENT*len(claims))
            funds["available"] = min(funds["remaining"], funds["cash_above_reserve"])
            self.account_summary.update(available=float(funds["available"]),
                                        remaining=float(funds["remaining"]), reserved_pending=float(reserved))
        if unsafe_pending and not monitor_exits:
            return wait("orders", "Waiting for existing account orders")
        day = now.date().isoformat()
        shared = self.insiders.enabled and not self.research_only
        # Research-only controls signal generation, never ownership or cash already invested.
        enforce_pool = self.insiders.enabled or any(strategy_used[s] > 0 for s in INSIDERS)
        occupied = {t for (s,t),q in quantities.items() if s in POOL and q>0}
        entry_pairs = {key for key in entry_pairs if key[0] not in INSIDERS}
        holding_joint = any(s == JOINT and q > 0 for (s, _), q in quantities.items())
        if self.weekly.enabled or holding_joint:
            session = day if clock["is_open"] else instant(
                clock["next_open"]
            ).astimezone(NY).date().isoformat()
            previous_issue = self.weekly.issue
            # Use only prior completed sessions. Allow the last SIP close to settle.
            if clock["is_open"] or day == session or now.weekday() >= 5 or now.hour >= 18:
                self.weekly.refresh(broker, now, session, self.weekly.enabled and not self.research_only,
                                    holding_joint)
            if self.weekly.issue and self.weekly.issue != previous_issue:
                self.note(self.weekly.issue)
            if not self.research_only and self.weekly.enabled:
                if clock["is_open"]:
                    self.weekly.begin_session(session)
                elif not pending and not open_orders:
                    self.preload_assets(broker, weekly_execution.warm_names(self.weekly, session, now))
                entry_pairs = set(self.entry_plan()[1])
                weekly_symbols = {t for s, t in entry_pairs if s in WEEKLY}
                if self.weekly.plan.get("entry") == day and clock["is_open"]:
                    symbols = tuple(dict.fromkeys((*symbols, *sorted(weekly_symbols))))
                else:
                    entry_pairs = {key for key in entry_pairs if key[0] not in WEEKLY}
        if shared:
            target_day = day if clock["is_open"] else instant(clock["next_open"]).astimezone(NY).date().isoformat()
            self.insiders.refresh(target_day,now,clock["is_open"],rows,quantities)
            entry_pairs = {key for key in entry_pairs if key[0] not in INSIDERS}
            if clock["is_open"] and self.insiders.plan.get("entry")==day:
                entry_pairs.update(self.insiders.picks)
                symbols = tuple(dict.fromkeys((*symbols, *(t for s,t in self.insiders.picks))))
            replaceable = insider.weakest(self.insiders.plan.get("prices", {}), buys, quantities, target_day, set())
            positions_view = {}
            for (s, t), q in quantities.items():
                if s not in POOL or q <= 0:
                    continue
                entry = buys[s, t]["day"]
                schedule_days = insider.horizon(entry) if s in INSIDERS else []
                positions_view[f"{s}/{t}"] = dict(
                    strategy=s, ticker=t, entry=entry, cost=float(q*D(buys[s,t]["avg"])),
                    exit=schedule_days[-1] if schedule_days else None,
                    sessions_left=sum(d >= target_day for d in schedule_days),
                    replaceable=(s,t) == replaceable,
                )
            self.insiders.state = positions_view
        if not self.research_only:
            self.tracked_symbols = symbols
        buy_recorded = {(r["strategy"], r["symbol"]): r["status"] for r in rows
                        if r["day"] == day and r["side"] == "buy" and r["reason"] != UNSENT}
        if claims:
            # The exception applies only to unrelated weekly purchases. Held
            # positions are evaluated for exits independently of entry_pairs.
            entry_pairs = {key for key in entry_pairs if key[0] in WEEKLY}
        self.trace.step("positions", "Matching broker holdings")
        positions = {p["symbol"]: D(p["qty"]) for p in broker.get("/positions")}
        self.trace.detail(f"{len(positions)} broker positions")
        managed = active + tuple(
            s
            for s in (*PAPER_STRATEGIES, *EXIT_ONLY, *WEEKLY, *INSIDERS, *RETIRED_INTRADAY)
            if s not in active and any(quantities[s, symbol] > 0 for symbol in symbols)
        )
        busy = {r["symbol"] for r in pending} | {o.get("symbol") for o in open_orders}
        if not all(busy) or len(open_orders) >= 500:
            return wait("orders", "Waiting for complete open-order reconciliation")
        blocked = {}
        for symbol in symbols:
            if symbol in busy:
                blocked[symbol] = f"{symbol} waiting for open order confirmation"
                continue
            owned = sum(quantities[s, symbol] for s in managed)
            actual = positions.get(symbol, D(0))
            if actual != owned:
                if 0 <= actual < owned:
                    try:
                        imported = self.import_external_sales(
                            broker, account, symbol, owned - actual, rows, quantities
                        )
                    except ProviderRequestError:
                        raise
                    except ValueError:
                        imported = False
                    if imported:
                        return wait("checking", f"Recorded external sale · {symbol} · {owned - actual} shares")
                blocked[symbol] = (
                    f"{symbol} on hold: broker has {actual} shares, ledger has {owned}. Retrying."
                )
        notices = list(blocked.values()) + [
            f"Unconfirmed {r['symbol']} {r['side']} {r['cid']} · retrying broker lookup"
            for r in pending
            if r.get("unconfirmed")
        ]
        warnings = " · " + " · ".join(notices) if notices else ""
        if not clock["is_open"]:
            residual = any(quantities[s, t] > 0 for s in RETIRED_INTRADAY for t in symbols)
            return wait("closed", (
                "Market closed · day trade still exposed"
                if residual
                else "Market closed · waiting for next regular session"
            ) + warnings)
        opening, closing = schedule("XNYS", now.year)[day]
        minutes = (now - opening).total_seconds() / 60
        remaining = (closing - now).total_seconds() / 60
        for order in pending:
            if self.stop.is_set():
                return wait("stopping", "Stop requested")
            if (
                order["strategy"] in RETIRED_INTRADAY
                and order["side"] == "buy"
                and order.get("broker_id")
                and order["status"] != "pending_cancel"
            ):
                if not self.request_cancel(broker, order):
                    continue
                self.journal(
                    "worker",
                    "Requested cancellation of day entry",
                    order["strategy"],
                    order["symbol"],
                    order_id=order["cid"],
                )
        for key in day_holdings:
            if key[0] == fast_dollar_exit.ID:
                with self.store.connect() as db:
                    first = db.execute(
                        "SELECT COALESCE(json_extract(context,'$.executed_at'),time) "
                        "FROM worker_journal WHERE kind='broker' AND json_extract(context,'$.order_id')=? "
                        "AND CAST(json_extract(context,'$.filled_qty') AS REAL)>0 ORDER BY id LIMIT 1",
                        (buys[key]["cid"],),
                    ).fetchone()
                deadline = instant(first[0]) + fast_dollar_exit.HOLD if first else None
                buys[key]["fast_deadline"] = deadline.isoformat() if deadline else None
                if deadline is None or now >= deadline:
                    triggered_exits.setdefault(
                        key, "Five-minute holding limit" if first else "Entry fill time unavailable"
                    )
        due = {
            (s, t)
            for (s, t), buy in buys.items()
            if s in RETIRED_INTRADAY
            and quantities[s, t] > 0
            and (buy["day"] < day or remaining <= 5 or (s, t) in triggered_exits)
        }
        urgent = {key for key in due if key[1] not in blocked}
        last_session = day in range_leaders.month_ends(day, day)
        for key, buy in buys.items():
            if key[0] in INSIDERS and quantities[key]>0 and key[1] not in blocked:
                last = insider.horizon(buy["day"])[-1]
                if day>last or (day==last and remaining<=5):
                    due.add(key)
                    urgent.add(key)
                    triggered_exits[key]="Scheduled tenth-session insider exit"
            if key[0] in WEEKLY and quantities[key] > 0 and key[1] not in blocked:
                reason = self.weekly.exit(*key, buy["day"], day, remaining)
                if reason:
                    due.add(key)
                    urgent.add(key)
                    triggered_exits[key] = reason
            if key[0] == range_leaders.ID and quantities[key] > 0 and key[1] not in blocked:
                if buy["day"][:7] != day[:7] or (last_session and remaining <= 5):
                    due.add(key)
                    urgent.add(key)
                    triggered_exits[key] = "Scheduled month-end exit"
        # A pending buy ties up cash, but does not encumber reconciled lots in other tickers.
        sell_only = {key for key in exit_holdings if key[1] not in blocked} if unsafe_pending else set()
        if unsafe_pending and not sell_only:
            return wait("orders", "Waiting for open order confirmation" + warnings)
        if urgent or sell_only:
            self.set_entry_gate("exits", "Managing exits first")
        elif (not pending and not open_orders and not self.research_only
              and self.weekly.enabled and self.weekly.plan.get("entry") == day
              and 0 <= minutes < 0.5):
            # Use the first half-minute to refresh before the completed bar is available.
            self.preload_assets(broker, self.weekly.opening_checks(weekly_symbols))
        with self.store.connect() as db:
            manual_today = {
                r[0]
                for r in db.execute(
                    "SELECT symbol FROM paper_external_sales WHERE account=? AND day=?",
                    (account, day),
                )
            }
        if (not urgent and not sell_only and not unsafe_pending and not claims and not self.research_only
                and self.weekly.enabled and self.weekly.plan.get("entry") == day
                and 1 <= minutes < ENTRY_MINUTES
                and (not self.trial_seed or self.trial_seed[0] != account
                     or self.trial_seed[1]["entry"] != day)):
            # Copy once before the first weekly buy. A failed observer must never gate orders.
            try:
                self.trial_seed = (account, weekly_watch.snapshot(
                    self.weekly.plan, STRATEGY_LIMITS, funds, strategy_used, ticker_used,
                    quantities, set(blocked) | manual_today, buy_recorded,
                ))
            except Exception:
                self.trial_seed = None
        # A scheduled exit only needs the exchange clock and reconciled owned shares.
        if not urgent:
            self.trace.step("data", "Loading quotes & bars")
        weekly_opens = {}
        quote_response = None
        if not (urgent or sell_only) and minutes >= 0:
            candidates = {t for s, t in entry_pairs if minutes < LIMIT_ENTRIES.get(s, 0) and t not in blocked
                          and (s, t) not in buy_recorded and quantities[s, t] <= 0}
            if candidates:
                try:
                    if (isinstance(broker, Broker) and self.weekly.plan.get("entry") == day
                            and 1 <= minutes < ENTRY_MINUTES):
                        # Overlap read-only market requests. One thread still owns
                        # all reconciliation, sizing, database claims and order sends.
                        with ThreadPoolExecutor(max_workers=1) as readers:
                            read_quotes = readers.submit(broker.quotes, list(symbols))
                            weekly_opens = self.weekly.opening_prices(broker, day, opening, now, candidates)
                            quote_response = read_quotes.result()
                    else:
                        weekly_opens = self.weekly.opening_prices(broker, day, opening, now, candidates)
                except (ValueError, ArithmeticError, TypeError, KeyError) as error:
                    self.note(f"Weekly opening prices unavailable · {error}")
        if quote_response is None:
            quote_response = {} if urgent else broker.quotes(list(symbols))
        quotes = quote_response.get("quotes") if isinstance(quote_response, dict) else None
        if not isinstance(quotes, dict):
            quotes = {}
        switch_deadline = None
        if (shared and not urgent and not sell_only and not pending and not open_orders
                and not self.insiders.switch and 1 <= minutes < insider.ENTRY_MINUTES
                and (len(occupied)>=3 or sum(strategy_used[s] for s in POOL)>insider.MAXIMUM-insider.MINIMUM)):
            # Only replace an existing Pullback. An unfilled/partial sale cannot fund the next session.
            victim=insider.weakest(self.insiders.plan.get("prices",{}),buys,quantities,day,blocked)
            for key, candidate in self.insiders.picks.items():
                t=key[1]
                if (not victim or key[0]!=RECOVERY or candidate.get("replaces") or
                        key in buy_recorded or t in occupied or t in blocked or t in manual_today
                        or t not in weekly_opens or ticker_used[t]+insider.MINIMUM>funds["ticker_cap"]):
                    continue
                try:
                    _, target_ask, _, expires = quote_values(quotes.get(t), now, clock_start)
                    if not (within_open_band(weekly_opens[t], target_ask)
                            and self.weekly.tradable(broker, t)):
                        continue
                except (KeyError, ValueError, TypeError, ArithmeticError):
                    continue
                switch_deadline = min(
                    expires, submission_deadline(RECOVERY, "buy", opening, closing, now, clock_start)
                )
                if monotonic() >= switch_deadline:
                    break
                triggered_exits[victim]=insider.PREFIX+candidate["accession"]
                urgent.add(victim)
                due.add(victim)
                self.journal("signal",f"Recovery switch from {victim[1]} to {t}",PULLBACK,victim[1],
                             replacement=t,accession=candidate["accession"],session=day)
                break
        needs_history = not urgent and (
            any(s == "mean_reversion" for s, _ in sell_only)
            if sell_only else any(s != BUY_HOLD for s in managed)
        )
        prior_days = sessions(
            "XNYS",
            (now.date() - timedelta(days=60)).isoformat(),
            (now.date() - timedelta(days=1)).isoformat(),
        )
        lookback = max(15, definition("mean_reversion")["defaults"]["lookback"])
        expected_sessions = sorted(prior_days)[-lookback:]
        prior_session = expected_sessions[-1]
        required_daily = {
            t for s, t in entry_pairs if s == "mean_reversion" and 0 <= minutes < 5
        }
        daily = self.history(
            broker, day, "1Day", 0, now,
            required_daily=required_daily, expected_sessions=expected_sessions,
        ) if needs_history else {}
        intra = (
            self.history(broker, day, "5Min", int(minutes // 5), now)
            if not urgent and "opening_ema" in managed else {}
        )
        submitted = 0
        sides = {}
        exit_failure = None
        pairs = sorted(
            urgent
            or sell_only
            or [(s, t) for s in managed for t in symbols if (s, t) in entry_pairs or quantities[s, t] > 0],
            key=lambda pair: (quantities[pair] <= 0, insider.rank(pair[0]) if shared else 0,
                              managed.index(pair[0]),list(self.insiders.picks).index(pair)
                              if pair in self.insiders.picks else 0,pair[1]),
        )
        if not urgent:
            self.trace.detail(f"{len(quotes)} of {len(symbols)} quotes")
        self.trace.step("rules", "Evaluating strategies")
        for strategy, symbol in pairs:
            self.trace.detail(f"{symbol} · {strategy}")
            if self.stop.is_set():
                return "Stopping"

            evidence = dict(
                session=day,
                checked_at=now.isoformat(),
                minutes_since_open=round(minutes, 2),
                minutes_until_close=round(remaining, 2),
                feed="IEX",
                cash_available=str(funds["available"]),
                shared_budget=str(funds["shared_budget"]),
                reserve_pct=self.reserve,
                held_shares=str(quantities[strategy, symbol]),
            )
            key = (strategy, symbol)
            picks = self.weekly.plan.get("picks", {})
            sizing = strategy_sizing(funds, ticker_used[symbol], strategy, strategy_used[strategy], picks)
            sized_from_signal = False

            def report(detail, state):
                self.journal(
                    "decision",
                    detail,
                    strategy,
                    symbol,
                    quote=quote,
                    evidence=evidence,
                    state=state,
                    shares=str(quantities[strategy, symbol]),
                    available_cash=str(funds["available"]),
                    shared_budget=str(funds["shared_budget"]),
                    reserve_pct=self.reserve,
                )
                with self.lock:
                    self.pair_status[strategy, symbol] = {
                        "strategy": strategy,
                        "symbol": symbol,
                        "detail": detail,
                        "state": state,
                        "time": now.isoformat(),
                        "allocation": {
                            **{name: float(value) if value is not None else None for name, value in sizing.items()},
                            "from_signal": sized_from_signal,
                        },
                    }

            # Never persist malformed/non-finite fields in the JSON journal.
            quote = None
            if symbol in blocked:
                report(blocked[symbol], "blocked")
                continue
            if symbol in manual_today and quantities[strategy, symbol] == 0:
                report("New entries paused for session after external sale", "blocked")
                continue
            if quantities[key] <= 0:
                if exit_failure:
                    break  # Sells precede buys. Reconcile any failed exit before spending.
                if shared and strategy in POOL:
                    reserved = next((p for p in self.insiders.picks.values() if p.get("replaces")),None)
                    if self.insiders.switch or (reserved and reserved["ticker"] not in occupied
                            and symbol!=reserved["ticker"] and minutes<insider.ENTRY_MINUTES):
                        report("Recovery replacement reserved until confirmed or expired", "blocked")
                        continue
                    if (strategy=="mean_reversion" and minutes<1 and
                            any(k[0]==RECOVERY for k in self.insiders.picks)):
                        report("Waiting for priority recovery opening bar","window")
                        continue
                if strategy == BUY_HOLD and symbol in held_once:
                    report("Buy and hold already filled for this stock · automatic re-entry disabled", "recorded")
                    continue
                if key in buy_recorded:
                    if buy_recorded[key] == "rejected":
                        report("Alpaca rejected the buy earlier this session. See Recent paper orders.", "rejected")
                    else:
                        report("Buy already recorded for this strategy and stock today", "recorded")
                    continue
            scheduled = key in due
            bid = ask = None
            quote_deadline = switch_deadline
            if not scheduled:
                raw = quotes.get(symbol)
                try:
                    bid, ask, age, quote_deadline = quote_values(raw, now, clock_start)
                except ValueError as error:
                    report(str(error), "data")
                    continue
                quote = {field: raw[field] for field in ("bp", "ap", "t")}
                evidence.update(
                    bid=quote["bp"], ask=quote["ap"], quote_time=quote["t"],
                    quote_age_seconds=round(age, 3),
                )
            qty = quantities[key]
            buy = buys.get(key)
            spec = definition(strategy)
            bars = (intra if spec["timeframe"] == "5Min" else daily).get(symbol, [])
            params = spec["defaults"]
            evidence.update(
                parameters=params,
                bars_available=len(bars),
                timeframe=spec["timeframe"],
            )
            if bars:
                bar = bars[-1]
                evidence.update(
                    last_bar=bar.time, bar_session=bar.session, bar_close=bar.close, atr14=atr(bars)
                )
            if strategy == "mean_reversion" and len(bars) >= params["lookback"]:
                closes = [b.close for b in bars[-params["lookback"] :]]
                evidence.update(rolling_mean=sum(closes) / len(closes), z_score=zscore(closes))
            if strategy in ("opening_ema", *MONITORED_TRAILS) and bars:
                evidence.update(ema12=ema([b.close for b in bars[-200:]], 12))
            if strategy.startswith("overnight"):
                evidence.update(
                    entry_window="0.5 < minutes until close <= 5",
                    weekday=now.strftime("%A"),
                    friday_required=strategy == "overnight_weekend",
                )
            reason = None
            distance = 0
            if qty > 0:
                if strategy == fast_dollar_exit.ID:
                    evidence["exit_deadline"] = buy.get("fast_deadline")
                evidence.update(
                    entry_order=buy["cid"],
                    entry_price=buy["avg"],
                    entry_session=buy["day"],
                    gross_pnl_at_bid=str((bid - D(buy["avg"])) * qty) if bid is not None else None,
                )
                reason = (
                    triggered_exits.get(key, "Session exit")
                    if scheduled or key in triggered_exits
                    else self.exit_reason(
                        strategy, buy, qty, bid, bars, params, day, remaining, evidence
                    )
                )
                if reason:
                    self.journal("signal", reason, strategy, symbol, side="sell", evidence=evidence,
                                 key=f"{account}/{strategy}/{symbol}/{day}/sell/{buy['cid']}")
                detail = "Holding · manual exit only" if strategy == BUY_HOLD else "Holding · monitoring exit"
                if evidence.get("awaiting_post_fill_quote"):
                    detail = "Holding · waiting for a quote after the entry fill"
                elif not reason and strategy == fast_dollar_exit.ID:
                    detail = (
                        f"Holding · estimated net ${D(evidence['estimated_net_usd']):.2f} "
                        f"· target +${D(evidence['gain_budget_usd']):.2f} "
                        f"· trailing stop ${D(evidence['stop_price']):.4f}"
                    )
                elif not reason and strategy in MONITORED_TRAILS:
                    detail = f"Holding · stop {evidence['stop_price']} · target {evidence['target_price']}"
                report(reason or detail, "holding")
                side = "sell"
                amount = {"qty": format(qty, "f")}
            else:
                if strategy == BUY_HOLD:
                    reason = "Initial buy-and-hold allocation"
                elif strategy in INSIDERS:
                    pick=self.insiders.picks.get(key)
                    if not (shared and pick and self.insiders.plan.get("entry")==day
                            and 1<=minutes<insider.ENTRY_MINUTES):
                        report("Insider purchase requires a dated plan and 09:31–09:45 window","window")
                        continue
                    reference=weekly_opens.get(symbol)
                    if reference is None or not within_open_band(reference,ask):
                        report("Insider opening bar missing or ask outside 1% band","blocked")
                        continue
                    try:
                        if not self.weekly.tradable(broker,symbol):
                            report("Asset unavailable for fractional paper trading","blocked")
                            continue
                    except ProviderRequestError as error:
                        report(f"Insider asset check failed · {error}","data")
                        continue
                    ceiling=weekly_limit(reference)
                    evidence.update(filing=pick,open_price=str(reference),limit_price=str(ceiling),
                                    scheduled_exit=insider.horizon(day)[-1])
                    reason=INSIDERS[strategy]
                elif strategy in WEEKLY:
                    plan = self.weekly.plan
                    if (not self.weekly.enabled or self.research_only or day != plan.get("entry")
                            or symbol not in plan["picks"].get(strategy,[]) or not 0 <= minutes < ENTRY_MINUTES):
                        report(f"Weekly entry requires a selected stock in the first {ENTRY_MINUTES} minutes of entry day", "window")
                        continue
                    reference = weekly_opens.get(symbol)
                    if reference is None:
                        report("Waiting for the completed 09:30 IEX opening bar", "data")
                        continue
                    ceiling = weekly_limit(reference)
                    evidence.update(open_price=str(reference), limit_price=str(ceiling),
                                    open_move_pct=round(float(100 * (ask / reference - 1)), 4),
                                    max_open_move_pct=float(MAX_OPEN_MOVE * 100))
                    if not within_open_band(reference, ask):
                        report(f"Ask {ask} outside ±{MAX_OPEN_MOVE:.0%} of IEX open {reference}", "blocked")
                        continue
                    try:
                        if not self.weekly.tradable(broker, symbol):
                            report("Weekly paper asset unavailable for fractional trading", "blocked")
                            continue
                    except ProviderRequestError as error:
                        report(f"Weekly asset check failed · {error}", "data")
                        continue
                    evidence.update(ranking_feed=plan["source"],signal_day=plan["signal"],
                                    scheduled_exit=week_dates(day)[-1],weekly_slot_usd=str(sizing["slot"]))
                    if strategy == ADAPTIVE:
                        evidence.update(adaptive_choice=plan["adaptive"]["choice"],
                                        adaptive_history=plan["adaptive"]["history"],
                                        ranking_feed=plan["adaptive"]["source"])
                    if strategy == JOINT:
                        evidence["group"] = next(g for g in plan["groups"] if symbol in g[:2])
                    reason = WEEKLY[strategy]
                elif strategy.startswith("overnight"):
                    if (
                        not 0.5 < remaining <= 5
                        or strategy == "overnight_weekend"
                        and now.weekday() != 4
                    ):
                        report("Waiting for Friday" if evidence["friday_required"] and now.weekday() != 4
                               else "Entry requires more than 30 seconds and at most 5 minutes to close", "window")
                        continue
                    reason = "Scheduled near-close entry"
                else:
                    if not 0 <= minutes < 5:
                        report("Entry requires the first 5 minutes of the session", "window")
                        continue
                    if not bars or bars[-1].session != prior_session:
                        report("Waiting for prior-session daily bars", "data")
                        continue
                    if len(bars) < max(params.get("lookback", 0), 15):
                        report("Insufficient completed bars", "data")
                        continue
                    signal = load(strategy)(Context(bars, len(bars) - 1, [], params))
                    if not signal or signal.side != 1:
                        report("No eligible entry signal", "signal")
                        continue
                    reason, distance = signal.reason, signal.stop_distance
                    self.journal("signal", reason, strategy, symbol, side="buy", evidence=evidence,
                                 key=f"{account}/{strategy}/{symbol}/{day}/buy")
                side = "buy"
                if strategy == BUY_HOLD or strategy.startswith("overnight") or strategy in LIMIT_ENTRIES:
                    self.journal("signal", reason, strategy, symbol, side="buy", evidence=evidence,
                                 key=f"{account}/{strategy}/{symbol}/{day}/buy")
                sizing = strategy_sizing(funds, ticker_used[symbol], strategy, strategy_used[strategy],
                                         picks, ask=ask, distance=distance)
                if enforce_pool and strategy in POOL:
                    insider.limit(sizing,strategy,symbol,strategy_used,occupied)
                sized_from_signal = True
                budget = sizing["budget"]
                evidence.update(
                    strategy_room=str(sizing["strategy_room"]), slot_cap=str(sizing["slot"]),
                    entry_cap=str(sizing["cap"]), minimum_order=str(sizing["minimum"]),
                    shared_budget_available=str(funds["available"]),
                    remaining_shared_budget=str(sizing["remaining"]),
                    ticker_room=str(sizing["ticker_room"]),
                    stop_distance=distance,
                    risk_cap=str(sizing["risk_cap"]) if sizing["risk_cap"] is not None else None,
                    order_budget=str(budget),
                )
                if not budget:
                    report("Below minimum buy size after cash, ticker, or stop-risk limits", "blocked")
                    continue
                amount = {"notional": str(budget)}
                if strategy in LIMIT_ENTRIES:
                    amount["limit_price"] = str(ceiling)
            if reason and symbol in sides and sides[symbol] != side:
                report("Deferred opposing order in same check", "blocked")
                continue
            if not reason:
                continue
            deadline = submission_deadline(strategy, side, opening, closing, now, clock_start)
            if quote_deadline is not None:
                deadline = min(deadline, quote_deadline)
            if monotonic() >= deadline:
                report("Order window or quote expired", "data")
                continue
            if self.stop.is_set():
                return wait("stopping", "Stop requested")
            # Include entry identity so closing an old lot cannot collide with a later exit.
            identity = f"{account}/{strategy}/{symbol}/{day}/{side}/" + (
                buy["cid"] if side == "sell" else ""
            )
            if side == "buy":
                retired = sum(r["strategy"] == strategy and r["symbol"] == symbol and r["day"] == day
                              and r["side"] == "buy" and r["reason"] == UNSENT for r in rows)
                if retired:
                    identity += f"/unsent-{retired}"
            else:
                # Only terminal broker failures and known unsent claims get a fresh ID.
                # A still-open or unknown order blocks its ticker during reconciliation.
                failures = sum(
                    r["strategy"] == strategy
                    and r["symbol"] == symbol
                    and r["day"] == day
                    and r["side"] == "sell"
                    and r["status"] in FAILED
                    for r in rows
                )
                if failures:
                    identity += f"/retry-{failures}"
            cid = "ql-" + hashlib.sha256(identity.encode()).hexdigest()[:32]
            with self.store.connect() as db:
                if side == "buy":
                    # The CLI can reserve cash in another process between this check's
                    # balance read and automatic order insertion. Serialize both claims.
                    db.execute("BEGIN IMMEDIATE")
                    if db.execute("SELECT manual_revision FROM paper_budget WHERE id=1").fetchone()[0] != revision:
                        db.rollback()
                        return wait("orders", "Manual order changed the budget. Rechecking before buying.")
                inserted = db.execute(
                    "INSERT OR IGNORE INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        cid,
                        account,
                        strategy,
                        symbol,
                        day,
                        side,
                        "prepared",
                        "0",
                        "0",
                        distance,
                        reason,
                    ),
                ).rowcount
                if inserted:
                    self.journal(
                        "intent",
                        reason,
                        strategy,
                        symbol,
                        db=db,
                        order_id=cid,
                        side=side,
                        evidence=evidence,
                        **amount,
                    )
            if not inserted:
                prior = next((r for r in rows if r["cid"] == cid), None)
                if prior and prior["status"] == "rejected":
                    report("Alpaca rejected the order earlier this session. See Recent paper orders.", "rejected")
                else:
                    report("Order already recorded for this session", "recorded")
                continue
            with self.lock:
                stopping = self.stop.is_set()
                if not stopping:
                    with self.store.connect() as db:
                        claimed = db.execute(
                            "UPDATE paper_basket_orders SET status='intent' WHERE cid=? AND status='prepared'",
                            (cid,),
                        ).rowcount
            if stopping:
                return wait("stopping", "Stop requested")
            if not claimed:
                continue
            # Database contention can outlast the remaining window. Retire only
            # this unsent claim, so a stale quote can be retried with a fresh one.
            self.trace.detail(f"Sending {side} · {symbol}")
            if monotonic() >= deadline or self.stop.is_set():
                self.retire_unsent(cid)
                if self.stop.is_set():
                    return wait("stopping", "Stop requested")
                report("Order window or quote expired before submission", "data")
                continue
            try:
                self.send_order(broker, cid, strategy, symbol, side, reason, amount)
            except (OrderRejected, OrderUnconfirmed) as error:
                if isinstance(error, OrderRejected):
                    if side == "buy" and strategy in LIMIT_ENTRIES:
                        self.weekly.assets.pop(symbol, None)
                    detail = f"{symbol} {side} rejected. {error}"
                    state = "rejected"
                else:
                    detail = f"{symbol} {side} awaits Alpaca confirmation. {error} Checking order {cid}."
                    state = "orders"
                report(detail, state)
                if side == "buy":
                    return wait(state, detail)
                blocked[symbol] = detail
                exit_failure = (state, detail)
                continue
            if side == "buy":
                funds["remaining"] -= budget
                funds["cash_above_reserve"] -= budget
                funds["available"] = min(funds["remaining"], funds["cash_above_reserve"])
                ticker_used[symbol] += budget
                strategy_used[strategy] += budget
                if strategy in POOL:
                    occupied.add(symbol)
            report(f"Submitted {side}: {reason}", "order")
            sides[symbol] = side
            self.note(f"Submitted {side} · {symbol} · {strategy} · {reason}")
            submitted += 1
        self.trace.detail(f"{len(pairs)} pairs · {submitted} sent")
        if exit_failure:
            return wait(*exit_failure)
        if not urgent and not sell_only:
            self.set_entry_gate("active")
        self.account_summary["available"] = float(funds["available"])
        self.account_summary["remaining"] = float(funds["remaining"])
        return (
            f"{now:%H:%M:%S} New York · checked {len(pairs)} combinations · {submitted} paper orders"
            + warnings
        )

    def ratchet_stop(self, cid, candidate):
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO paper_basket_trails VALUES(?,?) ON CONFLICT(cid) "
                "DO UPDATE SET stop=MAX(stop,excluded.stop)",
                (cid, float(candidate)),
            )
            return db.execute(
                "SELECT stop FROM paper_basket_trails WHERE cid=?", (cid,)
            ).fetchone()[0]

    def exit_reason(self, strategy, buy, qty, bid, bars, params, day, remaining, evidence=None):
        if strategy in INSIDERS:
            return None
        if strategy in WEEKLY:
            return self.weekly.exit(strategy, buy["symbol"], buy["day"], day, remaining)
        if strategy == range_leaders.ID:
            entry = D(buy["avg"])
            width = D(str(buy["distance"]))
            if evidence is not None:
                evidence.update(stop_price=str(entry-width), target_price=str(entry+width))
            if bid <= entry - width:
                return "Observed range stop"
            if bid >= entry + width:
                return "Observed range target"
            return None
        if strategy == BUY_HOLD:
            return None
        if strategy in OPTIONAL_DAY_STRATEGIES:
            if buy["day"] < day or remaining <= 5:
                return "Session exit"
            if strategy in MONITORED_TRAILS:
                entry = D(buy["avg"])
                if evidence and evidence.get("quote_time"):
                    with self.store.connect() as db:
                        fill = db.execute(
                            "SELECT COALESCE(json_extract(context,'$.executed_at'),time) "
                            "FROM worker_journal WHERE kind='broker' AND json_extract(context,'$.order_id')=? "
                            "AND json_extract(context,'$.filled_qty')=? ORDER BY id LIMIT 1",
                            (buy["cid"], buy["qty"]),
                        ).fetchone()
                    if fill and instant(evidence["quote_time"]) < instant(fill[0]):
                        evidence["awaiting_post_fill_quote"] = True
                        return None
                if strategy == fast_dollar_exit.ID:
                    candidate, target, gain, loss = fast_dollar_exit.levels(entry, qty, bid)
                    if evidence is not None:
                        evidence.update(
                            filled_value_usd=str(entry * qty),
                            gain_budget_usd=str(gain),
                            loss_budget_usd=str(loss),
                            estimated_net_usd=str(
                                fast_dollar_exit.sale_value(bid, qty) - qty * entry
                            ),
                        )
                else:
                    risk_distance = (
                        D(str(buy["distance"])) if strategy == ATR_ID else entry * 2 / 100
                    )
                    candidate, target = exit_levels(entry, bid, risk_distance)
                    if evidence is not None:
                        evidence.update(
                            trailing_distance=str(risk_distance),
                            initial_risk_usd=str(risk_distance * qty),
                        )
                stop = D(str(self.ratchet_stop(buy["cid"], candidate)))
                if evidence is not None:
                    evidence.update(
                        stop_price=str(stop),
                        target_price=str(target),
                    )
                if bid <= stop:
                    return "Observed trailing stop"
                if bid >= target:
                    return "Observed price target"
                return None
            with self.store.connect() as db:
                row = db.execute(
                    "SELECT json_extract(context,'$.evidence') FROM worker_journal "
                    "WHERE kind='intent' AND json_extract(context,'$.order_id')=? LIMIT 1",
                    (buy["cid"],),
                ).fetchone()
            levels = json.loads(row[0])
            if evidence is not None:
                evidence.update(
                    stop_price=levels["stop_price"], target_price=levels["target_price"]
                )
            if bid <= D(str(levels["stop_price"])):
                return "Observed stop price"
            if bid >= D(str(levels["target_price"])):
                return "Observed price target"
            return None
        if strategy.startswith("overnight"):
            return "Next available session" if buy["day"] < day else None
        entry = D(buy["avg"])
        stop = float(entry) - buy["distance"]
        if strategy == "opening_ema":
            if buy["day"] < day or remaining <= 5:
                return "Session exit"
            if bars:
                from .features import ema

                line = ema([b.close for b in bars[-200:]], 12)
                if line and bars[-1].close <= line:
                    return "EMA momentum lost"
                # Only ratchet from completed bars after the actual entry session's opening signal.
                if (
                    bars[-1].session == day
                    and instant(bars[-1].time).astimezone(NY).time().isoformat() >= "09:40:00"
                ):
                    stop = max(stop, bars[-1].high - (atr(bars) or buy["distance"] / 2) * 2)
            stop = self.ratchet_stop(buy["cid"], stop)
        if evidence is not None:
            evidence.update(
                stop_price=stop,
                completed_bars_since_entry=sum(b.session >= buy["day"] for b in bars),
            )
            if strategy == "profit_target":
                evidence["target_bid"] = str(entry + D(str(params["target_cash"])) / qty)
        if float(bid) <= stop:
            return "Observed stop price"
        if strategy == "profit_target" and (bid - entry) * qty >= D(str(params["target_cash"])):
            return "Observed cash target"
        if sum(b.session >= buy["day"] for b in bars) >= params.get("hold_bars", 10**9):
            return "Holding time limit"
        if strategy == "mean_reversion" and bars:
            signal = load(strategy)(Context(bars, len(bars) - 1, [], params, position=True))
            if signal and signal.side == 0:
                return signal.reason
        return None
