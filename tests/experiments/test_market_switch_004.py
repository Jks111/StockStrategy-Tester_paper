import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from market_switch_004 import FEATURES, forecast, market, predict, short_history


class TestSwitch(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-05-02", periods=52, freq="W-FRI").strftime("%Y-%m-%d")
        rng = np.random.default_rng(42)
        self.f = pd.DataFrame(rng.normal(size=(len(dates), 5)), columns=FEATURES, index=dates)
        self.y = pd.Series(rng.normal(size=len(dates)), index=dates)

    def test_current_or_later_performance_cannot_change_pick(self):
        use, scores = forecast(self.f, self.y)
        changed = self.y.copy()
        changed.iloc[40:] = 1e6
        new, newscores = forecast(self.f, changed)
        pd.testing.assert_frame_equal(use.iloc[:41], new.iloc[:41])
        pd.testing.assert_frame_equal(scores.iloc[:41], newscores.iloc[:41])
        self.assertTrue(scores.probability.iloc[:20].isna().all())
        self.assertTrue(scores.probability.iloc[20:].between(0, 1).all())

    def test_fixed_model_never_trains_on_2026(self):
        _, s = forecast(self.f, self.y)
        _, t = forecast(self.f, self.y.where(self.y.index < "2026", 1000))
        pd.testing.assert_frame_equal(s.filter(like="fixed_"), t.filter(like="fixed_"))
        self.assertFalse(s.dollars.equals(t.dollars))

    def test_four_weeks_no_tie_or_lookahead(self):
        self.y.iloc[:6] = [2, 2, -1, -3, 10, -20]
        use, _ = forecast(self.f, self.y)
        self.assertEqual(use.recent.iloc[:7].tolist(), [False] * 5 + [True, False])
        np.testing.assert_array_equal(use.recent, short_history(self.y.to_numpy()[None, :])[0])
        with self.assertRaises(ValueError):
            forecast(self.f, self.y[::-1])

    def test_intercepts_and_flat_inputs(self):
        p, d = predict(np.ones((20, 5)), np.array([-2.0] * 5 + [4.0] * 15), np.ones(5))
        self.assertAlmostEqual(p, 0.75)
        self.assertAlmostEqual(d, 2.5)

    def test_market_universe_excludes_new_or_departed_members(self):
        dates = pd.bdate_range("2025-01-03", periods=61)
        names = ["A", "B", "C", "D", "SPY"]
        x = pd.DataFrame(100.0, index=dates, columns=names)
        x["SPY"] += np.sin(np.arange(61))
        x.loc[dates[-6], "A"] = 101.0
        x.loc[dates[-1], "B"] = 101.0
        members = pd.DataFrame(
            dict(
                ticker=names,
                start=[dates[0], dates[0], dates[1], dates[0], dates[0]],
                end=[pd.NaT, pd.NaT, pd.NaT, dates[-1], pd.NaT],
            )
        )
        info = market(x, x * 1e6, members)
        self.assertEqual(info["eligible"], 2)
        self.assertAlmostEqual(info["rotation"], -1)
        self.assertAlmostEqual(info["breadth"], 0.5)
        with self.assertRaises(ValueError):
            market(x, x.shift(freq="D"), members)
