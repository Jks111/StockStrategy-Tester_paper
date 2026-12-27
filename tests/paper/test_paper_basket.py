import hashlib
import json
import sys
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from test_research import temporary

from quantlab.data.providers import ProviderRequestError, request_json
from quantlab.domain import Bar
from quantlab.paper_basket import (
    SYMBOLS,
    UNSENT,
    Broker,
    OrderRejected,
    OrderUnconfirmed,
    PaperBasket,
    shared_budget,
    shared_entry_sizing,
)
from quantlab.storage import Store
from quantlab.worker_activity import activity


class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("quantlab.machine.paper_enabled", return_value=True))

    def test_submit_classifies_definite_and_uncertain_failures(self):
        body = {"symbol": "SPY", "side": "buy", "client_order_id": "ql-test"}
        cases = [
            (403, "insufficient buying power", OrderRejected, "Insufficient buying power"),
            (422, "invalid field", OrderRejected, "HTTP 422"),
            (422, "client_order_id must be unique", OrderUnconfirmed, "HTTP 422"),
            (503, "upstream unavailable", OrderUnconfirmed, "HTTP 503"),
        ]
        with patch("quantlab.data.providers.credentials", return_value={
            "ALPACA_API_KEY": "fixture", "ALPACA_API_SECRET": "fixture",
        }):
            broker = Broker()
        with patch("quantlab.paper_basket.urllib.request.build_opener") as build:
            send = build.return_value.open
            for status, detail, failure, text in cases:
                with self.subTest(status=status, detail=detail):
                    response = BytesIO(json.dumps({"message": detail}).encode())
                    send.side_effect = urllib.error.HTTPError("", status, "", {}, response)
                    with self.assertRaisesRegex(failure, text):
                        broker.order(body)
            send.side_effect = TimeoutError()
            with self.assertRaisesRegex(OrderUnconfirmed, "timed out"):
                broker.order(body)
            self.assertEqual(send.call_count, len(cases) + 1)

    def test_submit_checks_the_broker_acknowledgment(self):
        body = {"symbol": "SPY", "side": "buy", "client_order_id": "ql-test"}
        with patch("quantlab.data.providers.credentials", return_value={
            "ALPACA_API_KEY": "fixture", "ALPACA_API_SECRET": "fixture",
        }):
            broker = Broker()
        with patch("quantlab.paper_basket.urllib.request.build_opener") as build:
            send = build.return_value.open
            accepted = {"id": "test-order", "client_order_id": "ql-test", "status": "accepted"}
            send.return_value = BytesIO(json.dumps(accepted).encode())
            self.assertEqual(broker.order(body), accepted)
            send.return_value = BytesIO(json.dumps({**accepted, "status": "rejected"}).encode())
            with self.assertRaises(OrderRejected):
                broker.order(body)
            send.return_value = BytesIO(json.dumps({**accepted, "client_order_id": "other"}).encode())
            with self.assertRaises(OrderUnconfirmed):
                broker.order(body)

    def test_provider_timeout_and_authentication_error_have_different_retry_rules(self):
        with patch("quantlab.data.providers.urllib.request.urlopen", side_effect=TimeoutError()):
            with self.assertRaises(ProviderRequestError) as timeout:
                request_json("https://example.test")
        self.assertTrue(timeout.exception.retryable)
        with patch("quantlab.data.providers.urllib.request.urlopen", side_effect=urllib.error.HTTPError(
            "", 401, "", {}, BytesIO(),
        )):
            with self.assertRaises(ProviderRequestError) as denied:
                request_json("https://example.test")
        self.assertEqual(denied.exception.status, 401)
        self.assertFalse(denied.exception.retryable)


