import json
import sys
import unittest
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from test_research import temporary

from quantlab.data.providers import ProviderRequestError
from quantlab.paper_basket import (
    DEFAULT_RESERVE,
    EXIT_ONLY,
    MAX_SIZING_EQUITY,
    STRATEGY_LIMITS,
    Broker,
    OrderRejected,
    PaperBasket,
)
from quantlab.storage import Store
from quantlab.weekly_execution import next_wait, warm_names
from quantlab.worker_weekly import (
    FOLLOW,
    JOINT,
    MIX,
    START,
    Weekly,
    make_plan,
    week_dates,
    weekly_members,
)


class WeeklyPaperTest(unittest.TestCase):
    def setUp(self):
        self.store = Store(self.enterContext(temporary()))
        self.folder = self.store.root / "weekly-paper"
        self.folder.mkdir()
        (self.folder / "members.json").write_text("{}")
        self.peers = list("BCDEFGHI")
        groups = [
            ("A", "B", self.peers),
            ("J", "K", list("KLMNOPQR")),
            ("S", "T", list("TUVWXYZ") + ["ZZ"]),
        ]
        decision = (groups, list("AJSUVX"), list("BKTLMP"), list("ABCDEFGHIJKLMNOPQRST"))
        plan = make_plan(START, decision, "test")
        (self.folder / f"{START}.json").write_text(json.dumps(plan))
        self.worker = PaperBasket(self.store)
        self.broker = Mock()
        self.stamp = "2026-12-14T14:31:20+00:00"
        self.positions = Counter()
        self.orders = []
        self.broker.order.side_effect = self.orders.append
        self.broker.get.side_effect = self.get
        self.broker.quotes.side_effect = lambda names: {
            "quotes": {s: dict(t=self.stamp, bp=99, ap=100) for s in names}
        }
        self.broker.history.side_effect = self.history
        self.equity = 100000
        self.blocked = set()

    def history(self, names, start, end, frame, feed, **kwargs):
        if frame == "1Min":
            self.assertEqual((start, end, feed, kwargs["adjustment"]), (START, START, "iex", "raw"))
            return [SimpleNamespace(symbol=s, session=START, time=START+"T14:30:00Z", open=100)
                    for s in names]
        if feed != "sip":
            return []
        return [
            SimpleNamespace(
                symbol=s, session=day, close=90 if day == START and s in "ABCDEFGHI" else 100
            )
            for s in names
            for day in ("2026-12-11", START)
            if start <= day <= end
        ]

    def get(self, path):
        if path == "/account":
            return dict(id="test", equity=str(self.equity), cash=str(self.equity))
        if path == "/clock":
            return dict(is_open=True, timestamp=self.stamp)
        if path.startswith("/assets/"):
            return dict(status="active", tradable=True, fractionable=path[8:] not in self.blocked)
        if path == "/positions":
            return [dict(symbol=s, qty=str(q)) for s, q in self.positions.items()]
        if path.startswith("/orders:"):
            return dict(status="filled", filled_qty="1", filled_avg_price="108.20")
        return []

    def settle(self):
        for order in self.orders:
            self.positions[order["symbol"]] += 1 if order["side"] == "buy" else -1
        self.orders.clear()
        self.worker.cycle(self.broker)

    def test_weekly_and_adaptive_request_alpaca_share_classes_without_changing_sec_members(self):
        config = self.folder / "members.json"
        source = {"BF-B": START, "BRK-B": START, "AAPL": START}
        config.write_text(json.dumps(source))
        expected = {"BF.B": START, "BRK.B": START, "AAPL": START}
        self.assertEqual(weekly_members(config), expected)
        first = "2026-12-21"
        weekly = self.worker.weekly
        with patch("quantlab.worker_weekly.lookback", return_value=[START]), patch(
            "quantlab.worker_weekly.prices", side_effect=ValueError("test cutoff")
        ) as prices:
            with self.assertRaisesRegex(ValueError, "test cutoff"):
                weekly.prepare(self.broker, first, None)
            self.assertEqual(prices.call_args.args[1], sorted([*expected, "SPY"]))
        weekly.plan = {"entry": first, "picks": {}}
        weekly.adaptive = True
        with patch("quantlab.worker_adaptive.read_plan", return_value={}), patch(
            "quantlab.worker_adaptive.prepare", return_value={"choice": "vote", "books": {"vote": ["BF.B"]}}
        ) as prepare:
            weekly.attach_adaptive(first, self.broker)
            self.assertEqual(prepare.call_args.args[4], expected)
        self.assertEqual(json.loads(config.read_text()), source)
        config.write_text(json.dumps({**source, "BF.B": first}))
        with self.assertRaisesRegex(ValueError, "Conflicting membership"):
            weekly_members(config)

    def test_portfolio_limits_and_retired_staging(self):
        self.assertEqual(MAX_SIZING_EQUITY, 10_000)
        reserve = MAX_SIZING_EQUITY * DEFAULT_RESERVE / 100
        self.assertEqual(sum(STRATEGY_LIMITS.values()) + reserve, MAX_SIZING_EQUITY)
        for strategy in EXIT_ONLY:
            with self.assertRaises(ValueError):
                self.worker.accept_research_pairs([dict(strategy=strategy, symbol="SPY")])

    def test_over_budget_migration_only_releases_confirmed_sales(self):
        with self.store.connect() as db:
            for symbol in ("AAPL", "AMZN", "SPY", "GPI"):
                self.positions[symbol] = 1
                manual = symbol == "GPI"
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    "legacy-" + symbol, "test", "buy_hold" if manual else "overnight", symbol,
                    "2026-12-10", "buy", "filled", "1", "257.89" if manual else "9975", 0, "legacy",
                ))
        self.worker.cycle(self.broker)
        self.assertEqual(sorted((o["side"], o["symbol"]) for o in self.orders),
                         [("sell", s) for s in ("AAPL", "AMZN", "SPY")])
        self.assertEqual(self.worker.account_summary["available"], 0)
        self.settle()
        self.assertEqual(self.positions["GPI"], 1)
        self.assertEqual(self.worker.account_summary["invested"], 257.89)
        self.assertEqual(len(self.orders), 18)
        self.assertTrue(all(o["side"] == "buy" for o in self.orders))
        self.assertEqual(sum(float(o["notional"]) for o in self.orders), 4500)

    def test_three_books_shared_ownership_restart_and_scheduled_exit(self):
        self.worker.cycle(self.broker)
        self.assertEqual(self.worker.trial_seed[0], "test")
        self.assertFalse(self.worker.trial_seed[1]["already_started"])
        self.assertEqual(self.worker.trial_seed[1]["available"], 450000)
        self.assertEqual(len(self.orders), 18)
        self.assertTrue(all(o["side"] == "buy" for o in self.orders))
        self.assertEqual(Counter(o["notional"] for o in self.orders), {"200.00": 6, "250.00": 6, "300.00": 6})
        self.assertEqual(len({o["client_order_id"] for o in self.orders}), 18)
        self.settle()
        self.assertEqual(self.positions["B"], 3)
        self.assertFalse(self.orders)
        self.worker = PaperBasket(self.store)
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)
        self.stamp = "2026-12-15T14:30:05+00:00"
        self.worker.cycle(self.broker)
        self.assertEqual({o["symbol"] for o in self.orders}, {"A", "B"})
        self.assertTrue(all(o["side"] == "sell" and o["qty"] == "1" for o in self.orders))
        self.settle()
        self.assertEqual(self.positions["B"], 2)
        self.assertFalse(self.orders)
        self.stamp = "2026-12-18T20:56:00+00:00"
        self.worker.cycle(self.broker)
        weekly = [o for o in self.orders if o["side"] == "sell"]
        self.assertEqual(len(weekly), 16)
        self.assertTrue(all(o["position_intent"] == "sell_to_close" for o in weekly))
        self.assertFalse(self.worker.view()["monthly_strategy"]["enabled"])

    def test_observer_failure_cannot_change_paper_orders(self):
        with patch("quantlab.paper_basket.weekly_watch.snapshot", side_effect=ValueError("broken")):
            self.worker.cycle(self.broker)
        self.assertIsNone(self.worker.trial_seed)
        self.assertEqual(len(self.orders), 18)
        self.assertTrue(all(o["limit_price"] == "101.00" for o in self.orders))
        self.assertEqual(sum(float(o["notional"]) for o in self.orders), 4500)

    def test_no_late_buys_and_research_only(self):
        self.stamp = "2026-12-14T14:35:00+00:00"
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)
        self.worker.research_only = True
        self.stamp = "2026-12-14T14:32:01+00:00"
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)

    def test_caps_and_fractionability(self):
        self.equity = 500
        self.blocked.add("B")
        self.worker.cycle(self.broker)
        self.assertTrue(self.orders)
        self.assertNotIn("B", [o["symbol"] for o in self.orders])
        self.assertLessEqual(sum(float(o["notional"]) for o in self.orders), 450)
        self.assertLessEqual(max(float(o["notional"]) for o in self.orders), 50)

    def test_wait_for_completed_open_bar_then_recheck_band_and_enforce_limit(self):
        self.stamp = START + "T14:30:59Z"
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)
        self.assertFalse(any(c.args[3] == "1Min" for c in self.broker.history.call_args_list))
        self.stamp = START + "T14:32:00Z"
        asks = {"A": 101.01, "J": 98.99, "S": 99, "B": 101}
        self.broker.quotes.side_effect = lambda symbols: {"quotes": {
            s: dict(t=self.stamp, bp=98, ap=asks.get(s, 100)) for s in symbols
        }}
        self.worker.cycle(self.broker)
        placed = {o["symbol"] for o in self.orders}
        self.assertTrue({"B", "S"} <= placed)
        self.assertFalse({"A", "J"} & placed)
        self.assertTrue(all(o["limit_price"] == "101.00" and o["type"] == "limit"
                            and o["time_in_force"] == "day" for o in self.orders))
        asks.clear()
        self.stamp = START + "T14:34:20Z"
        self.settle()
        self.assertEqual({o["symbol"] for o in self.orders}, {"A", "J"})

    def test_time_spent_writing_intent_cannot_extend_the_entry_window(self):
        self.stamp = START + "T14:34:59Z"
        journal = self.worker.journal
        with patch("quantlab.paper_basket.monotonic", return_value=100) as clock:
            def slow_write(kind, *args, **kwargs):
                if kind == "intent":
                    clock.return_value += 2
                return journal(kind, *args, **kwargs)
            self.worker.journal = slow_write
            self.worker.cycle(self.broker)
        self.assertFalse(self.orders)
        with self.store.connect() as db:
            self.assertEqual([r[0] for r in db.execute("SELECT status FROM paper_basket_orders")], ["canceled"])

    def test_open_never_uses_later_or_wrong_day_bars(self):
        def missing(*args, **kwargs):
            bars = self.history(*args, **kwargs)
            if args[3] == "1Min":
                for bar in bars:
                    if bar.symbol == "A":
                        bar.time = START + "T14:31:00Z"
                    elif bar.symbol == "B":
                        bar.session = "2026-12-11"
                    else:
                        bar.open = 0
            return bars
        self.broker.history.side_effect = missing
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)

    def test_partial_exit_releases_only_confirmed_room_and_keeps_same_symbol_blocked(self):
        self.stamp = START + "T14:32:00Z"
        self.positions["B"] = 88
        with self.store.connect() as db:
            for cid, side, status, qty in [("prior","buy","filled","100"), ("pending","sell","new","0")]:
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    cid, "test", "overnight", "B", "2026-12-10", side, status, qty, "100", 0, "test",
                ))
        extra = []
        def get(path):
            if path.startswith("/orders:"):
                return dict(id="order1", status="partially_filled", filled_qty="12", filled_avg_price="101")
            if path.startswith("/orders?status=open"):
                return [dict(client_order_id="pending", symbol="B", side="sell"), *extra]
            return self.get(path)
        self.broker.get.side_effect = get
        for order in [dict(symbol="Q",side="buy"), dict(symbol="Q"), dict(symbol="Q",side="sell")]:
            extra[:] = [order]
            self.worker.cycle(self.broker)
            self.assertFalse(self.orders)
        extra.clear()
        self.worker.cycle(self.broker)
        self.assertEqual(self.worker.account_summary["invested"], 8800)
        self.assertEqual(sum(float(o["notional"]) for o in self.orders), 200)
        self.assertTrue(all(o["symbol"] != "B" for o in self.orders))
        self.assertEqual(self.worker.account_summary["available"], 0)
        self.assertEqual(self.worker.pair_status[FOLLOW, "B"]["state"], "blocked")

    def test_cancel_only_unfilled_weekly_remainder_at_deadline(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "partial", "test", FOLLOW, "B", START, "buy", "new", "0", "0", 0, "test",
            ))
        self.broker.get.side_effect = lambda path: (
            dict(id="order1", status="partially_filled", filled_qty="1", filled_avg_price="100")
            if path.startswith("/orders:") else self.get(path))
        self.stamp = START + "T14:34:50Z"
        self.worker.cycle(self.broker)
        self.broker.cancel.assert_not_called()
        self.stamp = START + "T14:35:00Z"
        self.worker.cycle(self.broker)
        self.broker.cancel.assert_called_once_with("order1")
        self.assertEqual(self.worker.account_summary["invested"], 100)
        self.assertFalse(self.orders)

    def pending_weekly(self, partial=False):
        order = dict(id="broker1", client_order_id="weekly1", symbol="B", side="buy",
                     status="partially_filled" if partial else "new", type="limit", time_in_force="day",
                     notional="250.00", limit_price="101.00", qty=None, filled_qty="1" if partial else "0",
                     filled_avg_price="100.00" if partial else None)
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "weekly1", "test", FOLLOW, "B", START, "buy", "intent", "0", "0", 0, "test",
            ))
        self.worker.account_id = "test"
        self.worker.journal("intent","weekly",FOLLOW,"B",order_id="weekly1",side="buy",
                            notional="250",limit_price="101")
        if partial:
            self.positions["B"]=1
        opened=[order.copy()]
        def get(path):
            if path.startswith("/orders:"):
                return order
            if path.startswith("/orders?status=open"):
                return opened
            return self.get(path)
        self.broker.get.side_effect=get
        return order,opened

    def test_known_weekly_buy_keeps_its_cash_and_symbol_reserved(self):
        self.pending_weekly()
        self.worker.cycle(self.broker)
        self.assertEqual(self.worker.account_summary["reserved_pending"],250)
        self.assertEqual(len(self.orders),15)
        self.assertFalse(any(o["symbol"]=="B" for o in self.orders))
        self.assertEqual(self.worker.account_summary["available"],9000-250-3750)
        self.assertIsNone(self.worker.trial_seed)

    def test_partial_weekly_fill_reserves_remainder_across_restart(self):
        self.pending_weekly(partial=True)
        self.worker=PaperBasket(self.store)
        self.equity=1000
        self.worker.cycle(self.broker)
        self.assertEqual(self.worker.account_summary["reserved_pending"],150)
        self.assertEqual(self.worker.account_summary["invested"],100)
        self.assertEqual(sum(float(o["notional"]) for o in self.orders),650)
        self.assertFalse(any(o["symbol"]=="B" for o in self.orders))

    def test_open_sale_and_weekly_buy_allow_only_already_funded_other_symbols(self):
        _, opened = self.pending_weekly()
        self.positions["A"] = 85
        with self.store.connect() as db:
            for cid, side, status, qty in [("prior","buy","filled","100"), ("pending","sell","new","0")]:
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    cid, "test", "overnight", "A", "2026-12-10", side, status, qty, "100", 0, "test",
                ))
        sale = dict(id="sale1", client_order_id="pending", symbol="A", side="sell",
                    status="partially_filled", filled_qty="15", filled_avg_price="101")
        opened.append(sale)
        other = self.broker.get.side_effect
        self.broker.get.side_effect = lambda path: sale if path.endswith("=pending") else other(path)
        self.worker.cycle(self.broker)
        self.assertEqual(self.worker.account_summary["invested"], 8500)
        self.assertEqual(self.worker.account_summary["reserved_pending"], 250)
        self.assertEqual(sum(float(o["notional"]) for o in self.orders), 250)
        self.assertTrue(all(o["symbol"] not in ("A", "B") for o in self.orders))
        self.assertEqual(sum(c.args[0] == "/clock" for c in self.broker.get.call_args_list), 1)

    def test_ambiguous_buy_still_stops_entries(self):
        order,opened=self.pending_weekly()
        for records in ([], [dict(order,filled_qty="1")], [dict(order,notional="300")],
                        [dict(order,id="different")], [order,order], [order,dict(symbol="A",side="buy")]):
            opened[:]=records
            self.worker.cycle(self.broker)
            self.assertFalse(self.orders)
        opened[:]=[order]
        order["limit_price"]="102.00"
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)

    def test_exchange_aligned_cadence_and_prewarm(self):
        opening=datetime.fromisoformat(START+"T14:30:00+00:00")
        for offset,expected in [(-40,10),(-23,3),(58,2),(61,4),(300,5),(315,17)]:
            self.assertEqual(next_wait(opening+timedelta(seconds=offset),3,True,20), expected)
        self.assertEqual(next_wait(opening+timedelta(days=1),3,True,20),17)
        self.assertEqual(next_wait(opening,3,False,20),17)
        self.assertEqual(next_wait(datetime.fromisoformat("2027-01-19T14:31:02+00:00"),3,True,20),3)
        names=warm_names(self.worker.weekly,START,opening-timedelta(minutes=2))
        self.assertEqual(len(names),4)
        self.worker.weekly.assets.update(dict.fromkeys(names,True))
        self.assertFalse(set(names)&set(warm_names(self.worker.weekly,START,opening-timedelta(minutes=1))))
        self.assertEqual(warm_names(self.worker.weekly,START,opening),[])

    def offline_broker(self):
        # The in-memory double subclasses Broker to exercise its batched read path.
        self.enterContext(patch("quantlab.machine.paper_enabled", return_value=True))

        class FakeBroker(Broker):
            def __init__(inner):
                inner.get=Mock(side_effect=self.get)
                inner.order=self.orders.append
                inner.quotes=self.broker.quotes
                inner.history=self.broker.history
        broker = FakeBroker()
        broker.cancel = Mock()
        return broker

    def test_batch_and_concurrent_reads_with_local_broker(self):
        broker = self.offline_broker()
        self.worker.cycle(broker)
        self.assertEqual(len(self.orders),18)
        rows=[dict(o,id="broker"+str(i),status="new",filled_qty="0",filled_avg_price=None)
              for i,o in enumerate(self.orders)]
        broker.get.side_effect=lambda path:rows if path.startswith("/orders?") else self.get(path)
        self.orders.clear()
        self.worker.cycle(broker)
        self.assertFalse(self.orders)
        self.assertEqual(self.worker.account_summary["reserved_pending"],4500)
        self.assertEqual(sum(call.args[0].startswith("/orders?status=all") for call in broker.get.call_args_list),1)
        self.assertFalse(any(call.args[0].startswith("/orders:") for call in broker.get.call_args_list))

    def test_batch_timeout_at_cutoff_cancels_all_confirmed_entries(self):
        broker = self.offline_broker()
        self.worker.cycle(broker)
        orders = {o["client_order_id"]: dict(o, id=str(i), status="new", filled_qty="0",
                                           filled_avg_price=None) for i, o in enumerate(self.orders)}
        self.orders.clear()

        def read(path):
            if path.startswith("/orders?status=all"):
                raise ProviderRequestError("timeout", retryable=True)
            if path.startswith("/orders:"):
                return orders[path.split("=")[-1]]
            if path.startswith("/orders?status=open"):
                return list(orders.values())
            return self.get(path)

        broker.get.side_effect = read
        self.stamp = START + "T14:35:01Z"
        self.worker.cycle(broker)
        self.assertCountEqual([c.args[0] for c in broker.cancel.call_args_list], map(str, range(18)))
        self.assertFalse(self.orders)

    def test_failed_batch_and_unconfirmed_orders_allow_unrelated_scheduled_exit(self):
        broker = self.offline_broker()
        self.stamp = "2026-12-18T20:59:49Z"
        with self.store.connect() as db:
            for symbol, status in [("B", "filled"), ("X", "new"), ("Y", "new")]:
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    symbol, "test", FOLLOW, symbol, START, "buy", status,
                    "1" if symbol == "B" else "0", "100" if symbol == "B" else "0", 0, "test",
                ))
        self.positions["B"] = 1

        def read(path):
            if path.startswith(("/orders?status=all", "/orders:")):
                raise ProviderRequestError("timeout", retryable=True)
            return self.get(path)

        broker.get.side_effect = read
        self.worker.cycle(broker)
        self.assertEqual([(o["symbol"], o["side"], o["qty"]) for o in self.orders], [("B", "sell", "1")])
        broker.cancel.assert_not_called()

    def test_regressing_terminal_fill_freezes_entries_until_direct_confirmation(self):
        broker = self.offline_broker()
        order, opened = self.pending_weekly(partial=True)
        other = dict(order, id="two", client_order_id="weekly2", status="new", symbol="K",
                     filled_qty="0", filled_avg_price=None)
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "weekly2", "test", FOLLOW, "K", START, "buy", "intent", "0", "0", 0, "test",
            ))
            for s in "CDEFGHIJ":
                symbol = "SYM" + s
                self.positions[symbol] = 10
                db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    "held" + s, "test", "buy_hold", symbol, "2026-12-10", "buy", "filled",
                    "10", "100", 0, "test",
                ))
        self.worker.journal("intent", "weekly", FOLLOW, "K", order_id="weekly2", side="buy",
                            notional="250", limit_price="101")
        batch = [order, other]
        opened[:] = [other]
        direct = dict(order, status="canceled", filled_qty="0", filled_avg_price=None)

        def read(path):
            if path.startswith("/orders?status=all"):
                return batch
            if path.startswith("/orders?status=open"):
                return opened
            if path.endswith("=weekly1"):
                return direct
            return self.get(path)

        broker.get.side_effect = read
        self.worker.ledger(broker, "test")
        batch[0] = direct.copy()
        self.worker.cycle(broker)
        self.assertFalse(self.orders)
        self.assertEqual(self.worker.account_summary["invested"], 8100)
        with self.store.connect() as db:
            row = db.execute("SELECT status,qty,avg FROM paper_basket_orders WHERE cid='weekly1'").fetchone()
            self.assertEqual(tuple(row), ("partially_filled", "1", "100.00"))
        self.worker = PaperBasket(self.store)
        direct.update(filled_qty="1", filled_avg_price="100.00")
        self.worker.cycle(broker)
        self.assertEqual(self.worker.account_summary["reserved_pending"], 250)
        self.assertEqual(sum(float(o["notional"]) for o in self.orders), 650)

    def test_open_refreshes_both_eligibility_changes_and_retries_restricted_stock(self):
        self.blocked.add("A")
        self.broker.get.side_effect = lambda p: (
            dict(is_open=False, timestamp=START+"T14:28:00Z", next_open=START+"T14:30:00Z")
            if p == "/clock" else self.get(p))
        self.worker.cycle(self.broker)
        self.assertFalse(self.worker.weekly.assets["A"])
        self.assertTrue(self.worker.weekly.assets["B"])
        self.blocked = {"B"}
        self.broker.get.side_effect = self.get
        self.stamp = START+"T14:30:05Z"
        self.worker.cycle(self.broker)
        self.assertTrue(self.worker.weekly.assets["A"])
        self.assertFalse(self.worker.weekly.assets["B"])
        self.stamp = START+"T14:31:05Z"
        self.worker.cycle(self.broker)
        self.assertEqual(sum(o["symbol"] == "A" for o in self.orders), 2)
        self.assertFalse(any(o["symbol"] == "B" for o in self.orders))
        self.blocked.clear()
        self.settle()
        self.assertEqual([o["symbol"] for o in self.orders], ["B"] * 3)

    def test_direct_sell_regression_cannot_reopen_sold_shares(self):
        with self.store.connect() as db:
            db.execute("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                "exit", "test", FOLLOW, "B", START, "sell", "partially_filled", "2", "100", 0, "test",
            ))
        for bad in ("1", "NaN", "-1", None):
            self.broker.get.side_effect = None
            self.broker.get.return_value = dict(status="canceled", filled_qty=bad, filled_avg_price="100")
            row, = self.worker.ledger(self.broker, "test")
            self.assertTrue(row["unconfirmed"])
            self.assertEqual((row["status"], row["qty"]), ("partially_filled", "2"))
        self.broker.get.return_value = dict(status="filled", filled_qty="3", filled_avg_price="101")
        row, = self.worker.ledger(self.broker, "test")
        self.assertEqual((row["status"], row["qty"]), ("filled", "3"))

    def test_rejection_invalidates_cached_eligibility(self):
        self.broker.order.side_effect = OrderRejected("fixture")
        self.worker.cycle(self.broker)
        symbol = self.broker.order.call_args.args[0]["symbol"]
        self.assertNotIn(symbol, self.worker.weekly.assets)

    def test_holidays_and_old_lots(self):
        self.assertEqual(week_dates("2026-12-21")[-1], "2026-12-24")
        self.assertEqual(week_dates("2027-01-18")[0], "2027-01-19")
        weekly = Weekly(self.store.root)
        for strategy in (FOLLOW, MIX, JOINT):
            self.assertTrue(weekly.exit(strategy, "B", START, "2026-12-21", 390))
            self.assertFalse(weekly.exit(strategy, "B", START, "2026-12-18", 6))

    def test_adaptive_isolated_paper_book(self):
        from quantlab.worker_weekly import ADAPTIVE

        folder = self.folder / "adaptive"
        folder.mkdir()
        plan = dict(
            entry=START,
            signal="2026-12-11",
            source="test",
            choice="vote",
            books=dict(pairs=list("ABJKST"), vote=list("ABCDUV")),
            history=[
                dict(week=w, vote=1, pairs=0)
                for w in ["2026-11-20", "2026-11-27", "2026-12-04", "2026-12-11"]
            ],
        )
        path = folder / f"{START}.json"
        path.write_text(json.dumps(plan))
        self.worker = PaperBasket(self.store)
        self.worker.cycle(self.broker)
        self.assertEqual(len(self.orders), 24)
        self.assertEqual(len({o["client_order_id"] for o in self.orders}), 24)
        self.assertEqual(Counter(o["notional"] for o in self.orders),
                         {"200.00": 6, "250.00": 6, "300.00": 6, "500.00": 6})
        self.assertEqual(self.worker.account_summary["available"], 1500)
        self.settle()
        self.worker = PaperBasket(self.store)
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)
        self.assertEqual(self.worker.view()["weekly"]["plan"]["picks"][ADAPTIVE], list("ABCDUV"))
        self.stamp = "2026-12-15T14:30:05+00:00"
        self.worker.cycle(self.broker)
        self.assertEqual(len(self.orders), 2)
        self.settle()
        self.stamp = "2026-12-18T20:56:00+00:00"
        self.worker.cycle(self.broker)
        self.assertEqual(sum(o["side"] == "sell" for o in self.orders), 22)
        plan["choice"] = "pairs"
        path.write_text(json.dumps(plan))
        weekly = Weekly(self.store.root)
        self.assertEqual(len(weekly.plan["picks"]), 3)
        self.assertTrue(weekly.view(False)["issue"])
