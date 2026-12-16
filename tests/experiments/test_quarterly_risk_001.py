import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from quarterly_risk_001 import mark, periods, select, summarize, universe


class QuarterlyStudyTest(unittest.TestCase):
    def test_decision_only_sees_trailing_complete_members(self):
        dates = pd.bdate_range("2020-01-01", periods=129)
        prices = pd.DataFrame(100.0, index=dates, columns=list("ABCDE"))
        prices.iloc[20, 2] = np.nan
        prices.iloc[127:, 0] = np.nan
        members = pd.DataFrame(
            dict(
                ticker=list("ABCD"),
                start=[dates[0]] * 3 + [dates[1]],
                end=[dates[127], dates[126], pd.NaT, pd.NaT],
            )
        )
        self.assertEqual(list(universe(prices.iloc[:127], members)), ["A"])
        with self.assertRaises(ValueError):
            universe(prices.iloc[:126], members)

    def test_greedy_matches_direct_equal_weight_variance(self):
        x = np.random.default_rng(42).normal(0, 0.01, (127, 16))
        history = pd.DataFrame((1 + x).cumprod(axis=0))
        ret = history.pct_change().iloc[1:]
        picks = []
        for _ in range(10):
            picks.append(
                min(
                    (j for j in history if j not in picks),
                    key=lambda j: ret[picks + [j]].mean(axis=1).var(),
                )
            )
        self.assertEqual(select(history), picks)
        self.assertEqual(select(history.iloc[:, :9]), [])
        self.assertEqual(select(history * 0 + 1), list(range(10)))

    def test_failed_entry_stays_cash_and_terminal_missing_is_a_proxy(self):
        x = pd.DataFrame(dict(a=[10, 11, 12], b=[np.nan, 20, 19], c=[10, 11, np.nan]))
        net, gross, exposure = mark(x, 100)
        self.assertTrue((net.b == 0).all())
        self.assertTrue((exposure.b == 0).all())
        self.assertAlmostEqual(net.a.iloc[0], 100 / 1.0008 - 100 - 0.01)
        self.assertAlmostEqual(net.a.iloc[-1], 120 * 0.9992 / 1.0008 - 100 - 0.02)
        self.assertAlmostEqual(gross.a.iloc[-1], 20 / 1.0008)
        self.assertAlmostEqual(net.c.iloc[-1], 110 * 0.9992 / 1.0008 - 100 - 0.02)
        self.assertAlmostEqual(mark(x, 100, 2)[0].a.iloc[-1], 120 * 0.9984 / 1.0016 - 100 - 0.04)

    def test_quarter_order_and_drawdown_from_initial_cash(self):
        days = pd.to_datetime(["2020-12-31", "2021-01-04", "2021-03-31", "2021-04-01"])
        folds = list(periods(days, "2021-01-01"))
        self.assertEqual([(k, i) for k, i, _ in folds], [("2021Q1", 1), ("2021Q2", 3)])
        for _, i, dates in folds:
            self.assertLess(days[i - 1], dates[0])
        outcome = summarize(pd.Series([-60, 10, -20, 100], index=days))
        self.assertEqual(outcome["dd"], 70)
        self.assertEqual(outcome["net"], 30)
        self.assertEqual(outcome["trough"], "2021-03-31")
