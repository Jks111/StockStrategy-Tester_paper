import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import scaling_031 as sim
import score_031 as score


class ScalingTests(unittest.TestCase):
    def test_confirmations_have_exactly_three_mutually_exclusive_sizes(self):
        self.assertEqual(len(set(sim.VARIANTS)), 63)
        for k in sim.VARIANTS:
            self.assertLessEqual(len(set(k) & sim.MULT.keys()), 1)
        for flag, expected in [("A", 450), ("F", 600), ("G", 750)]:
            self.assertEqual(sim.size(300, flag, True, False, 1), expected)
            self.assertEqual(sim.size(300, flag, False, False, 1), 300)
        self.assertEqual(sim.size(600, "G", True, True, 1), 1000)
        self.assertEqual(sim.size(600, "GB", True, True, 1), 1500)
        self.assertEqual(sim.size(600, "GB", True, False, 1), 1000)
        self.assertEqual(sim.size(600, "B", True, True, 1), 900)
        self.assertEqual(sim.size(600, "FBC", True, True, 0.75), 900)

    def test_sector_filter_uses_previous_close_and_regime(self):
        days = pd.date_range("2025-01-02", periods=8)
        prices = pd.DataFrame({"X": [100] * 6 + [101, 70], "Y": [100] * 6 + [99, 130]}, index=days)
        members = pd.DataFrame({"ticker": ["X", "Y"], "start": days[0], "end": pd.NaT})
        market = SimpleNamespace(
            days=days[-1:],
            dates=["today"],
            sectors={2025: {"X": "a", "Y": "b"}},
            reserve30=[
                [(SimpleNamespace(symbol=s, sector=k), 1, 2) for s, k in [("X", "a"), ("Y", "b")]]
            ],
        )
        self.assertEqual(
            list(sim.sector_filter(market, prices, members, {"today": True})), [(0, "X")]
        )
        self.assertFalse(list(sim.sector_filter(market, prices, members, {"today": False})))

    def test_confidence_has_no_same_day_or_other_regime_feedback(self):
        # Both sets of entries close on c, so neither group can influence c itself.
        trades = pd.DataFrame(
            [
                dict(arm="mix", entry=d, exit="c", net=n, amount=100)
                for d, n in [("a", 1), ("b", -2)]
                for _ in range(6)
            ]
        )
        trend = dict(a=True, b=False, c=True, d=True, e=False)
        scores = list(sim.confidence(trend, trades, trend, {}))
        self.assertEqual([(r["day"], r["factor"]) for r in scores], [("d", 1.5), ("e", 0.75)])

    def test_confidence_window_and_cold_start(self):
        rows = [dict(arm="rotation", symbol="X", entry="a", exit="a", net=-50, amount=100)]
        rows.extend(
            dict(arm="rotation", symbol=str(k), entry="a", exit="b", net=1, amount=100)
            for k in range(12)
        )
        trend = dict(a=True, b=True, c=True)
        groups = {("a", r["symbol"]): "older" for r in rows}
        scores = list(sim.confidence(trend, pd.DataFrame(rows), trend, groups))
        self.assertEqual([(x["n"], x["factor"]) for x in scores], [(1, 1), (12, 1.5)])

    def test_progressive_quote_requires_real_bid_cost_and_open_guards(self):
        def limit(bid, ask, start=0):
            anchor = "2025-01-02T15:00:00Z"
            book = sim.base.ex.Series([(anchor, bid, ask, 100, 100)], anchor, 1)
            return sim.add_limit(book, 100, start, 100)

        self.assertIsNone(limit(100.2, 100.3))
        self.assertIsNone(limit(100.99, 101.01))
        self.assertIsNone(limit(100.3, 100.31, 5))
        self.assertEqual(limit(100.3, 100.31), 100.36)

    def test_flexible_caps_never_release_account_or_group_reserves(self):
        lot = SimpleNamespace(arm="mix", ticker="X", amount=1300)
        args = ("adaptive", "X", str, 1500, [lot], 8000)
        self.assertEqual(sim.base.maximum(*args), 700)
        self.assertEqual(sim.base.maximum(*args, order_cap=1500, ticker_cap=2500), 1200)
        extra = SimpleNamespace(arm="followers", ticker="Y", amount=6000)
        self.assertEqual(
            sim.base.maximum(
                "adaptive", "X", str, 1500, [lot, extra], 2700, order_cap=1500, ticker_cap=2500
            ),
            200,
        )

    def test_pair_counts_across_multiplier_grid(self):
        data = pd.DataFrame(
            [
                dict(label=k, period="all", net=0, dd=0, sd=0, random_net=0, use=0)
                for k in sim.LABELS
            ]
        )
        pairs = score.comparisons(data)
        self.assertEqual(pairs.pairs.tolist(), [16, 16, 16, 32, 32, 32, 32])
        self.assertEqual(pairs.net.sum(), 0)
