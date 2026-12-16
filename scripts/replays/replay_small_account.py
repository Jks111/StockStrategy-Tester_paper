"""Replay the current paper worker against recorded IEX quotes with no broker orders."""

import argparse
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_DOWN
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import paper_basket as basket
from quantlab.calendars import schedule
from quantlab.capital import CAPITAL_USD
from quantlab.data.providers import NY, Alpaca
from quantlab.domain import Bar, instant
from quantlab.worker_performance import CAT_RATE, SEC_RATE

CENT = D(".01")


def quote_batches(path, start, end):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute(
            """SELECT time,kind,symbol,context FROM worker_journal
               WHERE time>=? AND time<? AND
               ((kind='worker' AND message='Reconciling paper account and order fills')
                 OR (kind='decision' AND symbol IN ('AAPL','AMZN','SPY')))
               ORDER BY id""",
            (start, (instant(end + "T00:00:00Z") + timedelta(days=1)).date().isoformat()),
        )
        quotes = {}
        stamp = None
        last_stamp = None
        for observed, kind, symbol, raw in rows:
            if kind == "worker":
                if quotes and (last_stamp is None or stamp > last_stamp):
                    yield stamp, quotes
                    last_stamp = stamp
                quotes, stamp = {}, None
                continue
            context = json.loads(raw)
            quote = context.get("quote")
            if not quote or not quote.get("t") or not 0 < quote["bp"] <= quote["ap"]:
                continue
            quotes[symbol] = quote
            if stamp is None:
                stamp = instant(context.get("evidence", {}).get("checked_at") or observed)
        if quotes and (last_stamp is None or stamp > last_stamp):
            yield stamp, quotes


class ReplayStore:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row

    @contextmanager
    def connect(self):
        with self.db:
            yield self.db


class ReplayBroker:
    def __init__(self, daily, db, starting_cash):
        self.daily = daily
        self.db = db
        self.orders = {}
        self.cash = starting_cash
        self.positions = defaultdict(D)
        self.cost = defaultdict(D)
        self.lots = {}
        self.marks = {}
        self.accrued = defaultdict(D)
        self.fees = D(0)
        self.min_cash = starting_cash
        self.peak_cost = D(0)
        self.peak_ticker_cost = D(0)
        self.buy_sizes = []

    @property
    def equity(self):
        return self.cash + sum(qty * self.marks[s] for s, qty in self.positions.items())

    def advance(self, now, quotes):
        self.now = now
        self.session = now.astimezone(NY).date().isoformat()
        self.current_quotes = quotes
        self.marks.update({symbol: D(str(quote["bp"])) for symbol, quote in quotes.items()})

    def get(self, path):
        if path == "/account":
            self.sizing_equity = self.equity
            return {"id": "offline-replay", "cash": str(self.cash), "equity": str(self.sizing_equity)}
        if path == "/clock":
            return {"timestamp": self.now.isoformat(), "is_open": True}
        if path == "/positions":
            return [{"symbol": s, "qty": str(q)} for s, q in self.positions.items() if q]
        if path.startswith("/orders?status=open"):
            return []
        if path.startswith("/orders:by_client_order_id?client_order_id="):
            return self.orders[path.split("=", 1)[1]]
        raise ValueError(f"Unsupported replay request {path}")

    def quotes(self, symbols):
        return {"quotes": {s: self.current_quotes[s] for s in symbols if s in self.current_quotes}}

    def history(self, symbols, start, end, frame, feed, *, cutoff):
        assert frame == "1Day" and feed == "iex"
        return [
            bar for bar in self.daily if bar.symbol in symbols and start <= bar.session < end
        ]

    def order(self, request):
        symbol = request["symbol"]
        oid = request["client_order_id"]
        assert oid not in self.orders
        quote = self.current_quotes[symbol]
        buy = request["side"] == "buy"
        strategy, = self.db.execute(
            "SELECT strategy FROM paper_basket_orders WHERE cid=?", (oid,)
        ).fetchone()
        key = strategy, symbol
        price = D(str(quote["ap"] if buy else quote["bp"]))
        if buy:
            assert key not in self.lots
            notional = D(request["notional"])
            funds = basket.shared_budget(
                {"cash": self.cash, "equity": self.sizing_equity},
                basket.DEFAULT_RESERVE,
                sum(self.cost.values(), D(0)),
            )
            assert funds["minimum_order"] <= notional <= funds["maximum_order"]
            assert notional <= funds["available"]
            assert self.cost[symbol] + notional <= funds["ticker_cap"]
            qty = (notional / price).quantize(D(".000000001"), rounding=ROUND_DOWN)
            value = qty * price
            self.lots[key] = qty, value
            self.buy_sizes.append(notional)
            self.cost[symbol] += value
            self.positions[symbol] += qty
            self.cash -= value
        else:
            qty = D(request["qty"])
            value = qty * price
            bought, basis = self.lots.pop(key)
            assert qty == bought and qty <= self.positions[symbol]
            self.cost[symbol] -= basis
            self.positions[symbol] -= qty
            self.cash += value
        for kind, raw in (("cat", qty * CAT_RATE), ("sec", D(0) if buy else value * SEC_RATE)):
            key = self.session, kind
            before = self.accrued[key].quantize(CENT, rounding=ROUND_CEILING)
            self.accrued[key] += raw
            charge = self.accrued[key].quantize(CENT, rounding=ROUND_CEILING) - before
            self.cash -= charge
            self.fees += charge
        self.min_cash = min(self.min_cash, self.cash)
        self.peak_cost = max(self.peak_cost, sum(self.cost.values()))
        self.peak_ticker_cost = max(self.peak_ticker_cost, self.cost[symbol])
        self.orders[oid] = {
            "id": oid,
            "status": "filled",
            "filled_qty": str(qty),
            "filled_avg_price": str(price),
            "filled_at": self.now.isoformat(),
        }

