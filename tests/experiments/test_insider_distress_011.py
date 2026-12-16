import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import insider_distress_011 as cycle


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-01-02", periods=90)

    def inputs(self, events):
        return pd.DataFrame(
            [
                dict(
                    signal=self.days[day],
                    filed=self.days[day - 1],
                    ticker=ticker,
                    value=1000000 - i,
                    accession=str(i),
                    recovery=flag,
                    persistent=False,
                    matches="W X Y Z",
                )
                for i, (day, ticker, flag) in enumerate(events)
            ]
        )

    def test_solvency(self):
        self.assertTrue(cycle.safeguards(1, 1, np.nan, False))
        self.assertTrue(cycle.safeguards(1, -1, 1, False))
        self.assertFalse(cycle.safeguards(np.nan, 1, 1, False))
        self.assertFalse(cycle.safeguards(-1, 1, 1, False))
        self.assertFalse(cycle.safeguards(1, 1, 1, True))
        self.assertFalse(cycle.safeguards(1, -1, 0.99, False))

    def test_volume_is_past_only(self):
        p = pd.Series(np.arange(90, dtype=float) + 10)
        v = pd.Series(1.0, index=p.index)
        p.iloc[49] = 40
        v.iloc[49] = 2
        before = cycle.selloff(p, v, 49)
        self.assertEqual(before[1], 2)
        p.iloc[50:] = 0
        v.iloc[50:] = 1e6
        self.assertEqual(before, cycle.selloff(p, v, 49))

    def test_short_lag_and_revisions(self):
        table = pd.DataFrame(
            dict(
                symbolCode=["A"] * 3,
                settlementDate=self.days[[29, 30, 31]],
                daysToCoverQuantity=[2, 4, 8],
                revisionFlag=[None, "R", None],
            )
        )
        self.assertEqual(cycle.lagged_short(table, "A", self.days, 41)["days_to_cover"], 2)
        self.assertEqual(cycle.lagged_short(table, "A", self.days, 42)["days_to_cover"], 8)
        self.assertTrue(np.isnan(cycle.lagged_short(table, "B", self.days, 42)["days_to_cover"]))

    def test_priority_and_cash(self):
        data = self.inputs(
            [
                (1, "A", False),
                (1, "B", False),
                (1, "C", False),
                (1, "D", True),
                (10, "E", True),
                (11, "F", True),
            ]
        )
        trades = cycle.allocate(data, "tilt", self.days)
        self.assertEqual(
            [(t["ticker"], t["slot"]) for t in trades],
            [("D", 450), ("A", 300), ("B", 150), ("F", 450)],
        )
        self.assertEqual(trades[0]["entry"], self.days[2])
        self.assertEqual(trades[0]["exit"], self.days[11])
        self.assertEqual(len(set(t["match"] for t in trades[:3])), 3)

    def test_reserve_and_duplicate(self):
        data = self.inputs(
            [(1, "A", False), (1, "B", False), (1, "C", False), (2, "A", True), (3, "D", True)]
        )
        trades = cycle.allocate(data, "reserve", self.days)
        self.assertEqual([x["ticker"] for x in trades], ["A", "B", "D"])
        self.assertEqual(len(cycle.allocate(data, "recovery", self.days)), 2)

    def test_switch_preserves_exit(self):
        data = self.inputs([(61, "A", True), (64, "A", True), (65, "B", False)])
        policies = {pd.Period("2025Q1"): "extend", pd.Period("2025Q2"): "tilt"}
        trades = cycle.allocate(data, "quarterly", self.days, policies=policies)
        self.assertEqual([x["policy"] for x in trades], ["extend", "tilt"])
        self.assertEqual(trades[0]["end"], 81)
