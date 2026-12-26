import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import risk_032 as sim
import score_032 as score


class RiskTests(unittest.TestCase):
    def test_pairwise_complete_history(self):
        x = np.arange(60, dtype=float)
        df = pd.DataFrame(dict(X=x, Y=x * 2, Z=-x, F=0.0, G=x))
        df.loc[:19, "Y"] = np.nan
        df.loc[:20, "G"] = np.nan
        peers = sim.correlated(df, ["X", "Y", "F"])
        self.assertEqual(peers["X"], {"Y"})
        self.assertEqual(peers["Y"], {"X"})
        self.assertFalse(peers["F"])

    def test_confirmations_compare_full_baskets(self):
        a, b, c = {"X", "Y", "Z"}, {"X", "Y", "W"}, {"X", "Q", "N"}
        self.assertEqual(sim.overlap([a]), 1)
        self.assertEqual(sim.overlap([a, a]), 1)
        self.assertEqual(sim.overlap([a, b]), 1.75)
        self.assertEqual(sim.overlap([a, b, c]), 2.5)
        self.assertEqual(sim.multiplier("CE", 1.5, 1.75), 1.5)
        self.assertEqual(sim.multiplier("E", 1.5, 1.75), 1.75)
        self.assertEqual(sim.multiplier("C", 1.5, 1), 1.5)
        self.assertEqual(sim.multiplier("", 1, 1), 2.5)

    def test_trailing_loss_scaling(self):
        self.assertEqual(sim.protection([]), 1)
        self.assertEqual(sim.protection([dict(equity=9650)]), 0.65)
        self.assertEqual(sim.protection([dict(equity=9400)]), 0.45)
        self.assertEqual(sim.protection([dict(equity=11000)] + [dict(equity=9400)] * 20), 1)

    def test_reserved_costs_and_simultaneous_limits(self):
        m = SimpleNamespace(
            regime32={0: 2.5},
            distinct32={(0, "X"): 2.5},
            factors={},
            diverse32=set(),
            alone32=set(),
            peers32={(0, "X"): {"Y"}},
            sector32={(0, "X"): 2000},
            days=[pd.Timestamp("2025-01-02")],
            sectors={2025: {"X": "tech", "Y": "bank", "Z": "tech"}},
        )
        replay = sim.Replay(m, "AB", "base", [0])
        replay.i, replay.day = 0, "2025-01-02"
        replay.shadow = [
            SimpleNamespace(ticker=k, amount=v) for k, v in [("X", 600), ("Y", 1200), ("Z", 1000)]
        ]
        self.assertEqual(replay.goal("X", 500, True, "mix", True), 400)
        replay.rules = "A"
        self.assertEqual(replay.goal("X", 500, True, "mix", True), 700)
        replay.rules = ""
        self.assertEqual(replay.goal("X", 500, True, "mix", True), 1000)

    def test_thresholds_are_inclusive_except_profit(self):
        cases = pd.DataFrame(
            dict(
                net=[3000, 3001, 3001, 3001, 1, 1],
                use=[50, 60, 49, 50, 52, 61],
                dd=[1200, 1200, 1200, 1201, 1199, 100],
                period=["all"] * 4 + ["2025", "2026"],
            )
        )
        self.assertEqual(
            score.path_test(cases.net, cases.use, cases.dd, cases.period).tolist(),
            [False, True, False, False, True, False],
        )

    def test_identical_series_have_no_drawdown_improvement(self):
        df = pd.DataFrame(
            [
                dict(label=k, case="base", second=0, w1=-50, w2=25, w3=-10, w4=42)
                for k in ("control", "A")
            ]
        )
        r = score.resample_drawdowns(df, ["control", "A"])
        self.assertEqual(r.dd_lower.tolist(), [0, 0])
        self.assertEqual(r.probability.tolist(), [0, 0])
