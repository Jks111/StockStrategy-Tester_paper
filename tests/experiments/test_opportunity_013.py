import sys
import unittest
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import opportunity_013 as sim


class Fixture:
    def __init__(self):
        self.days = pd.bdate_range("2025-03-03", periods=25)
        self.weeks = {}
        self.weekends = {}
        self.events = defaultdict(list)
        self.signals = []
        self.events[0] = [sim.Trade(t, "pullback", t, 0, 9, 300, disclosed=200000) for t in "ABC"]
        self.events[5] = [sim.Trade("D", "recovery", "D", 5, 14, 450, disclosed=500000)]

    def performance(self, t, mult):
        return None, 0.0, 0.0

    def relative(self, t, k, lookback):
        self.signals.append(k)
        return {"A": -0.02, "B": -0.03, "C": 0.02}[t.uid]


class OpportunityTests(unittest.TestCase):
    def setUp(self):
        self.m = Fixture()

    def test_wait_for_cash(self):
        holdings, records = sim.replay(self.m, "shared", "fade", "base")
        trades = {t.uid: t for t in holdings}
        self.assertEqual(self.m.signals, [4, 4, 4, 4])
        self.assertEqual(trades["B"].j, 5)
        self.assertTrue(trades["B"].at_open)
        self.assertEqual((trades["D"].i, trades["D"].j, trades["D"].amount), (6, 15, 300))
        self.assertTrue(records[0]["filled"])
        slow, _ = sim.replay(self.m, "shared", "fade", "slower")
        self.assertEqual(slow[-1].i, 7)

    def test_no_switch_when_space_or_too_early(self):
        self.m.events[0].pop()
        trades, log = sim.replay(self.m, "shared", "fade", "base")
        self.assertEqual(log, [])
        self.assertEqual(trades[-1].i, 5)
        other = Fixture()
        self.assertIsNone(sim.choose_sale(other, other.events[0], 4, "fade", other.events[5][0]))
        self.assertIsNone(sim.choose_sale(other, other.events[0], 9, "fade", other.events[5][0]))

    def test_no_borrowing_against_future_exit(self):
        self.m.weeks[0] = [sim.Trade("weekly", "joint", "X", 0, 5, 7500, True)]
        trades, records = sim.replay(self.m, "shared", "lend", "base")
        self.assertFalse(records[0]["filled"])
        self.assertNotIn("D", [t.uid for t in trades])

    def test_borrowing_reduces_next_week(self):
        self.m.weeks[0] = [sim.Trade("weekly", "joint", "X", 0, 3, 7500, True)]
        self.m.weeks[6] = [sim.Trade("next", "mix", "Y", 6, 10, 7500)]
        trades, records = sim.replay(self.m, "shared", "lend", "base")
        self.assertEqual(records[0]["action"], "loan")
        self.assertEqual(trades[-1].amount, 7049)

    def test_veto_and_broad_disclosure(self):
        victim = self.m.events[0]
        self.assertIsNone(
            sim.choose_sale(
                self.m,
                victim,
                5,
                "broad",
                sim.Trade("E", "pullback", "E", 5, 14, 300, disclosed=499999),
            )
        )
        self.assertEqual(
            sim.choose_sale(
                self.m,
                victim,
                5,
                "broad",
                sim.Trade("E", "pullback", "E", 5, 14, 300, disclosed=500000),
            ).uid,
            "B",
        )
        trades, _ = sim.replay(self.m, "shared", "fade", "base", veto="D")
        self.assertEqual(trades, victim)

    def test_walk_forward(self):
        dates = pd.to_datetime(["2025-12-31", "2026-01-01", "2026-04-01"])
        daily = {
            p: pd.DataFrame({"net": values}, index=dates)
            for p, values in [("hold", [0, 0, 0]), ("fade", [0, 10, -20])]
        }
        self.assertEqual(list(sim.select(daily).values()), ["hold", "fade", "hold"])
