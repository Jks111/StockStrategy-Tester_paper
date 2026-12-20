import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import coordination_023 as study
from test_coordination_022 import leg, market


class CoordinationTests(unittest.TestCase):
    def replay(self, flags, favorable=True):
        plans = [
            leg("adaptive", "X", 500),
            leg("adaptive", "Y", 500),
            leg("mix", "X", 400),
            leg("joint", "X", 400),
        ]
        x = market([(60, 100, 25)], [(61, 100, 25), (81, 99.5, 25)])
        y = market([(120, 100.2, 20)], [(121, 100.2, 20)], first=100.1)
        data = SimpleNamespace(
            weeks={0: plans},
            dates=["2026-03-02"],
            market18={(0, "X"): x, (0, "Y"): y},
            regime={0: (True, favorable)},
            ranks={},
        )
        r = study.Replay(data, flags, "base")
        r.i = 0
        r.primary()
        return r

    def test_complete_grid(self):
        self.assertEqual(len(set(study.VARIANTS)), 31)
        self.assertIn("ABCDE", study.VARIANTS)
        self.assertEqual(study.VARIANTS[:5], list("ABCDE"))

    def test_hybrid_overrides_both_momentum_decisions(self):
        old = self.replay("")
        new = self.replay("A")
        self.assertEqual([x["decision"] for x in old.attempts], [80, 120])
        self.assertEqual([x["decision"] for x in new.attempts], [60, 120])
        self.assertEqual([x["discount"] for x in old.attempts], [20, 0])
        self.assertEqual([x["discount"] for x in new.attempts], [0, 20])
        self.assertEqual(new.attempts[1]["status"], "expired")

    def test_aggregate_headroom_accounts_for_holdings_and_all_slots(self):
        self.assertEqual(self.replay("B").attempts[0]["amount"], 1500)
        self.assertEqual(self.replay("ABCDE").attempts[0]["amount"], 1500)
        plans = [leg("mix", "X"), leg("joint", "X"), leg("mix", "Y"), leg("joint", "Z")]
        sizes = [600, 600, 200, 200]
        room = study.room(plans, sizes, [leg("other", "X", 70)])
        study.parent.move_cash(
            plans,
            dict(X=3, Y=1, Z=1),
            sizes.copy(),
            sizes,
            {"X"},
            {"Y", "Z"},
            headroom=room,
        )
        self.assertEqual(sizes, [800, 630, 0, 170])
        self.assertEqual(study.room(plans, sizes, [leg("other", "X", 250)])["X"], 0)

    def test_market_scaling_and_available_cash(self):
        self.assertEqual(self.replay("D").attempts[0]["amount"], 1800)
        self.assertEqual(self.replay("D", False).attempts[0]["amount"], 1550)
        self.assertEqual(self.replay("C").attempts[0]["discount"], 10)
        self.assertEqual(study.discount(3, 0.02, 3749), 15)
        self.assertEqual(study.discount(1, 0.03, 3750), 25)
        self.assertEqual(study.discount(1, 0.12, 0), 40)
        self.assertEqual(study.discount(4, 0.01, 4000), 5)

    def test_correlation_uses_only_prior_returns_and_minimum_history(self):
        a = np.tile([1.0, -1.0, 1.0, -1.0], 16)
        b = np.tile([1.0, 1.0, -1.0, -1.0], 16)
        frame = pd.DataFrame(dict(stock=a, low=b, high=-a, missing=b.copy()))
        frame.loc[:15, "missing"] = np.nan
        names = ["low", "missing", "high"]
        expected = {"low": 0.0}
        self.assertEqual(study.correlations(frame, 60, ("stock",), names), expected)
        frame.loc[60:, :] = 99999
        self.assertEqual(study.correlations(frame, 60, ("stock",), names), expected)
        self.assertFalse(study.correlations(frame, 60, (), names))
        self.assertFalse(study.correlations(frame, 49, ("stock",), names))

    def test_complement_uses_sip_open_for_price_conversion(self):
        book = market([(960, 100, 10)], [(961, 99, 10)])
        book.start, book.deadline = 960, 1200
        book.closes = {15: 100}
        data = SimpleNamespace(dates=["2026-03-02"], market18={(0, "X"): book}, ranks={})
        r = study.Replay(data, "E", "base")
        r.i, r.scores = 0, {"X": -0.12}
        minute, ratio = r.candidate_fill("X", 500, {0: {"o": 99}})
        self.assertEqual(minute, 16)
        self.assertAlmostEqual(ratio, 1.0008)
        self.assertEqual(r.logs[0]["correlation"], -0.12)
