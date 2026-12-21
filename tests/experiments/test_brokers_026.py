import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import brokers_026 as study
from fees_026 import BROKERS, regulatory

alpaca, ibkr, euro, usd, tradier = BROKERS


class BrokerTests(unittest.TestCase):
    def test_sell_fee_changes(self):
        for day, sec, taf in [
            ("2025-05-13", 27.8, 0.83),
            ("2025-05-14", 0, 0.83),
            ("2026-04-03", 0, 0.98),
            ("2026-04-04", 20.60, 0.98),
            ("2026-10-01", 20.60, 0),
        ]:
            self.assertEqual(regulatory(day, 1_000_000, 5000), (sec, taf))
        self.assertEqual(regulatory("2025-02-01", 1, 0.2), (0.01, 0.01))
        self.assertEqual(regulatory("2025-02-01", 1, 999999)[1], 8.30)

    def test_fee_legs(self):
        for b in BROKERS:
            fees = b.fees("2025-02-05", 200, 3, False, 0.0008)
            self.assertEqual(fees["sec"] + fees["taf"], 0)
            self.assertEqual(fees["fx"], 0.30 if b == euro else 0)
            self.assertEqual(fees["friction"], 0.16)
            self.assertEqual(fees["commission"], 0.35 if b == ibkr else 0)
        self.assertEqual(ibkr.fees("2026-05-12", 8, 1, True, 0)["commission"], 0.08)
        self.assertEqual(tradier.funding(10000, True), 70)
        self.assertEqual(usd.funding(10000), 15)
        self.assertEqual(alpaca.funding(10000), 40)

    def test_data_plans(self):
        self.assertEqual([b.monthly(True, "base") for b in BROKERS], [99, 4.5, 99, 99, 10])
        self.assertEqual([b.monthly(False, "base") for b in BROKERS], [0, 0, 0, 0, 10])
        self.assertEqual([b.monthly(True, "shared_data") for b in BROKERS], [0, 0, 0, 0, 10])

    def test_sizing(self):
        for b in BROKERS:
            q = study.position_size(b, 250, 300, "joint")
            self.assertEqual(q == 0, b.whole)
            self.assertLessEqual(q * 300, 250)
            self.assertEqual(study.position_size(b, 140, 50, "rotation"), 0)
        self.assertEqual(euro.quantity(100, 300), 0.3333)
        self.assertEqual(tradier.quantity(300, 100.01), 2)

    def test_same_exit_pooling(self):
        plans = [SimpleNamespace(arm=a) for a in ["adaptive", "joint", "mix"]]
        groups = list(study.weekly_groups(plans, [0, 1, 2], [500, 200, 300], True))
        self.assertEqual([(a, s) for a, s, _ in groups], [("basket", 800), ("joint", 200)])
        self.assertEqual(len(list(study.weekly_groups(plans, [0, 1, 2], [1, 1, 1], False))), 3)

    def test_outstanding_orders_and_deadline(self):
        r = study.Replay(None, euro, False, "base")
        r.day, r.closed, r.i = "2026-04-10", set(), 0
        r.unsettled = r.next_limit = 0
        r.reset_shadow()
        self.assertIsNone(r.reserve("mix", "SPY", 500, 30, 60, 300))
        for k in range(2):
            row, _ = r.reserve("mix", "AAA", 1000, 30, 60, 300)
            self.assertEqual(row["send"], 60 + 2 * k)
        self.assertIsNone(r.reserve("mix", "AAA", 200, 30, 60, 300))
        self.assertIsNone(r.reserve("mix", "BBB", 200, 30, 61, 65))
        self.assertEqual(r.orders[-1]["status"], "late")
        self.assertLess(r.available, 8000)
        self.assertEqual(r.cash, 10000)

    def test_manual_reserve_and_shared_cap(self):
        self.assertEqual(study.maximum("mix", "AAA", None, 650, [], 2600), 100)
        t = SimpleNamespace(arm="recovery", ticker="BBB", amount=750)
        self.assertEqual(study.maximum("mean", "AAA", None, 300, [t], 9100), 150)

    def test_unthrottled_sleeve_does_not_inherit_later_poll(self):
        r = study.Replay(None, alpaca, False, "base")
        r.day, r.closed, r.i = "2026-04-10", set(), 0
        r.unsettled = 0
        r.next_limit = 220
        r.reset_shadow()
        row, _ = r.reserve("pullback", "AAA", 300, 30, 60, 120)
        self.assertEqual(row["send"], 60)

    def test_whole_share_sale_separates_adjustments(self):
        day = "2026-04-10"
        rows = [(day + "T14:00:00Z", 50, 51, 2, 2)]
        book = study.ex.Series(rows, rows[0][0], 1)
        m = SimpleNamespace(
            extra={(day, 1, "AAA"): (None, book)},
            dates=[day],
            opens={"AAA": [101]},
            raw_open={(day, "AAA"): 100},
        )
        r = study.Replay(m, ibkr, False, "base")
        r.day, r.closed, r.i, r.unsettled = day, set(), 0, 0
        r.live = [study.Lot("mean", "AAA", 0, 0, 100, 2, 2, 1, 1, 50, 0)]
        r.exit(r.live.copy())
        self.assertEqual(r.trades[0]["exit_qty"], 2)
        self.assertEqual(r.trades[0]["proceeds"], 100)
        self.assertAlmostEqual(r.trades[0]["adjustment"], 1)
        self.assertFalse(r.trades[0]["fallback"])

    def test_market_order_delayed_depth_uses_offer(self):
        day = "2026-03-05"
        # Valid for sizing, insufficient depth at arrival, then a later valid offer.
        rows = [
            (day + f"T14:31:{sec:02}Z", 99, ask, 100, size)
            for sec, ask, size in [(0, 100, 1), (2, 100.25, 50)]
        ]
        book = study.ex.Series(rows, day + "T14:31:00Z", 1)
        m = SimpleNamespace(
            extra={(day, 1, "AAA"): (book, None)},
            opens={"AAA": [100]},
            raw_open={(day, "AAA"): 100},
        )
        r = study.Replay(m, alpaca, False, "base")
        r.day, r.closed, r.i = day, set(), 0
        r.unsettled = r.next_limit = r.invested = 0
        r.reset_shadow()
        self.assertTrue(r.single("mean", "AAA", 300, 1, 1, 1))
        self.assertEqual(r.live[0].price, 100.25)
        self.assertAlmostEqual(r.live[0].amount, 300, places=5)
