import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from weekly_peers_002 import choose, drawdown, exit_index, fills, week


class WeeklyPeerTest(unittest.TestCase):
    def test_exit_requires_both_and_fills_next_open(self):
        peers = list("ABCDEFGH")
        data = pd.DataFrame(0.0, index=range(5), columns=["L", *peers])
        data.loc[0, peers] = -1
        data.loc[1, "L"] = -1
        data.loc[2, ["L", *peers[:5]]] = -1
        self.assertEqual(exit_index(data, "L", peers), 3)
        self.assertIsNone(exit_index(data.iloc[:3], "L", peers))
        data.iloc[3:] = 1e6
        self.assertEqual(exit_index(data, "L", peers), 3)

    def test_gap_and_double_costs(self):
        op = np.array([100, 90, 120], dtype=float)
        cl = np.array([98, 150, 180], dtype=float)
        daily, values, costs = fills(op, cl, 100, 1)
        self.assertAlmostEqual(daily.sum(), 90 * 0.9992 / 1.0008 - 100 - 0.02)
        self.assertAlmostEqual(daily.sum() + costs, -10 / 1.0008)
        self.assertEqual(values[-1], 0)
        self.assertEqual(daily[-1], 0)
        self.assertAlmostEqual(drawdown(daily), -daily.sum())
        self.assertAlmostEqual(
            fills(op, cl, 100, mult=2, delay=True)[0].sum(),
            100 * 180 * 0.9984 / (98 * 1.0016) - 100 - 0.04,
        )
        op[0] = np.nan
        with self.assertRaises(ValueError):
            fills(op, cl, 100)

    def test_signal_filters_members_and_history(self):
        names = list("ABCDEFGHIJKLM") + ["SPY", "GOOG"]
        idx = pd.bdate_range("2025-01-02", periods=64)
        rng = np.random.default_rng(42)
        px = pd.DataFrame(
            (1 + rng.normal(0, 0.01, (64, len(names)))).cumprod(axis=0), index=idx, columns=names
        )
        vol = px * 1e8
        members = pd.DataFrame(dict(ticker=names, start=idx[0], end=pd.NaT))
        members.loc[0, "start"] = idx[1]
        members.loc[1, "end"] = idx[-1]
        vol.loc[idx[2], "C"] = 0
        self.assertEqual(list(choose(px, vol, members)[3].index), list("DEFGHIJKLM"))
        with self.assertRaises(ValueError):
            choose(px.iloc[1:], vol.iloc[1:], members)

    def test_insufficient_groups_skip(self):
        self.assertIsNone(week(None, None, None, ([("A", "B", [])], [], [], None)))
