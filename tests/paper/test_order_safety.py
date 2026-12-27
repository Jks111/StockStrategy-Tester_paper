"""Broker and exchange-clock failures with no provider calls or real account data."""

import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
from test_research import temporary

from quantlab.calendars import sessions
from quantlab.data.providers import ProviderRequestError
from quantlab.domain import Bar
from quantlab.paper_basket import (
    UNSENT,
    OrderRejected,
    OrderUnconfirmed,
    PaperBasket,
)
from quantlab.storage import Store
from quantlab.worker_insiders import PULLBACK, RECOVERY
from quantlab.worker_weekly import ADAPTIVE


class OrderSafetyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("quantlab.machine.paper_enabled", return_value=True))
        self.store = Store(self.enterContext(temporary()))
        self.worker = PaperBasket(self.store)
        self.clock = "2026-12-15T15:00:00Z"
        self.positions = {}
        self.open_orders = []
        self.lookup = {}
        self.sent = []
        self.broker = Mock()
        self.broker.get.side_effect = self.get
        self.broker.quotes.side_effect = self.quotes
        self.broker.history.return_value = []
        self.broker.order.side_effect = self.sent.append

    def get(self, path):
        if path == "/account":
            return {"id": "test", "equity": "10000", "cash": "8500"}
        if path == "/clock":
            return {"is_open": True, "timestamp": self.clock}
        if path == "/positions":
            return [{"symbol": s, "qty": q} for s, q in self.positions.items()]
        if path.startswith("/positions/"):
            return {"qty": self.positions.get(path.split("/")[-1], "0")}
        if path.startswith("/orders:"):
            response = self.lookup.get(path.split("=")[1])
            if isinstance(response, ProviderRequestError):
                raise response
            if response is None:
                raise ProviderRequestError.http(404)
            return response
        if path.startswith("/orders?status=open"):
            return self.open_orders
        if path.startswith("/assets/"):
            return {
                "class": "us_equity",
                "status": "active",
                "tradable": True,
                "fractionable": True,
            }
        raise AssertionError(path)

    def quotes(self, names):
        return {"quotes": {s: {"t": self.clock, "bp": 90, "ap": 90.01} for s in names}}

    def seed(self, ticker, strategy="mean_reversion", qty="2", status="filled", day="2026-12-14"):
        if Decimal(qty):
            self.positions[ticker] = qty
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ticker, "test", strategy, ticker, day, "buy", status, qty, "100", 5, "fixture"),
            )

    def cycle(self):
        return self.worker.cycle(self.broker)

    def daily(self, ticker):
        days = sorted(sessions("XNYS", "2026-10-01", "2026-12-14"))[-20:]
        return [
            Bar(
                ticker,
                day + "T14:30:00Z",
                price,
                price + 0.2,
                price - 0.2,
                price,
                10000,
                day,
                day + "T21:00:00Z",
            )
            for day in days
            for price in [98 if day == days[-1] else 100]
        ]

    def test_unconfirmed_buy_freezes_buys_and_its_ticker_but_not_other_stops(self):
        self.clock = "2026-12-18T20:56:00Z"
        self.seed("AAPL")
        self.seed("MSFT", ADAPTIVE, "0", "intent")
        self.seed("AMZN")
        self.open_orders = [{"symbol": "AMZN", "side": "buy"}]
        self.cycle()
        self.assertEqual([(o["symbol"], o["side"]) for o in self.sent], [("AAPL", "sell")])
        self.assertEqual(self.worker.entry_gate["state"], "exits")
        self.worker = PaperBasket(self.store)
        self.cycle()
        self.assertEqual(len(self.sent), 1)

    def test_pending_limit_cancellation_does_not_delay_stop(self):
        self.seed("AAPL")
        self.seed("MSFT", ADAPTIVE, "0", "intent")
        self.lookup["MSFT"] = dict(id="open", status="new", filled_qty="0", filled_avg_price=None)
        self.cycle()
        self.broker.cancel.assert_called_once_with("open")
        self.assertEqual([(o["symbol"], o["qty"]) for o in self.sent], [("AAPL", "2")])

    def test_lookup_outage_keeps_other_exits_active(self):
        self.seed("AAPL")
        self.seed("MSFT", ADAPTIVE, "0", "intent")
        self.lookup["MSFT"] = ProviderRequestError.http(503)
        self.cycle()
        self.assertEqual([(o["symbol"], o["side"]) for o in self.sent], [("AAPL", "sell")])
        self.assertEqual(self.worker.entry_gate["state"], "exits")
        self.broker.cancel.assert_not_called()

    def test_cancel_timeout_keeps_other_exits_active(self):
        self.seed("AAPL")
        self.seed("MSFT", ADAPTIVE, "0", "intent")
        self.lookup["MSFT"] = dict(id="open", status="new", filled_qty="0", filled_avg_price=None)
        self.broker.cancel.side_effect = ProviderRequestError("timeout", retryable=True)
        self.cycle()
        self.broker.cancel.assert_called_once_with("open")
        self.assertEqual([(o["symbol"], o["side"]) for o in self.sent], [("AAPL", "sell")])
        self.assertEqual(self.worker.entry_gate["state"], "exits")

    def test_scheduled_exit_with_unrelated_external_order_needs_no_data(self):
        self.clock = "2026-12-18T20:56:00Z"
        self.seed("ABC", ADAPTIVE)
        self.open_orders = [{"symbol": "MSFT", "side": "buy"}]
        self.cycle()
        self.assertEqual([(o["symbol"], o["side"]) for o in self.sent], [("ABC", "sell")])
        self.broker.quotes.assert_not_called()
        self.broker.history.assert_not_called()

    def test_canceled_partial_stop_resumes_after_restart_only_for_remaining_shares(self):
        self.seed("AAPL")
        self.cycle()
        first = self.sent[0]["client_order_id"]
        self.positions["AAPL"] = "0.75"
        self.lookup[first] = dict(
            status="partially_filled", filled_qty="1.25", filled_avg_price="90"
        )
        self.cycle()
        self.assertEqual(len(self.sent), 1)
        self.lookup[first]["status"] = "canceled"
        self.worker = PaperBasket(self.store)
        self.broker.quotes.side_effect = lambda names: {
            "quotes": {"AAPL": dict(t=self.clock, bp=100, ap=101)}
        }
        self.cycle()
        self.assertEqual(self.sent[1]["qty"], "0.75")
        self.assertNotEqual(first, self.sent[1]["client_order_id"])
        self.cycle()
        self.assertEqual(len(self.sent), 2)

    def test_rejected_then_expired_overnight_exit_gets_distinct_ids(self):
        self.seed("AMZN", "overnight_weekend", day="2026-12-11")
        self.broker.order.side_effect = OrderRejected("fixture")
        self.cycle()
        first = self.broker.order.call_args.args[0]["client_order_id"]
        self.broker.order.side_effect = self.sent.append
        self.cycle()
        second = self.sent[0]["client_order_id"]
        self.lookup[second] = dict(status="expired", filled_qty="1", filled_avg_price="91")
        self.positions["AMZN"] = "1"
        self.cycle()
        self.assertEqual(len({first, second, self.sent[1]["client_order_id"]}), 3)
        self.assertEqual([o["qty"] for o in self.sent], ["2", "1"])

    def test_uncertain_exit_does_not_block_independent_sell_or_allow_buys(self):
        self.clock = "2026-12-18T20:56:00Z"
        self.seed("AAPL")
        self.seed("AMZN")
        self.broker.order.side_effect = [OrderUnconfirmed("timeout"), None]
        self.cycle()
        orders = [call.args[0] for call in self.broker.order.call_args_list]
        self.assertEqual(
            [(o["symbol"], o["side"]) for o in orders], [("AAPL", "sell"), ("AMZN", "sell")]
        )
        self.assertEqual(self.worker.entry_gate["state"], "orders")
        self.cycle()
        self.assertEqual(self.broker.order.call_count, 2)

    def test_bad_quotes_do_not_poison_journal_or_stop_good_symbol(self):
        self.seed("AMZN")
        valid = dict(t=self.clock, bp=90, ap=91)
        for bad in (
            None,
            [],
            "bad",
            {},
            dict(valid, bp=None),
            dict(valid, ap=float("nan")),
            dict(valid, bp="NaN"),
            dict(valid, ap="Infinity"),
            dict(valid, bp=92),
            dict(valid, t="not a date"),
        ):
            with self.subTest(bad=bad):
                self.broker.quotes.side_effect = lambda names: {"quotes": {"AMZN": bad}}
                self.cycle()
                self.assertEqual(self.worker.pair_status["mean_reversion", "AMZN"]["state"], "data")
        self.assertEqual(self.sent, [])
        self.broker.quotes.side_effect = lambda names: {"quotes": {"AAPL": [0], "AMZN": valid}}
        self.cycle()
        self.assertEqual([o["symbol"] for o in self.sent], ["AMZN"])
        with self.store.connect() as db:
            self.assertFalse(
                db.execute("SELECT id FROM worker_journal WHERE NOT json_valid(context)").fetchall()
            )

    def test_delayed_friday_and_mean_reversion_entries_expire(self):
        for stamp in ("2026-12-18T20:59:25Z", "2026-12-15T14:34:55Z"):
            with (
                self.subTest(stamp=stamp),
                patch("quantlab.paper_basket.monotonic", return_value=100) as timer,
            ):
                self.clock = stamp

                def delay(names):
                    timer.return_value += 40
                    return self.quotes(names)

                self.broker.quotes.side_effect = delay
                self.broker.history.return_value = self.daily("AAPL")
                self.cycle()
                self.assertFalse(self.sent)

    def test_database_delay_retires_stale_quote_and_next_check_can_sell(self):
        self.seed("AAPL")
        journal = self.worker.journal
        with patch("quantlab.paper_basket.monotonic", return_value=100) as timer:

            def delay(kind, *args, **kwargs):
                if kind == "intent":
                    timer.return_value += 61
                return journal(kind, *args, **kwargs)

            with patch.object(self.worker, "journal", delay):
                self.cycle()
        self.assertFalse(self.sent)
        with self.store.connect() as db:
            row = db.execute("SELECT * FROM paper_basket_orders WHERE side='sell'").fetchone()
            self.assertEqual((row["status"], row["reason"]), ("canceled", UNSENT))
        self.cycle()
        self.assertNotEqual(row["cid"], self.sent[0]["client_order_id"])

    def test_no_scheduled_order_after_early_close(self):
        self.seed("ABC", ADAPTIVE, day="2026-11-23")
        self.clock = "2026-11-27T17:59:57Z"
        with patch("quantlab.paper_basket.monotonic", return_value=100) as timer:
            get = self.get

            def delay(path):
                if path == "/positions":
                    timer.return_value += 4
                return get(path)

            self.broker.get.side_effect = delay
            self.cycle()
        self.assertFalse(self.sent)

    def test_daily_cache_retries_missing_short_and_stale_symbols(self):
        self.clock = "2026-12-15T14:30:15Z"
        aapl = self.daily("AAPL")
        spy = self.daily("SPY")
        amzn = self.daily("AMZN")
        self.broker.history.side_effect = [spy + amzn[:-1], amzn + aapl[1:], aapl]
        self.cycle()
        self.assertEqual([o["symbol"] for o in self.sent], ["SPY"])
        for symbol in ("SPY", "AMZN"):
            self.lookup[self.sent[-1]["client_order_id"]] = dict(
                status="canceled", filled_qty="0", filled_avg_price=None
            )
            self.cycle()
        self.assertEqual([o["symbol"] for o in self.sent], ["SPY", "AMZN", "AAPL"])
        self.assertEqual(
            [c.args[0] for c in self.broker.history.call_args_list],
            [["AAPL", "AMZN", "SPY"], ["AAPL", "AMZN"], ["AAPL"]],
        )

    def test_daily_cache_retries_interior_gap_despite_enough_rows(self):
        from dataclasses import replace

        self.clock = "2026-12-15T14:30:15Z"
        bars = self.daily("AAPL")
        day = sorted(sessions("XNYS", "2026-10-01", "2026-12-14"))[-21]
        extra = replace(bars[0], session=day, time=day + "T14:30:00Z")
        self.broker.history.side_effect = [[extra, *bars[:7], *bars[8:]], bars]
        self.cycle()
        self.assertEqual(self.sent, [])
        self.cycle()
        self.assertEqual([o["symbol"] for o in self.sent], ["AAPL"])

    def test_research_only_cannot_spend_an_existing_insider_allocation(self):
        self.clock = "2026-12-15T14:32:00Z"
        self.worker.research_only = True
        self.worker.research_pairs = (("mean_reversion", "AAPL"),)
        self.broker.history.return_value = self.daily("AAPL")
        self.seed("ABC", RECOVERY, "4.5")
        self.seed("DEF", RECOVERY, "4.5")
        for enabled in (True, False):
            self.worker.insiders.enabled = enabled
            self.cycle()
            self.assertEqual(
                self.worker.pair_status["mean_reversion", "AAPL"]["allocation"]["budget"], 0
            )
            self.assertFalse(self.sent)

    def prepare_switch(self):
        self.clock = "2026-12-15T14:32:00Z"
        self.worker.insiders.enabled = True
        self.worker.insiders.plan = dict(
            entry="2026-12-15",
            prices={"OLD": {"excess3": -0.02}},
            picks=[dict(ticker="XYZ", strategy=RECOVERY, accession="fixture")],
        )
        self.worker.weekly.opening_prices = lambda *args: {"XYZ": Decimal(90)}
        for t in ("OLD", "MID", "NEW"):
            self.seed(t, PULLBACK, "3", day="2026-12-07")

    def test_failed_switch_rechecks_target_before_retry(self):
        self.prepare_switch()
        self.broker.order.side_effect = OrderRejected("fixture")
        self.cycle()
        first = self.broker.order.call_args.args[0]["client_order_id"]
        self.broker.order.side_effect = self.sent.append
        self.worker.weekly.opening_prices = lambda *args: {"XYZ": Decimal(80)}
        self.cycle()
        self.assertIsNone(self.worker.insiders.switch)
        self.assertFalse(self.sent)
        self.worker.weekly.opening_prices = lambda *args: {"XYZ": Decimal(90)}
        self.cycle()
        second = self.sent[0]["client_order_id"]
        self.assertNotEqual(first, second)
        self.cycle()
        self.assertIsNotNone(self.worker.insiders.switch)
        self.assertEqual(len(self.sent), 1)
        self.lookup[second] = dict(status="canceled", filled_qty="0", filled_avg_price=None)
        self.cycle()
        self.assertEqual([(o["symbol"], o["side"]) for o in self.sent], [("OLD", "sell")] * 2)

    def test_stale_replacement_quote_cannot_trigger_pullback_sale(self):
        self.prepare_switch()
        with patch("quantlab.paper_basket.monotonic", return_value=100) as timer:

            def slow_asset(*args):
                timer.return_value += 61
                return True

            self.worker.weekly.tradable = slow_asset
            self.cycle()
        self.assertFalse(self.sent)

    def request_share(self):
        return PaperBasket(self.store, broker=lambda: self.broker).one_share("GPI", "once", submit=True)

    def test_manual_order_uses_saved_reserve_and_does_not_consume_blocked_id(self):
        with patch("quantlab.paper_basket.Thread"):
            self.worker.command({"action": "start", "reserve": 85})
        with self.assertRaisesRegex(ValueError, "reserve 85%"):
            self.request_share()
        self.assertFalse(self.sent)
        with patch("quantlab.paper_basket.Thread"):
            PaperBasket(self.store).command({"action": "start", "reserve": 10})
        self.assertEqual(self.request_share()["status"], "submitted")
        self.assertEqual(self.sent[0]["limit_price"], "90.01")

    def test_manual_order_counts_invested_at_cost_and_remaining_manual_budget(self):
        self.seed("AMZN", ADAPTIVE, "89.1")
        with self.assertRaisesRegex(ValueError, "available .90.00"):
            self.request_share()
        self.assertFalse(self.sent)

    def test_manual_order_counts_existing_buy_hold_and_partial_sale(self):
        self.seed("AMZN", "buy_hold", "3")
        with self.assertRaisesRegex(ValueError, "available .0.00"):
            self.request_share()
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       ("sell", "test", "buy_hold", "AMZN", "2026-12-15", "sell",
                        "canceled", "1", "70", 0, "partial sale"))
        self.positions["AMZN"] = "2"
        self.assertEqual(self.request_share()["status"], "submitted")
        self.assertEqual(len(self.sent), 1)

    def test_manual_order_blocks_open_unconfirmed_or_unreconciled_positions(self):
        self.open_orders = [{"symbol": "MSFT", "side": "buy"}]
        with self.assertRaisesRegex(ValueError, "open paper orders"):
            self.request_share()
        self.open_orders = []
        self.positions["AMZN"] = "1"
        with self.assertRaisesRegex(ValueError, "Reconcile"):
            self.request_share()
        self.seed("MSFT", ADAPTIVE, "0", "intent")
        with self.assertRaisesRegex(ValueError, "pending order"):
            self.request_share()
        self.assertFalse(self.sent)

    def test_manual_order_cannot_exceed_ten_percent_or_manual_cap(self):
        self.broker.get.side_effect = lambda path: (
            dict(id="test", equity="900", cash="900") if path == "/account" else self.get(path)
        )
        with self.assertRaisesRegex(ValueError, "available .90.00"):
            self.request_share()
        self.broker.get.side_effect = self.get
        self.broker.quotes.side_effect = lambda names: {
            "quotes": {"GPI": {"bp": 300, "ap": 300.01, "t": self.clock}}
        }
        with self.assertRaisesRegex(ValueError, "available .300.00"):
            self.request_share()
        self.assertFalse(self.sent)

    def test_manual_order_rechecks_cash_after_position_lookup(self):
        balances = iter(["10000", "1090.01"])
        self.broker.get.side_effect = lambda path: (
            dict(id="test", equity="10000", cash=next(balances)) if path == "/account" else self.get(path)
        )
        with self.assertRaisesRegex(ValueError, "cash reserve"):
            self.request_share()
        self.assertFalse(self.sent)

    def test_manual_claim_between_account_read_and_buy_stops_stale_automatic_buy(self):
        self.clock = "2026-12-18T20:56:00Z"

        def reserve_while_quoting(names):
            self.broker.quotes.side_effect = self.quotes
            self.request_share()
            return self.quotes(names)

        self.broker.quotes.side_effect = reserve_while_quoting
        self.cycle()
        self.assertEqual([o["symbol"] for o in self.sent], ["GPI"])
        self.assertIn("Manual order", self.worker.entry_gate["detail"])

    def test_one_share_does_not_cross_close_during_reconciliation(self):
        self.clock = "2026-12-15T20:59:58Z"
        self.worker.broker = lambda: self.broker
        with patch("quantlab.paper_basket.monotonic", return_value=100) as timer:

            def slow_quote(names):
                timer.return_value += 3
                return self.quotes(names)

            self.broker.quotes.side_effect = slow_quote
            result = self.worker.one_share("GPI", "fixture", submit=True)
        self.assertEqual(result["status"], "canceled")
        self.assertFalse(self.sent)
