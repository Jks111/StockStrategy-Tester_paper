import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import agreement_021 as study


def leg(arm, ticker, amount=300):
    return SimpleNamespace(arm=arm, ticker=ticker, amount=amount)


class AgreementTests(unittest.TestCase):
    def setUp(self):
        self.plans = [
            leg("a", "A"),
            leg("a", "B"),
            leg("b", "A"),
            leg("b", "C"),
            leg("c", "C"),
            leg("c", "A"),
        ]

    def test_vote_count_and_cloned_baskets(self):
        raw, unique = study.votes(self.plans)
        self.assertEqual(raw, {"A": 3, "B": 1, "C": 2})
        self.assertEqual(unique, {"A": 2, "B": 1, "C": 1})
        with self.assertRaises(ValueError):
            study.votes(self.plans + [leg("a", "B")])

    def test_budgets_are_set_before_opening_data(self):
        for label in study.LABELS:
            amounts = study.size(self.plans, label)
            for i in [0, 2, 4]:
                total = sum(amounts[i : i + 2])
                self.assertTrue(599.98 <= total <= 600)
        self.assertEqual(study.size(self.plans, "shared50")[:2], [360, 240])
        self.assertEqual(study.size(self.plans, "graded")[2:4], [327.27, 272.72])
        self.assertLess(study.size(self.plans, "single25")[0], 300)

    def test_one_stock_one_vote_group_even_if_only_one_of_two_legs_fills(self):
        m = SimpleNamespace(
            weeks={0: [leg("a", "X"), leg("b", "X"), leg("a", "Y")]},
            dates=["2025-01-06", "2025-01-10"],
            ends={0: 1},
            closes={"X": [99, 110], "Y": [99, 105]},
            opens={"X": [100], "Y": [100]},
            market18={(0, "X"): SimpleNamespace(ratio=1)},
        )
        orders = pd.DataFrame(
            dict(
                day=[m.dates[0]] * 3,
                arm=["a", "b", "a"],
                symbol=["X", "X", "Y"],
                status=["filled", "budget", "no_open"],
                execution=[100, None, None],
            )
        )
        trades = pd.DataFrame([dict(entry=m.dates[0], arm="joint", ticker="X", amount=200, net=6)])
        orders.loc[0, "arm"] = "joint"
        m.weeks[0][0].arm = "joint"
        picks = study.selections(m, orders, trades)
        self.assertEqual(len(picks), 2)
        self.assertEqual(picks.votes.tolist(), [2, 1])
        self.assertEqual(picks.filled.tolist(), [True, False])
        self.assertEqual(picks.actual.iloc[0], 3)
        self.assertAlmostEqual(
            picks.same_exit.iloc[0], 100 * (1.1 * 0.9992 / 1.0008 - 1 - 0.02 / 300)
        )

    def test_2026_does_not_influence_selection(self):
        rows = []
        for case in ["double", "base"]:
            for period in study.PERIODS:
                for i, label in enumerate(study.LABELS):
                    net = i if period == "2025" else 10 - i
                    rows.append(
                        dict(
                            case=case,
                            period=period,
                            label=label,
                            net=net,
                            delta=1,
                            no_best=1,
                            drawdown=100,
                        )
                    )
        self.assertEqual(study.screen(pd.DataFrame(rows)).selected.unique().tolist(), ["graded"])
