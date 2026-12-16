import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import insider_exits_012 as cycle


class ExitTests(unittest.TestCase):
    def plan(self, rule, stock, lag=0, market=None):
        s = np.array(stock + [0.0] * (15 - len(stock)))
        m = s * 0 if market is None else np.array(market + [0.0] * (15 - len(market)))
        return cycle.exit_plan(rule, s, m, 0.02, 0.02, 0.1, lag)

    def test_trailing_next_open_no_future_close(self):
        for last in [-0.9, 0.9, float("nan")]:
            stock = [0.01, 0.07, 0.045, last]
            self.assertEqual(
                self.plan("relative", stock, market=[0.0] * 4), (4, True, "giveback", 3)
            )
        self.assertEqual(self.plan("relative", [0.01, 0.07, 0.045], 1)[0], 5)

    def test_relative_and_price_diverge(self):
        s = [0.08, 0.04] + [0.04] * 9
        m = [0.04, 0] + [0] * 9
        self.assertEqual(self.plan("relative", s, market=m)[0], 10)
        self.assertEqual(self.plan("price", s, market=m)[0], 3)

    def test_cannot_delay_past_close_cap(self):
        stock = [0.07] * 8 + [0.02]
        self.assertEqual(self.plan("relative", stock)[:2], (10, True))
        self.assertEqual(self.plan("relative", stock, 1)[:2], (10, False))

    def test_failure_requires_both_losses(self):
        s = [-0.01] * 5
        self.assertEqual(self.plan("failure", s)[0], 6)
        self.assertEqual(self.plan("failure", s, market=[-0.02] * 5)[0], 10)
        self.assertEqual(self.plan("failure", [0.01] * 5, market=[0.02] * 5)[0], 10)

    def test_extension_only_knows_day_nine(self):
        s = [0.0] * 8 + [0.07] + [0.08] * 6
        self.assertEqual(self.plan("extend", s), (15, False, "extended", 9))
        self.assertEqual(self.plan("extend", s[:9] + [0.0]), (11, True, "giveback", 10))
        self.assertEqual(self.plan("mature", s[:9] + [float("nan")])[0], 12)
        self.assertEqual(self.plan("incomplete", s)[0], 10)
        self.assertEqual(self.plan("incomplete", [0.0] * 8 + [0.03])[0], 12)

    def test_quarterly_excludes_unclosed_trades(self):
        def trade(day, net):
            return dict(exit=pd.Timestamp(day), net=net)

        history = {
            ("fixed", "recovery"): [trade("2025-12-01", 5)],
            ("gap", "all"): [trade("2025-12-31", 5), trade("2026-01-01", 50)],
            ("mature", "recovery"): [trade("2025-12-01", 100)],
        }
        choices, _ = cycle.select(history, "tilt")
        self.assertEqual(
            list(choices.values()), [("fixed", "recovery"), ("gap", "all"), ("gap", "all")]
        )

    def test_next_open_price_and_cap(self):
        days = pd.bdate_range("2025-01-01", periods=60)
        px = pd.DataFrame({name: 100.0 + np.arange(60) % 3 for name in "ABCDXYZ"}, index=days)
        px["SPY"] = 100.0
        opens = px.copy()
        opens.loc[days[27], "A"] = 80
        data = pd.DataFrame(
            [
                dict(
                    ticker=t,
                    signal=days[21],
                    filed=days[20],
                    relative20=-0.08,
                    recovery=True,
                    accession=t,
                    value=300000 - i,
                    matches="X Y Z",
                )
                for i, t in enumerate("ABCD")
            ]
        )
        engine = cycle.Replay(px, opens, data)
        delta, costs = engine.path("A", 22, 27, 1, True, 300)
        self.assertAlmostEqual(delta.sum() + costs, 300 * (80 / opens.A.iat[22] - 1))
        trades = engine.execute("tilt", "recovery", "fixed", "base")
        self.assertEqual([x["slot"] for x in trades], [450, 450])
        self.assertEqual(
            [x["slot"] for x in engine.execute("recovery", "recovery", "fixed", "base")], [300] * 3
        )