class BasketTests(unittest.TestCase):
    def test_one_share_buy_records_one_fill_across_fresh_workers(self):
        self.equity = self.cash = "10000"
        self.broker.quotes.side_effect = lambda symbols: {
            "quotes": {"GPI": {"t": self.clock, "bp": 258.11, "ap": 258.12}}
        }
        created = {}
        position = "0"
        poll_barrier = Barrier(2, timeout=5)

        def get(path):
            if path == "/positions/GPI":
                return {"qty": position}
            if path == "/assets/GPI":
                return {"class": "us_equity", "status": "active", "tradable": True}
            if path.startswith("/orders:"):
                poll_barrier.wait()
                return {"status": "filled", "filled_qty": "1", "filled_avg_price": "258.12"}
            return self.get(path)

        def submit(body):
            self.assertEqual(body["qty"], "1")
            self.assertEqual((body["type"], body["limit_price"], body["time_in_force"]), ("limit", "258.12", "day"))
            self.assertNotIn("notional", body)
            self.assertEqual((body["symbol"], body["side"]), ("GPI", "buy"))
            created.update(body)

        self.broker.get.side_effect = get
        self.broker.order.side_effect = submit
        self.worker.broker = lambda: self.broker
        result = self.worker.one_share("GPI", "qa-1", submit=True)
        self.assertEqual(result["status"], "submitted")
        self.assertEqual(result["client_order_id"], created["client_order_id"])
        position = "1"

        def reconcile(submit_again=False):
            worker = PaperBasket(self.store, broker=lambda: self.broker)
            return worker.one_share("GPI", "qa-1", submit=submit_again)

        with ThreadPoolExecutor(2) as pool:
            first, second = pool.map(reconcile, (True, False))
        for check in (first, second, reconcile()):
            self.assertEqual(check["status"], "filled")
            self.assertEqual(check["filled_qty"], "1")
            self.assertEqual(check["broker_position_qty"], "1")
            self.assertEqual(check["ledger_position_qty"], "1")
            self.assertTrue(check["position_reconciled"])
            self.assertEqual(check["fill_records"], 1)
        self.broker.order.assert_called_once()
        with self.assertRaisesRegex(ValueError, "already has a position"):
            self.worker.one_share("GPI", "another-id", submit=True)

    def test_one_share_uncertain_acknowledgment_survives_restart_without_resubmitting(self):
        self.equity = self.cash = "10000"
        def get(path):
            if path == "/positions/GPI" or path.startswith("/orders:"):
                raise ProviderRequestError.http(404)
            if path == "/assets/GPI":
                return {"class": "us_equity", "status": "active", "tradable": True}
            return self.get(path)

        self.broker.get.side_effect = get
        self.broker.order.side_effect = OrderUnconfirmed("The order request timed out.")
        self.worker.broker = lambda: self.broker
        first = self.worker.one_share("GPI", "qa-timeout", submit=True)
        worker = PaperBasket(self.store, broker=lambda: self.broker)
        retry = worker.one_share("GPI", "qa-timeout", submit=True)
        self.assertEqual(first["client_order_id"], retry["client_order_id"])
        self.assertEqual(retry["status"], "awaiting_confirmation")
        self.assertFalse(retry["position_reconciled"])
        with self.assertRaisesRegex(ValueError, "pending order in the Worker ledger"):
            worker.one_share("GPI", "other-request", submit=True)
        self.broker.order.assert_called_once()

    def test_shared_budget_caps_equity_and_respects_ticker_cash_and_stop_risk(self):
        full = shared_budget({"equity": "98000", "cash": "96000"}, 10, Decimal(3000))
        self.assertEqual(
            (full["capital"], full["reserve_cash"], full["shared_budget"], full["available"],
             full["minimum_order"], full["maximum_order"], full["ticker_cap"]),
            (10000, 1000, 9000, 6000, 1, 1000, 2000),
        )
        self.assertEqual(shared_entry_sizing(full, Decimal(1250))["budget"], 750)
        funds = shared_budget({"equity": "1000", "cash": "1000"}, 10, Decimal(835))
        self.assertEqual(
            (funds["capital"], funds["reserve_cash"], funds["shared_budget"], funds["available"]),
            (1000, 100, 900, 65),
        )
        self.assertEqual(shared_entry_sizing(funds, Decimal(138))["budget"], 62)
        self.assertEqual(shared_entry_sizing(funds, Decimal(141))["budget"], 59)
        self.assertEqual(shared_entry_sizing(funds, Decimal(0), ask=Decimal(100), distance=3)["budget"], 40)
        self.assertEqual(shared_entry_sizing(funds, Decimal(0), ask=Decimal(100), distance=2)["budget"], 60)
        cash_limited = shared_budget({"equity": "1000", "cash": "170"}, 10, Decimal(0))
        self.assertEqual(shared_entry_sizing(cash_limited, Decimal(0))["budget"], Decimal("69.99"))
        small = shared_budget({"equity": "100", "cash": "100"}, 10, Decimal(0))
        self.assertEqual((small["minimum_order"], small["maximum_order"], small["ticker_cap"]), (1, 10, 20))

    def test_december_open_allows_stop_sized_orders_and_preserves_reserve(self):
        account = {"equity": "100447.90", "cash": "98305.94"}
        funds = shared_budget(account, 10, Decimal(0))
        for ask, distance, expected in [
            ("255.84", 30.728571428571428, "99.90"),
            ("733.94", 46.19357142857144, "190.66"),
        ]:
            sized = shared_entry_sizing(funds, Decimal(0), ask=Decimal(ask), distance=distance)
            self.assertEqual(sized["budget"], Decimal(expected))
        for cash, expected in [("1001.00", 0), ("1001.01", 1)]:
            limited = shared_budget({**account, "cash": cash}, 10, Decimal(0))
            self.assertEqual(shared_entry_sizing(limited, Decimal(0))["budget"], expected)

    def test_unsent_buy_is_recovered_but_unconfirmed_order_is_not_resent(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        previous = "ql-" + hashlib.sha256(b"paper/overnight_weekend/GPI/2026-11-20/buy/").hexdigest()[:32]
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                previous, "paper", "overnight_weekend", "GPI", "2026-11-20", "buy", "prepared",
                "0", "0", 0, "Prior signal",
            ))
        self.cycle()
        order, = self.posted
        self.assertNotEqual(order["client_order_id"], previous)
        self.assertTrue(any(row["reason"] == UNSENT for row in self.worker.view()["orders"]))

        def lookup(path):
            if path.startswith("/orders:"):
                raise ProviderRequestError.http(404)
            return self.get(path)

        self.broker.get.side_effect = lookup
        self.cycle()
        self.assertEqual(len(self.posted), 1)
        self.assertIn("Unconfirmed GPI buy", self.worker.entry_gate["detail"])

    def test_repeat_strategy_waits_until_a_new_session_after_a_closed_lot(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        with self.store.connect() as db:
            for side in ("buy", "sell"):
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    side, "paper", "overnight_weekend", "GPI", "2026-11-20", side,
                    "filled", "1", "100", 0, "Recorded lot",
                ))
        self.cycle()
        self.assertEqual(self.worker.pair_status["overnight_weekend", "GPI"]["state"], "recorded")
        self.assertFalse(self.posted)
        self.clock = "2026-12-04T20:56:00+00:00"
        self.cycle()
        order, = self.posted
        self.assertEqual((order["symbol"], order["side"]), ("GPI", "buy"))

    def test_definite_rejection_is_visible_and_does_not_block_reconciliation(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        self.broker.order.side_effect = OrderRejected("Insufficient buying power (HTTP 403).")
        self.cycle()
        order, = self.worker.view()["orders"]
        self.assertEqual(order["status"], "rejected")
        self.assertIn("Insufficient buying power", order["issue"])
        self.assertEqual(order["reason"], "Scheduled near-close entry")
        self.assertEqual([a["stage"] for a in self.worker.alerts()], ["signal", "order_rejected"])

        self.cycle()
        self.assertEqual(self.broker.order.call_count, 1)
        self.assertNotEqual(self.worker.entry_gate["state"], "orders")
        self.assertEqual(self.worker.pair_status["overnight_weekend", "GPI"]["state"], "rejected")
        self.assertFalse(any(call.args[0].startswith("/orders:") for call in self.broker.get.call_args_list))

    def test_timeout_keeps_client_order_id_until_the_broker_reports_a_fill(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        self.broker.order.side_effect = OrderUnconfirmed("The order request timed out.")
        self.cycle()
        order, = self.worker.view()["orders"]
        self.assertEqual(order["status"], "intent")
        self.assertIn("timed out", order["issue"])
        self.assertEqual([a["stage"] for a in self.worker.alerts()], ["signal", "order_unconfirmed"])

        self.fills[order["cid"]] = {"status": "filled", "filled_qty": "5", "filled_avg_price": "100"}
        self.positions = [{"symbol": "GPI", "qty": "5"}]
        self.cycle()
        filled, = self.worker.view()["orders"]
        self.assertEqual(filled["status"], "filled")
        self.assertIsNone(filled["issue"])
        self.assertEqual(self.worker.alerts()[-1]["stage"], "filled")
        self.assertEqual(self.broker.order.call_count, 1)

    def test_worker_retries_a_transient_read_and_stops_cleanly(self):
        self.worker.broker = lambda: self.broker
        check = Mock(side_effect=[ProviderRequestError.http(503), "Check complete"])
        waits = []

        def wait(seconds):
            waits.append((seconds, self.worker.entry_gate["state"], self.worker.heartbeat))
            return len(waits) == 2

        with patch.object(self.worker, "cycle", check), patch.object(self.worker.stop, "wait", wait):
            self.worker.run()
        self.assertEqual(waits[0], (20, "retrying", None))
        self.assertIsNotNone(waits[1][2])
        self.assertEqual(self.worker.view()["message"], "Stopped")
        self.assertEqual(check.call_count, 2)

    def test_worker_reports_authentication_failure_without_retrying(self):
        self.worker.broker = lambda: self.broker
        self.broker.get.side_effect = ProviderRequestError.http(401)
        with patch.object(self.worker.stop, "wait") as wait:
            self.worker.run()
        status = self.worker.view()
        self.assertEqual(status["entry_gate"]["state"], "error")
        self.assertIn("Monitoring stopped", status["message"])
        self.assertIn("credentials", status["message"])
        self.assertIsNone(status["heartbeat"])
        self.broker.get.assert_called_once_with("/account")
        self.broker.order.assert_not_called()
        wait.assert_not_called()

    def setUp(self):
        self.enterContext(patch("quantlab.machine.paper_enabled", return_value=True))
        self.store = Store(self.enterContext(temporary()))
        self.worker = PaperBasket(self.store)
        self.broker = Mock()
        self.positions = []
        self.clock = "2026-11-20T20:56:00+00:00"
        self.equity = "1000"
        self.cash = "1000"
        self.fills = {}
        self.broker.get.side_effect = self.get
        self.broker.quotes.side_effect = lambda symbols: {
            "quotes": {s: {"t": self.clock, "bp": 100, "ap": 100.01} for s in symbols}
        }
        self.broker.history.return_value = []
        self.posted = []
        self.broker.order.side_effect = self.posted.append

    def get(self, path):
        if path == "/account":
            return {"id": "paper", "equity": self.equity, "cash": self.cash}
        if path == "/clock":
            return {"is_open": True, "timestamp": self.clock}
        if path == "/positions":
            return self.positions
        if path.startswith("/orders:"):
            return self.fills[path.split("=")[1]]
        return []

    def cycle(self):
        with patch("quantlab.paper_basket.datetime", wraps=datetime) as dt:
            dt.now.return_value = datetime.fromisoformat(self.clock)
            self.worker.cycle(self.broker)

    def test_live_check_preserves_execution_order_and_decision_branch(self):
        self.cycle()
        view = activity(self.worker)
        steps = view["check"]["steps"]
        self.assertEqual([s["key"] for s in steps],
                         ["account", "ledger", "session", "positions", "data", "rules"])
        self.assertTrue(all(s["ms"] >= 0 and s["code"] for s in steps))
        decisions = [e for e in view["events"] if e["kind"] == "decision"]
        self.assertEqual(len(decisions), 6)
        for event in decisions:
            site = event["code"]
            self.assertIn("report(", site["lines"][site["line"] - site["start"]])
            self.assertEqual(event["values"]["bid"], 100)
            expected = "order" if event["strategy"].startswith("overnight_weekend") else "window"
            self.assertEqual(event["state"], expected)
        self.assertNotIn("events", activity(self.worker, view["cursor"]))

    def test_live_check_resets_steps_after_failure_and_early_return(self):
        self.broker.get.side_effect = ValueError("Offline")
        with self.assertRaisesRegex(ValueError, "Offline"):
            self.worker.cycle(self.broker)
        trace = activity(self.worker)["check"]
        self.assertTrue(trace["failed"])
        self.assertEqual([s["key"] for s in trace["steps"]], ["account"])
        self.broker.get.side_effect = lambda path: [{}] if path.startswith("/orders?") else self.get(path)
        self.cycle()
        trace = activity(self.worker)["check"]
        self.assertFalse(trace["failed"])
        self.assertEqual(trace["result"], "Waiting for existing account orders")
        self.assertEqual(trace["steps"][-1]["key"], "session")
        self.broker.quotes.assert_not_called()

    def test_live_feed_preserves_sparse_fills_and_omits_private_context(self):
        self.worker.account_id = "private-account"
        self.worker.journal("broker", "filled", symbol="SPY", filled_qty="1", fill_delta="1",
                            order_id="private-order", evidence={"entry_order": "private-order"})
        self.worker.journal("decision", "other activity", account="another-account")
        for _ in range(22):
            self.worker.journal("worker", "Checking")
        events = activity(self.worker)["events"]
        self.assertEqual(len(events), 17)
        self.assertEqual(events[-1]["values"], {"filled_qty": "1", "fill_delta": "1"})
        self.assertIsNone(events[-1]["code"])
        self.assertNotIn("private-", json.dumps(events))
        self.assertNotIn("other activity", json.dumps(events))

    def test_closed_market_journal_points_to_the_wait_branch(self):
        self.worker.broker = lambda: self.broker
        self.broker.get.side_effect = lambda path: (
            {"is_open": False, "timestamp": self.clock} if path == "/clock" else self.get(path)
        )
        with patch.object(self.worker.stop, "wait", return_value=True):
            self.worker.run()
        view = activity(self.worker)
        self.assertEqual(view["check"]["steps"][-1]["key"], "positions")
        code = view["events"][0]["code"]
        self.assertIn('return wait("closed"', code["lines"][code["line"] - code["start"]])
        self.assertIsNone(view["next_in"])
        self.broker.order.assert_not_called()

    def test_quote_age_uses_broker_time_with_bounded_clock_skew(self):
        broker_time = datetime.fromisoformat(self.clock)
        offsets = {"AAPL": 1, "AMZN": -61, "SPY": 3}
        self.broker.quotes.side_effect = lambda symbols: {
            "quotes": {
                symbol: {
                    "t": (broker_time + timedelta(seconds=offsets[symbol])).isoformat(),
                    "bp": 100,
                    "ap": 100.01,
                }
                for symbol in symbols
            }
        }
        with (
            patch("quantlab.paper_basket.datetime", wraps=datetime) as local_clock,
            patch("quantlab.paper_basket.monotonic", return_value=100),
        ):
            local_clock.now.return_value = broker_time - timedelta(seconds=5)
            self.worker.cycle(self.broker)
        self.assertEqual([o["symbol"] for o in self.posted], ["AAPL"])
        for symbol in ("AMZN", "SPY"):
            self.assertEqual(
                self.worker.pair_status["overnight_weekend", symbol]["detail"],
                "Waiting for a fresh quote",
            )

    def test_friday_allocations_pending_and_monday_exits(self):
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        self.assertTrue(all(o["notional"] == "100.00" for o in self.posted))
        self.assertEqual(self.worker.account_summary["available"], 600)
        for order in self.posted:
            self.fills[order["client_order_id"]] = {
                "status": "new",
                "filled_qty": "0",
                "filled_avg_price": None,
            }
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        for fill in self.fills.values():
            fill.update(status="filled", filled_qty="24", filled_avg_price="100")
        self.positions = [{"symbol": s, "qty": "24"} for s in SYMBOLS]
        self.worker = PaperBasket(self.store)
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        self.clock = "2026-11-23T14:30:30+00:00"
        self.cycle()
        self.assertEqual(len(self.posted), 6)
        self.assertTrue(all(o["side"] == "sell" and o["qty"] == "24" for o in self.posted[3:]))

    def test_friday_orders_stay_within_weekend_cap(self):
        self.equity = "100000"
        self.cash = "98000"
        # A fourth candidate cannot take funds reserved for a different strategy.
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        self.assertTrue(all(o["notional"] == "100.00" for o in self.posted))
        self.assertEqual(self.worker.account_summary["shared_budget"], 9000)
        self.assertEqual(self.worker.account_summary["available"], 8700)

    def test_existing_manual_holding_reduces_staged_buy_hold_room(self):
        self.equity = self.cash = "100000"
        self.worker.research_only = True
        self.worker.research_pairs = (("buy_hold", "TSM"), ("buy_hold", "AAPL"))
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "manual", "paper", "buy_hold", "GPI", "2026-11-19", "buy", "filled",
                "1", "257.89", 0, "Manual share",
            ))
        self.positions = [{"symbol": "GPI", "qty": "1"}]
        self.cycle()
        self.assertEqual([o["notional"] for o in self.posted], ["42.11"])

    def test_research_only_signal_uses_staged_symbol_and_keeps_default_sizing_cap(self):
        self.worker.research_pairs = self.worker.accept_research_pairs([{"strategy": "overnight_weekend", "symbol": "GPI"}])
        self.worker.research_only = True
        self.cycle()
        self.assertEqual([(order["symbol"], order["side"], order["notional"]) for order in self.posted],
                         [("GPI", "buy", "100.00")])

    def test_worker_alerts_distinguish_signal_submission_and_fills(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("overnight_weekend", "GPI"),)
        self.cash = "100"
        self.cycle()
        self.cycle()
        signal, = self.worker.alerts()
        self.assertEqual((signal["stage"], signal["strategy"], signal["symbol"], signal["side"]),
                         ("signal", "overnight_weekend", "GPI", "buy"))
        self.assertEqual(self.posted, [])
        self.cash = "1000"
        self.cycle()
        submitted, = self.worker.alerts(signal["id"])
        self.assertEqual(submitted["stage"], "submitted")
        cid = self.posted[0]["client_order_id"]
        self.fills[cid] = {"status": "partially_filled", "filled_qty": "5", "filled_avg_price": "100"}
        self.cycle()
        partial, = self.worker.alerts(submitted["id"])
        self.assertEqual((partial["stage"], partial["quantity"], partial["reason"]),
                         ("partial_fill", "5", "Scheduled near-close entry"))
        self.fills[cid].update(status="filled", filled_qty="24")
        self.positions = [{"symbol": "GPI", "qty": "24"}]
        self.clock = "2026-11-23T14:31:00+00:00"
        self.cycle()
        filled, exit_signal, exit_order = self.worker.alerts(partial["id"])
        self.assertEqual((filled["stage"], filled["quantity"]), ("filled", "24"))
        self.assertEqual((exit_signal["stage"], exit_signal["side"], exit_signal["reason"]),
                         ("signal", "sell", "Next available session"))
        self.assertEqual((exit_order["stage"], exit_order["side"]), ("submitted", "sell"))

    def test_buy_hold_buys_once_holds_and_does_not_replace_a_closed_lot(self):
        pair = {"strategy": "buy_hold", "symbol": "GPI"}
        self.worker.research_pairs = self.worker.accept_research_pairs([pair, pair])
        self.worker.research_only = True
        self.clock = "2026-11-20T17:00:00+00:00"
        self.cycle()
        self.assertEqual([(order["symbol"], order["side"]) for order in self.posted], [("GPI", "buy")])
        first = self.posted[0]["client_order_id"]
        self.fills[first] = {"status": "filled", "filled_qty": "24", "filled_avg_price": "100"}
        self.positions = [{"symbol": "GPI", "qty": "24"}]
        self.clock = "2026-11-23T16:30:00+00:00"
        self.cycle()
        self.assertEqual(len(self.posted), 1)
        self.assertIn("manual exit only", self.worker.pair_status["buy_hold", "GPI"]["detail"])
        self.assertEqual(self.worker.strategy_usage(), {"buy_hold": 1})
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "external-sale", "paper", "buy_hold", "GPI", "2026-11-23",
                "sell", "filled", "24", "95", 0, "Manual sale",
            ))
        self.positions = []
        restarted = PaperBasket(self.store)
        restarted.research_only = True
        restarted.research_pairs = self.worker.research_pairs
        self.worker = restarted
        self.cycle()
        self.assertEqual(len(self.posted), 1)
        self.assertEqual(self.worker.pair_status["buy_hold", "GPI"]["state"], "recorded")
        self.assertEqual(self.worker.strategy_usage(), {})
        self.assertEqual(restarted.entry_plan()[1], (("buy_hold", "GPI"),))

    def test_strategy_usage_counts_unique_active_and_held_symbols(self):
        self.worker.thread = Mock()
        self.worker.thread.is_alive.return_value = True
        self.worker.research_pairs = (("overnight_weekend", "AAPL"), ("overnight_weekend", "GPI"), ("buy_hold", "GPI"))
        with self.store.connect() as db:
            db.executemany("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                ("a", "paper", "overnight_weekend", "GPI", "2026-11-23", "buy", "filled", "1", "95", 0, "Test"),
                ("b", "paper", "buy_hold", "CRBG", "2026-11-23", "buy", "filled", "1", "95", 0, "Test"),
            ])
        usage = self.worker.strategy_usage()
        self.assertEqual((usage["overnight_weekend"], usage["buy_hold"], usage.get("opening_ema", 0)), (4, 2, 0))
        self.worker.stop.set()
        self.assertEqual(self.worker.strategy_usage(), {"overnight_weekend": 1, "buy_hold": 1})

    def test_dashboard_distinguishes_entry_scope_signal_and_market_closure(self):
        self.worker.research_only = True
        self.worker.research_pairs = (("mean_reversion", "GPI"), ("overnight_weekend", "TSM"))
        self.clock = "2026-11-20T14:31:00+00:00"
        opening = "2026-11-20T14:30:00+00:00"
        bar = Bar("GPI", opening, 100, 101, 99, 100, 250, "2026-11-19", "2026-11-20T21:00:00+00:00")
        with (
            patch.object(self.worker, "history", return_value={"GPI": [bar] * 20}),
            patch("quantlab.paper_basket.load", return_value=lambda _: None),
        ):
            self.cycle()
        view = self.worker.view()
        self.assertEqual(view["entry_pairs"], self.worker.research_pairs)
        self.assertTrue(view["market"]["is_open"])
        self.assertEqual(view["entry_gate"]["state"], "active")
        self.assertEqual({row["symbol"]: row["state"] for row in view["pairs"]},
                         {"GPI": "signal", "TSM": "window"})
        self.assertFalse(self.posted)
        self.broker.get.side_effect = lambda path: (
            {"is_open": False, "timestamp": self.clock} if path == "/clock" else self.get(path)
        )
        self.cycle()
        view = self.worker.view()
        self.assertEqual(view["entry_gate"]["state"], "closed")
        self.assertFalse(view["market"]["is_open"])

    def test_performance_tracks_partial_fills_open_loss_and_daily_fees(self):
        with self.store.connect() as db:
            for cid, strategy, side, qty, price in [
                ("buy", "profit_target", "buy", "3.5", "100"),
                ("other", "mean_reversion", "buy", "1", "90"),
                ("partial", "profit_target", "sell", "1", "105"),
            ]:
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        cid,
                        "paper",
                        strategy,
                        "AAPL",
                        "2026-11-20",
                        side,
                        "canceled" if cid == "partial" else "filled",
                        qty,
                        price,
                        0,
                        "test",
                    ),
                )
            with patch("quantlab.paper_basket.datetime", wraps=datetime) as dt:
                dt.now.return_value = datetime.fromisoformat(self.clock)
                self.worker.journal("broker", "filled", db=db, order_id="buy", filled_qty="3.5")
        self.assertIsNone(
            next(r for r in self.worker.view()["performance"] if r["strategy"] == "profit_target")[
                "net"
            ]
        )
        observed = datetime.fromisoformat(self.clock)
        with patch("quantlab.paper_basket.datetime", wraps=datetime) as dt:
            dt.now.return_value = observed + timedelta(seconds=5)
            self.worker.journal(
                "decision", "Holding", "profit_target", "AAPL",
                quote={"bp": 60, "ap": 97, "t": (observed - timedelta(seconds=1)).isoformat()},
            )
        bad = next(r for r in self.worker.view()["performance"] if r["strategy"] == "profit_target")
        self.assertIsNone(bad["holdings"][0]["mark"])
        self.assertIsNone(bad["net"])

        with patch("quantlab.paper_basket.datetime", wraps=datetime) as dt:
            dt.now.return_value = observed + timedelta(seconds=90)
            self.worker.journal(
                "decision", "Holding", "profit_target", "AAPL",
                quote={"bp": 70, "ap": 97, "t": self.clock},
            )
        stale = next(r for r in self.worker.view()["performance"] if r["strategy"] == "profit_target")
        self.assertIsNone(stale["holdings"][0]["mark"])

        with patch("quantlab.paper_basket.datetime", wraps=datetime) as dt:
            dt.now.return_value = observed + timedelta(seconds=96)
            self.worker.journal(
                "decision", "Holding", "profit_target", "AAPL",
                quote={"bp": 96, "ap": 97, "t": (observed + timedelta(seconds=91)).isoformat()},
            )
        view = self.worker.view()
        orders = {r["cid"]: r for r in view["orders"]}
        self.assertEqual(view["recent_realized_pnl"], 5)
        self.assertEqual(orders["partial"]["realized_pnl"], 5)
        self.assertIsNone(orders["buy"]["realized_pnl"])
        self.assertIsNone(orders["buy"]["executed_at"])
        self.assertTrue(orders["buy"]["observed_at"])
        rows = {r["strategy"]: r for r in view["performance"]}
        target = rows["profit_target"]
        self.assertEqual(
            (target["realized"], target["unrealized"], target["fees"], target["net"]),
            (5, -10, 0.02, -5.02),
        )
        self.assertEqual(target["holdings"][0]["qty"], "2.5")
        self.assertTrue(target["holdings"][0]["opened"])
        self.assertEqual(rows["mean_reversion"]["net"], 6)

    def test_reserved_cash_and_manual_positions(self):
        self.cash = "350.01"
        self.cycle()
        self.assertEqual(sum(Decimal(o["notional"]) for o in self.posted), Decimal(250))
        self.positions = [{"symbol": "AAPL", "qty": "1"}]
        for order in self.posted:
            self.fills[order["client_order_id"]] = {
                "status": "canceled",
                "filled_qty": "0",
                "filled_avg_price": None,
            }
        self.cycle()
        self.assertIn("on hold", self.worker.pair_status["overnight_weekend", "AAPL"]["detail"])
        self.assertTrue(any(o["symbol"] == "AMZN" for o in self.posted))

    def test_existing_position_over_shared_budget_can_exit_but_blocks_new_buys(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "existing", "paper", "overnight", "AAPL", "2026-11-19", "buy", "filled",
                "10", "100", 0, "Scheduled near-close entry",
            ))
        self.positions = [{"symbol": "AAPL", "qty": "10"}]
        self.cycle()
        self.assertEqual(self.worker.account_summary["available"], 0)
        self.assertEqual([(o["symbol"], o["side"], o["qty"]) for o in self.posted],
                         [("AAPL", "sell", "10")])

    def test_retired_intraday_entries_rejected_from_both_start_paths(self):
        from quantlab.paper_basket import RETIRED_INTRADAY

        for strategy in RETIRED_INTRADAY:
            for opts in ({"day_strategies": [strategy]},
                         {"research_pairs": [{"strategy": strategy, "symbol": "AAPL"}]}):
                with self.assertRaises(ValueError):
                    self.worker.command(dict(action="start", reserve=40, **opts))
        self.assertFalse(self.posted)

    def legacy_buy(self, strategy):
        cid = "legacy-buy"
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                       (cid, "paper", strategy, "AAPL", "2026-11-27", "buy", "intent",
                        "0", "0", 1, "Historical entry"))
        self.posted.append({"side": "buy", "client_order_id": cid})
        return cid

    def test_legacy_partial_entry_recovery(self):
        cid = self.legacy_buy("failed_breakdown")
        self.fills[cid] = dict(
            id="mock-buy", status="partially_filled", filled_qty="3", filled_avg_price="100"
        )
        self.positions = [{"symbol": "AAPL", "qty": "3"}]
        self.worker = PaperBasket(self.store)  # restart with new entries disabled
        self.clock = "2026-11-27T17:55:15+00:00"
        self.cycle()
        self.broker.cancel.assert_called_once_with("mock-buy")
        self.assertEqual(len(self.posted), 1)
        self.fills[cid].update(status="canceled", filled_qty="4")
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "other",
                    "paper",
                    "overnight",
                    "AAPL",
                    "2026-11-27",
                    "buy",
                    "filled",
                    "2",
                    "100",
                    0,
                    "overnight entry",
                ),
            )
        self.positions = [{"symbol": "AAPL", "qty": "6"}]
        self.broker.get.side_effect = lambda path: (
            [{"symbol": "SPY"}] if path == "/orders?status=open&limit=500" else self.get(path)
        )
        self.broker.quotes.side_effect = AssertionError("Scheduled liquidation needs no quote")
        self.broker.history.side_effect = AssertionError("Scheduled liquidation needs no history")
        self.cycle()
        self.assertEqual(self.posted[-1]["qty"], "4")
        sell = self.posted[-1]["client_order_id"]
        self.fills[sell] = dict(status="new", filled_qty="0", filled_avg_price=None)
        self.cycle()
        self.assertEqual(len(self.posted), 2)
        self.fills[sell].update(status="canceled", filled_qty="1.5", filled_avg_price="101")
        self.positions = [{"symbol": "AAPL", "qty": "4.5"}]
        self.worker = PaperBasket(self.store)
        self.cycle()
        self.assertEqual(self.posted[-1]["qty"], "2.5")
        self.assertNotEqual(self.posted[-1]["client_order_id"], sell)

    def test_day_order_recovery_distinguishes_unsent_from_unknown(self):
        with self.store.connect() as db:
            for symbol, status in [("AAPL", "prepared"), ("SPY", "intent")]:
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        symbol,
                        "paper",
                        "failed_breakdown",
                        symbol,
                        "2026-11-20",
                        "buy",
                        status,
                        "0",
                        "0",
                        1,
                        "entry",
                    ),
                )

        def lookup(path):
            if path.startswith("/orders:"):
                raise ProviderRequestError.http(404)
            return self.get(path)

        self.broker.get.side_effect = lookup
        result = self.worker.cycle(self.broker)
        self.assertIn("Unconfirmed SPY buy", result)
        self.assertFalse(self.posted)
        statuses = {r["cid"]: r["status"] for r in self.worker.view()["orders"]}
        self.assertEqual(statuses, {"AAPL": "canceled", "SPY": "intent"})

    def test_trailing_entry_ratchets_survives_restart_and_finishes_partial_sell(self):
        key = "opening_ema_trailing"
        cid = self.legacy_buy(key)
        orders = [{"cid": cid}]
        for order in orders:
            owned = order["cid"] == cid
            self.fills[order["cid"]] = dict(
                status="filled" if owned else "canceled",
                filled_qty="3" if owned else "0",
                filled_avg_price="100" if owned else None,
            )
        self.positions = [{"symbol": "AAPL", "qty": "3"}]
        self.clock = "2026-11-27T14:35:55+00:00"
        self.broker.quotes.side_effect = None
        self.broker.quotes.return_value = {
            "quotes": {"AAPL": {"t": "2026-11-27T14:35:10+00:00", "bp": 104, "ap": 104.01}}
        }
        self.cycle()
        self.assertIn("after the entry fill", self.worker.pair_status[key, "AAPL"]["detail"])
        for minute, bid, expected in [
            (36, 100, 98),
            (37, 102, 100),
            (38, 101, 100),
            (39, 100, 100),
        ]:
            self.clock = f"2026-11-27T14:{minute:02d}:00+00:00"
            self.broker.quotes.return_value = {
                "quotes": {"AAPL": {"t": self.clock, "bp": bid, "ap": bid + 0.01}}
            }
            self.broker.quotes.side_effect = None
            if minute == 38:
                self.worker = PaperBasket(self.store)
            self.cycle()
            with self.store.connect() as db:
                stop = db.execute(
                    "SELECT stop FROM paper_basket_trails WHERE cid=?", (cid,)
                ).fetchone()[0]
            self.assertEqual(stop, expected)
            sells = [r for r in self.posted if r["side"] == "sell"]
            self.assertEqual(len(sells), int(minute == 39))
        (sell,) = sells
        self.assertEqual(sell["qty"], "3")
        self.fills[sell["client_order_id"]] = dict(
            status="canceled", filled_qty="1", filled_avg_price="99.9"
        )
        self.positions = [{"symbol": "AAPL", "qty": "2"}]
        self.broker.quotes.side_effect = AssertionError("Triggered exit stays triggered")
        self.worker = PaperBasket(self.store)
        self.cycle()
        self.assertEqual(self.posted[-1]["qty"], "2")

    def test_trailing_target_uses_actual_fill_price(self):
        evidence = {}
        buy = dict(cid="trade", avg="200", day="2026-11-20")

        def reason(bid):
            return self.worker.exit_reason(
                "opening_ema_trailing",
                buy,
                Decimal(1),
                Decimal(bid),
                [],
                {},
                buy["day"],
                60,
                evidence,
            )

        self.assertIsNone(reason("204"))
        self.assertEqual(
            (Decimal(evidence["stop_price"]), Decimal(evidence["target_price"])),
            (Decimal(200), Decimal(210)),
        )
        self.assertEqual(reason("210"), "Observed price target")

    def test_atr_entry_distance_is_persisted_and_used_after_restart(self):
        key = "opening_ema_atr_trailing"
        buy = dict(avg="0", day="2026-11-27", cid="legacy-atr", distance=2/14)
        buy["avg"] = "103.12"
        evidence = {}
        self.worker = PaperBasket(self.store)
        self.assertIsNone(
            self.worker.exit_reason(
                key, buy, Decimal(3), Decimal("103.3"), [], {}, buy["day"], 60, evidence
            )
        )
        self.assertAlmostEqual(float(evidence["stop_price"]), 103.3 - 2 / 14)
        self.assertAlmostEqual(float(evidence["target_price"]), 103.12 + 5 / 14)
        self.assertEqual(
            self.worker.exit_reason(
                key, buy, Decimal(3), Decimal("103.14"), [], {}, buy["day"], 60
            ),
            "Observed trailing stop",
        )

    def test_fast_trade_budget_and_five_minute_exit_survive_restart(self):
        key = "fast_dollar_exit"
        buy = {"cid": self.legacy_buy(key)}
        orders = [buy]
        for order in orders:
            owned = order["cid"] == buy["cid"]
            self.fills[order["cid"]] = dict(
                status="filled" if owned else "canceled",
                filled_qty="8" if owned else "0",
                filled_avg_price="125" if owned else None,
                filled_at="2026-11-27T14:35:25+00:00" if owned else None,
            )
        self.positions = [{"symbol": "AAPL", "qty": "8"}]
        self.clock = "2026-11-27T14:36:00+00:00"
        self.broker.quotes.side_effect = lambda symbols: {
            "quotes": {"AAPL": {"t": self.clock, "bp": 125.01, "ap": 125.02}}
        }
        self.cycle()
        with self.store.connect() as db:
            row = db.execute(
                "SELECT json_extract(context,'$.evidence.gain_budget_usd'), "
                "json_extract(context,'$.evidence.loss_budget_usd') FROM worker_journal "
                "WHERE kind='decision' AND strategy=? AND symbol='AAPL' ORDER BY id DESC LIMIT 1",
                (key,),
            ).fetchone()
        self.assertEqual(tuple(map(Decimal, row)), (Decimal(2), Decimal("1.5")))
        self.worker = PaperBasket(self.store)
        self.clock = "2026-11-27T14:40:25+00:00"
        self.broker.quotes.side_effect = AssertionError("Deadline must bypass market data")
        self.broker.history.side_effect = AssertionError("Deadline must bypass bar downloads")
        self.cycle()
        (sell,) = [r for r in self.posted if r["side"] == "sell"]
        self.assertEqual((sell["symbol"], sell["qty"]), ("AAPL", "8"))
        self.assertEqual(self.worker.view()["orders"][0]["reason"], "Five-minute holding limit")

    def test_full_manual_exit_waits_for_open_order_and_uses_final_fill(self):
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    "buy",
                    "paper",
                    "profit_target",
                    "SPY",
                    "2026-11-20",
                    "buy",
                    "filled",
                    "2",
                    "100",
                    5,
                    "entry",
                ),
            )
        pending = True

        def get(path):
            if path == "/orders?status=open&limit=500":
                return [{"symbol": "SPY"}] if pending else []
            if path.startswith("/orders?status=closed"):
                return [
                    dict(client_order_id="buy", filled_at="2026-11-20T14:30:00Z"),
                    dict(
                        symbol="SPY",
                        id="sold",
                        side="sell",
                        status="filled",
                        filled_qty="2",
                        filled_avg_price="98",
                        filled_at="2026-11-20T18:00:00Z",
                    ),
                ]
            return self.get(path)

        self.broker.get.side_effect = get
        self.cycle()
        self.assertEqual(len(self.worker.view()["orders"]), 1)
        pending = False
        self.cycle()
        result = next(
            r for r in self.worker.view()["performance"] if r["strategy"] == "profit_target"
        )
        self.assertEqual(result["holdings"], [])
        self.assertEqual(result["realized"], -4)
        self.assertFalse(self.posted)

    def test_manual_sell_split_restart_and_same_session_entry_block(self):
        with self.store.connect() as db:
            for cid, strategy, qty in [("a", "mean_reversion", "1.5"), ("b", "profit_target", "2")]:
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        cid,
                        "paper",
                        strategy,
                        "AAPL",
                        "2026-11-20",
                        "buy",
                        "filled",
                        qty,
                        "100",
                        5,
                        "entry",
                    ),
                )
        self.positions = [{"symbol": "AAPL", "qty": "0.75"}]

        def get(path):
            if path.startswith("/orders?status=closed"):
                return [
                    dict(id="broker-b", client_order_id="b", filled_at="2026-11-20T14:31:00Z"),
                    dict(
                        id="manual",
                        symbol="AAPL",
                        client_order_id="app",
                        status="filled",
                        side="sell",
                        filled_qty="2.75",
                        filled_avg_price="103",
                        filled_at="2026-11-20T20:40:00Z",
                    ),
                ]
            return self.get(path)

        self.broker.get.side_effect = get
        self.cycle()
        self.worker = PaperBasket(self.store)
        self.cycle()
        self.assertFalse(any(o["symbol"] == "AAPL" for o in self.posted))
        self.assertTrue(any(o["symbol"] == "SPY" for o in self.posted))
        view = self.worker.view()
        manual = [o for o in view["orders"] if o["reason"] == "Manual/external sale"]
        self.assertEqual(
            {o["strategy"]: Decimal(o["qty"]) for o in manual},
            {"mean_reversion": Decimal("1.5"), "profit_target": Decimal("1.25")},
        )
        self.assertTrue(all(o["executed_at"].startswith("2026-11-20T20:40:00") for o in manual))
        target = next(r for r in view["performance"] if r["strategy"] == "profit_target")
        self.assertEqual(target["realized"], 3.75)
        self.assertEqual(Decimal(target["holdings"][0]["qty"]), Decimal(".75"))

    def test_intraday_and_daily_entry_and_exit(self):
        from datetime import timedelta

        from quantlab.calendars import sessions
        from quantlab.domain import Bar
        from quantlab.strategies import definition

        self.clock = "2026-11-20T14:31:00+00:00"
        now = datetime.fromisoformat(self.clock)

        def history(symbols, start, end, frame, feed, cutoff):
            rows = []
            dates = sorted(sessions("XNYS", start, end))[-26:-1]
            for symbol in symbols:
                for i in range(25):
                    price = 99.5 if i == 24 else 100
                    if frame == "5Min":
                        stamp = now.replace(minute=30) - timedelta(minutes=5 * (24 - i))
                        price = 105 if i == 24 else 100
                    else:
                        stamp = datetime.fromisoformat(dates[i] + "T14:30:00+00:00")
                    rows.append(
                        Bar(
                            symbol,
                            stamp.isoformat(),
                            price,
                            price + 0.1,
                            price - 0.1,
                            price,
                            100,
                            stamp.date().isoformat(),
                            stamp.replace(hour=21).isoformat(),
                        )
                    )
            return rows

        self.broker.history.side_effect = history
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        for o in self.posted:
            self.fills[o["client_order_id"]] = {
                "status": "canceled",
                "filled_qty": "0",
                "filled_avg_price": None,
            }
        self.clock = "2026-11-20T14:35:30+00:00"
        self.cycle()
        self.assertEqual(len(self.posted), 3)
        lot = {"avg": "100", "distance": 3, "day": "2026-11-20", "cid": "test"}
        for strategy, bid, remaining, expected in [
            ("profit_target", 101, 20, "Observed cash target"),
            ("mean_reversion", 96, 20, "Observed stop price"),
            ("opening_ema", 100, 4, "Session exit"),
        ]:
            self.assertEqual(
                self.worker.exit_reason(
                    strategy,
                    lot,
                    Decimal(5),
                    Decimal(bid),
                    [],
                    definition(strategy)["defaults"],
                    lot["day"],
                    remaining,
                ),
                expected,
            )
