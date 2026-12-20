import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import coordination_022 as study
from test_retries_019 import market


def leg(arm, symbol, amount=300):
    return SimpleNamespace(arm=arm, ticker=symbol, amount=amount, j=4, at_open=False)


def replay(plans, books, mode="select", rule="move"):
    data = SimpleNamespace(
        weeks={0: plans}, dates=["2026-03-02"], market18={(0, k): v for k, v in books.items()}
    )
    r = study.Replay(data, mode, rule, "base")
    r.i = 0
    r.primary()
    return r


class AgreementPricingTests(unittest.TestCase):
    def setUp(self):
        self.plans = [leg("mix", "X"), leg("mix", "Y"), leg("joint", "X"), leg("adaptive", "X")]

    def test_sizes_and_identical_baskets(self):
        self.assertEqual(study.targets(self.plans, "priority")[1], [360, 240, 300, 300])
        self.assertEqual(study.targets(self.plans, "cut50")[1], [400, 200, 300, 300])
        counts, sizes = study.targets(self.plans, "distinct")
        self.assertEqual(counts["X"], 2)
        self.assertEqual(sizes, [333.33, 266.66, 300, 300])
        self.assertEqual(study.targets(self.plans, "move", {"X"})[1], [600, 0, 300, 300])
        self.assertEqual(study.targets(self.plans, "combined", set())[1], [0, 0, 0, 0])

    def test_recipient_cap_and_per_basket_conservation(self):
        plans = [leg("mix", "X", 900), leg("mix", "Y", 500), leg("joint", "Z", 300)]
        initial = [t.amount for t in plans]
        sizes = initial.copy()
        delta = study.move_cash(plans, dict(X=3, Y=1, Z=1), initial, sizes, {"X"}, {"Y", "Z"})
        self.assertEqual((delta, sizes), (100, [1000, 400, 300]))
        self.assertEqual(initial, [900, 500, 300])

    def test_late_quote_gets_only_remaining_dollars(self):
        x = market([(80, 100, 20)], [(81, 99.5, 20)])
        y = market([(100, 100, 20)], [(101, 99.5, 20)])
        r = replay(self.plans, dict(X=x, Y=y))
        self.assertEqual(
            [(t["symbol"], t["amount"]) for t in r.attempts], [("X", 1050), ("Y", 150)]
        )
        self.assertEqual(sum(t.amount for t in r.live), 1200)
        self.assertEqual(sum(t["change"] for t in r.transfers), 0)
        self.assertAlmostEqual(r.cash, 8799.96)

    def test_pending_order_never_lends_and_depth_covers_all_slots(self):
        x = market([(80, 100, 20)], [(81, 99.5, 10)])
        y = market([(100, 100, 20)], [(101, 99.5, 20)])
        r = replay(self.plans, dict(X=x, Y=y))
        self.assertEqual(r.attempts[0]["status"], "expired")
        self.assertEqual([t.amount for t in r.live], [150])
        y = market([(80, 100, 20)], [])
        x = market([(160, 100, 20)], [(161, 99.5, 20)])
        r = replay(self.plans, dict(X=x, Y=y))
        self.assertFalse(r.transfers)
        self.assertEqual(sum(t.amount for t in r.live), 900)
        self.assertFalse(replay(self.plans, dict(X=x, Y=y), "cap").live)

    def test_discount_wait_is_not_treated_as_spare_cash(self):
        x = market([(60, 100.2, 20)], [(61, 100.2, 20)], first=100.1)
        y = market([(60, 100, 20)], [(81, 99.5, 20)])
        r = replay(self.plans, dict(X=x, Y=y))
        self.assertFalse(r.transfers)
        self.assertEqual(
            [(t["decision"], t["limit_price"]) for t in r.attempts], [(60, 101), (80, 99.8)]
        )

    def test_selection_only_uses_2025_and_checks_utilization(self):
        rows = []
        for case in ("base", "double"):
            for p in study.previous.PERIODS:
                for k, label in enumerate([study.BASE, "a", "b", "c"]):
                    rows.append(
                        dict(
                            label=label,
                            case=case,
                            period=p,
                            drawdown=100,
                            delta=1,
                            no_best=1,
                            net=k if p == "2025" else 10 - k,
                            utilization=40 + k if k < 3 else 40,
                        )
                    )
        intervals = pd.DataFrame(dict(label=["a", "b", "c"], adjusted_low=[1, -1, 1]))
        s = study.qualify(pd.DataFrame(rows), intervals)
        self.assertEqual(s.loc[s.selected, "label"].tolist(), ["b"])
        self.assertEqual(s.loc[s.passes, "label"].tolist(), ["a"])