def replay(batches, bars, starting_cash):
    store = ReplayStore()
    with closing(store.db):
        broker = ReplayBroker(bars, store.db, starting_cash)
        worker = basket.PaperBasket(store)
        peak, drawdown = starting_cash, D(0)
        exposure_seconds = D(0)
        before, previous_cost = batches[0][0], D(0)
        with patch.object(basket, "monotonic", return_value=0):
            for now, quotes in batches:
                exposure_seconds += D(str((now - before).total_seconds())) * previous_cost
                broker.advance(now, quotes)
                peak = max(peak, broker.equity)
                drawdown = max(drawdown, peak - broker.equity)
                worker.cycle(broker)
                peak = max(peak, broker.equity)
                drawdown = max(drawdown, peak - broker.equity)
                before, previous_cost = now, sum(broker.cost.values())
        worker.ledger(broker, "offline-replay")
        fills = Counter(
            (r["strategy"], r["side"]) for r in store.db.execute(
                "SELECT strategy,side FROM paper_basket_orders WHERE status='filled'"
            )
        )
        elapsed = D(str((before - batches[0][0]).total_seconds()))
        print(f"Shared sizing with ${starting_cash} starting cash")
        for label, amount in {
            "Net P/L": broker.equity - starting_cash,
            "Max drawdown": drawdown,
            "Fees": broker.fees,
            "Average invested at cost": exposure_seconds / elapsed,
            "Peak invested at cost": broker.peak_cost,
            "Peak ticker invested at cost": broker.peak_ticker_cost,
            "Minimum cash": broker.min_cash,
        }.items():
            print(f"  {label} {amount:.2f}")
        close = sum(n for (_, side), n in fills.items() if side == "sell")
        buy = len(broker.buy_sizes)
        print(f"  {buy} buys, {close} closes, {buy - close} open")
        if buy:
            print(f"  Order range {min(broker.buy_sizes):.2f}–{max(broker.buy_sizes):.2f}")
        print("  Fills by strategy", dict(sorted(fills.items())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2026-11-20")
    parser.add_argument("--end", default="2026-12-02")
    parser.add_argument("--db", type=Path, default=Path("var/research.sqlite"))
    parser.add_argument("--bars", type=Path, help="Local JSON array of daily IEX Bar records")
    parser.add_argument("--capital", type=D, default=D(CAPITAL_USD), help="Starting cash")
    args = parser.parse_args()
    batches = []
    for now, quotes in quote_batches(args.db, args.start, args.end):
        eastern = now.astimezone(NY)
        regular = schedule("XNYS", eastern.year).get(eastern.date().isoformat())
        if regular and regular[0] <= now < regular[1] and set(quotes) == set(basket.SYMBOLS):
            batches.append((now, quotes))
    if len(batches) < 2:
        parser.error("Need at least two recorded regular-session quote batches for all three symbols")
    if args.bars:
        bars = [Bar(**row) for row in json.loads(args.bars.read_text(encoding="utf-8"))]
    else:
        warmup = (instant(args.start + "T00:00:00Z") - timedelta(days=120)).date().isoformat()
        bars = Alpaca().history(list(basket.SYMBOLS), warmup, args.end, "1Day", "iex")
    print(f"{len(batches)} matched quote checks, {batches[0][0]} through {batches[-1][0]}")
    replay(batches, bars, args.capital)


if __name__ == "__main__":
    main()
