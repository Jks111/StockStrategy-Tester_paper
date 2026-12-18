import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.paper_basket import PaperBasket
from quantlab.storage import Store
from quantlab.worker_daily import build
from quantlab.worker_performance import performance
from quantlab.worker_returns import periods


class WorkerReturnsTests(unittest.TestCase):
    def setUp(self):
        store = Store(self.enterContext(tempfile.TemporaryDirectory()))
        PaperBasket(store)
        self.db = self.enterContext(store.connect())

    def order(self, cid, day, side, qty, price, account="paper"):
        self.db.execute(
            "INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (cid, account, "buy_hold", "XYZ", day, side, "filled", str(qty), str(price), 0, "Test"),
        )

    def event(self, stamp, kind, symbol="XYZ", **context):
        self.db.execute(
            "INSERT INTO worker_journal(time,kind,strategy,symbol,message,context) VALUES (?,?,?,?,?,?)",
            (stamp, kind, "buy_hold", symbol, "Test", json.dumps(context)),
        )

    def bid(self, day, price, account="paper", symbol="XYZ"):
        # A broker-validated quote can be slightly ahead of the machine's clock.
        self.event(day + "T20:59:00+00:00", "decision", symbol, account=account,
                   quote={"bp": price, "ap": price + .01, "t": day + "T20:59:03Z"},
                   evidence={"quote_age_seconds": 0.3})

    def test_rollover_excludes_prior_gains_and_reconciles_partial_sale(self):
        self.order("old", "2026-12-10", "buy", 3, 100)
        self.bid("2026-12-11", 120)
        self.order("trim", "2026-12-14", "sell", 1, 125)
        self.bid("2026-12-14", 117)
        self.bid("2026-12-15", 119)
        self.order("other", "2026-12-15", "buy", 50, 900, "other")
        self.bid("2026-12-16", 800, "other")
        report = periods(self.db, "paper", "2026-12-14", "2026-12-16")
        version = report["version"]
        self.assertEqual((version["start"], version["capital"]), ("2026-12-14", 10000))
        self.assertEqual(version["opening_dates"], ["2026-12-11"])
        self.assertEqual(version["closing_dates"], ["2026-12-15"])
        self.assertEqual((version["realized"], version["open_change"]), (25, -22))
        self.assertAlmostEqual(version["net"], 2.98)
        self.assertEqual([p["worker"] for p in version["history"]], [0, -1.02, 2.98, 2.98])
        week = report["week"]
        self.assertEqual(week["end"], "2026-12-16")
        self.assertEqual([row["net"] for row in week["days"]], [-1.02, 4, 0])
        self.assertEqual(week["net"], version["net"])
        rows, _ = performance(self.db, "paper", ["buy_hold"], ["XYZ"])
        self.assertEqual(rows[0]["unrealized"], 38)

    def test_spy_holds_fixed_fractional_shares_even_when_viewing_an_older_week(self):
        self.bid("2026-12-10", 590, symbol="SPY")
        self.bid("2026-12-11", 600, symbol="SPY")
        self.bid("2026-12-12", 200, "other", "SPY")
        self.bid("2026-12-14", 594, symbol="SPY")
        self.bid("2026-12-15", 603, symbol="SPY")
        self.bid("2026-12-16", 800, "other", "SPY")
        self.bid("2026-12-17", 900, symbol="SPY")
        v = periods(self.db, "paper", "2026-12-08", "2026-12-16")["version"]
        history = v["history"]
        self.assertEqual([p["day"] for p in history], [None, "2026-12-14", "2026-12-15", "2026-12-16"])
        self.assertEqual([p["spy"] for p in history], [0, -100, 50, 50])
        self.assertEqual(history[0]["spy_price"], 600)
        self.assertEqual(history[0]["spy_asof"], "2026-12-11")
        self.assertEqual(history[-1]["spy_asof"], "2026-12-15")
        self.assertEqual(history[-1]["worker"], v["net"])

    def test_missing_prices_leave_gaps_and_do_not_shift_the_baseline(self):
        self.order("new", "2026-12-14", "buy", 1, 100)
        self.bid("2026-12-14", 600, symbol="SPY")
        self.bid("2026-12-15", 603, symbol="SPY")
        self.bid("2026-12-15", 104)
        v = periods(self.db, "paper", "2026-12-15", "2026-12-15")["version"]
        self.assertEqual([p["spy"] for p in v["history"]], [None, None, None])
        self.assertEqual([p["worker"] for p in v["history"]], [0, None, 3.99])
        self.assertEqual(v["history"][-1]["worker"], v["net"])

    def test_repeated_fill_observations_and_helsinki_week_boundary(self):
        self.order("partial", "2026-12-13", "buy", 2, 105)
        for stamp, qty, price in (("21:59", "1", "100"), ("22:02", "2", "105"), ("22:03", "2", "105")):
            self.event(f"2026-12-13T{stamp}:00+00:00", "broker", order_id="partial",
                       filled_qty=qty, average_fill=price)
        self.event("2026-12-13T21:59:50+00:00", "decision",
                   quote={"bp": 108, "ap": 109, "t": "2026-12-13T21:59:49Z"})
        self.bid("2026-12-14", 100)
        self.order("exit", "2026-12-15", "sell", 2, 96)
        report = periods(self.db, "paper", "2026-12-13", "2026-12-15")
        self.assertEqual((report["week"]["start"], report["week"]["end"]), ("2026-12-07", "2026-12-13"))
        self.assertEqual(report["week"]["buys"], 1)
        self.assertAlmostEqual(report["week"]["net"], 7.99)
        self.assertEqual(report["version"]["buys"], 1)
        self.assertAlmostEqual(report["version"]["net"], -26.03)
        current = periods(self.db, "paper", "2026-12-15", "2026-12-15")["week"]
        for row in current["days"]:
            daily = build(self.db, "paper", row["start"], "test")["summary"]
            self.assertAlmostEqual(row["realized"] - row["fees"], daily["net"])
        self.assertAlmostEqual(sum(row["net"] for row in current["days"]), current["net"])

    def test_missing_opening_bid_and_pre_entry_quote_do_not_imply_zero(self):
        self.bid("2026-12-09", 105)
        self.order("old", "2026-12-10", "buy", 1, 100)
        self.bid("2026-12-15", 110)
        result = periods(self.db, "paper", "2026-12-15", "2026-12-15")
        self.assertIsNone(result["version"]["net"])
        self.assertIsNone(result["week"]["net"])
        self.assertEqual(result["version"]["realized"], 0)
        self.assertIsNone(periods(self.db, "paper", "2026-12-10", "2026-12-11")["version"])
        with self.assertRaises(ValueError):
            periods(self.db, "paper", "2026-12-16", "2026-12-15")
