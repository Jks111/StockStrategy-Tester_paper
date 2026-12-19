import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import coordination_020 as sim


def bar(first=100, reference=100):
    return SimpleNamespace(reference=reference, closes={0: first})


def slot(ticker, arm="mix", amount=500):
    return SimpleNamespace(ticker=ticker, arm=arm, amount=amount, j=4, at_open=False)


def latebook(ask=100.25, size=10, age=0):
    opened = pd.Timestamp("2025-01-02T14:30:00Z")

    def tape(values):
        return sim.ex.Series(
            [
                [(opened + pd.Timedelta(seconds=s)).isoformat(), v - 0.01, v, 20, q]
                for s, v, q in values
            ],
            opened,
            1,
        )

    return sim.ex.Market(
        None,
        0,
        "X",
        False,
        100.0,
        1.0,
        {0: 100.0, 15: 100.2, 16: 104.0},
        tape([(960 - age, ask, 10)]),
        tape([(961, 100.05, size)]),
        0.02,
    )


class CoordinationTests(unittest.TestCase):
    def test_worker_basket_reserve_applies_before_fill(self):
        r = sim.Portfolio(SimpleNamespace(), "B", "caps")
        r.i = 0
        self.assertTrue(r.book("joint", "X", 100, 900, 4))
        self.assertTrue(r.book("joint", "Y", 100, 900, 4))
        self.assertAlmostEqual(r.live[-1].amount, 300)
        self.assertFalse(r.book("joint", "Z", 100, 900, 4))

    def test_only_released_dollars_are_weighted(self):
        plans = [slot("X"), slot("Y"), slot("Z"), slot("X", "joint")]
        markets = {(0, "X"): bar(101), (0, "Y"): bar(99), (0, "Z"): bar(None, None)}
        features = {(0, "X"): (0.03, 1), (0, "Y"): (-0.03, 1)}
        sizes = sim.amounts(plans, markets, 0, features)
        self.assertEqual(sizes, [875, 625, 0, 500])
        self.assertEqual(sim.amounts([slot("Z")], markets, 0, {}), [0])

    def test_prior_only_performance_requires_three_exits(self):
        days = [f"2026-01-{i:02}" for i in range(1, 26)]

        def item(k, arm, net):
            return dict(exit=days[k], net=net, amount=100.0, arm=arm)

        trades = [item(k, "mix", 1) for k in (3, 4, 22)] + [
            item(k, "independent", 2) for k in (2, 4, 5)
        ]
        trades.extend((item(23, "mix", 200), item(24, "mix", 100), item(1, "mix", 200)))
        values = sim.history(trades, days, 23)
        self.assertEqual(values, {"mix": 0.01, "weekly": 0.01})
        self.assertEqual(sim.contest(values), 0)
        values = sim.history(trades + [item(21, "independent", 2)], days, 23)
        self.assertEqual(sim.contest(values), -1)
        self.assertEqual(sim.contest({"weekly": 0.02, "quiet": 0.01}), 1)

    def test_size_requires_agreement(self):
        self.assertEqual(sim.multiplier(0.1, True), 1.25)
        self.assertEqual(sim.multiplier(0.1, False), 1.0)
        self.assertEqual(sim.multiplier(-0.1, False), 0.75)
        self.assertEqual(sim.multiplier(0, False), 1.0)

    def test_competition_cash_protection_even_with_dynamic_increase(self):
        plans = [slot("X") for _ in range(15)]
        data = SimpleNamespace(market18={(0, "X"): bar(100.0)}, features={(0, "X"): (1, 1)})
        r = sim.Portfolio(data, "F", "base")
        r.i = 0
        r.tilt = -1
        r.recent = {"mix": 0.02}
        r.favorable = True
        self.assertAlmostEqual(sum(r.planned_sizes(plans)), 6000.0)
        self.assertEqual(r.candidate_limit(), 1000)
        r.tilt = 1
        self.assertEqual(r.candidate_limit(), 500)

    def test_recovery_freshness_band_and_completed_bar(self):
        self.assertEqual(sim.late_offer(latebook(), 960)[1], 100.09)
        self.assertIsNone(sim.late_offer(latebook(age=5), 960))
        self.assertIsNone(sim.late_offer(latebook(102), 960))
        self.assertIsNone(sim.late_offer(latebook(100.1), 960))
        self.assertIsNone(sim.late_offer(latebook(), 1200))
        book = latebook()
        book.closes = {12: 100.2, 16: 100.1}
        self.assertIsNone(sim.late_offer(book, 960))

    def test_recovery_only_uses_expired_unheld_unique_names(self):
        data = SimpleNamespace(
            weeks={0: [slot(s) for s in "XXYZABCD"]},
            dates=["2025-01-02"],
            late={(0, s): latebook() for s in "XYZABCD"},
        )
        r = sim.Portfolio(data, "D", "base")
        r.i = 0
        r.closed.add("Y")
        r.initial = [
            dict(symbol=s, status="expired" if s != "Z" else "no_signal") for s in "XYZABCD"
        ]
        r.recover()
        self.assertEqual([x.ticker for x in r.live], ["X", "A", "B"])
        self.assertTrue(all(x.end == 4 and x.source == "late" for x in r.live))

    def test_earlier_orders_hold_budget_even_if_they_will_miss(self):
        data = SimpleNamespace(
            weeks={0: [slot(s) for s in "XY"]},
            dates=["2025-01-02"],
            late={(0, "X"): latebook(size=1), (0, "Y"): latebook()},
        )
        r = sim.Portfolio(data, "D", "base")
        r.i = 0
        r.cash = 3000.03
        r.initial = [dict(symbol=s, status="expired") for s in "XY"]
        r.recover()
        self.assertFalse(r.live)
        self.assertEqual(len(r.later), 1)

    def test_selection_uses_primary_training_data_only(self):
        rows = []
        for label in sim.RULES:
            for period in ("2025", "2026", "all"):
                gain = (
                    100
                    if label == "omit_C"
                    else 10
                    if label == "B"
                    else 30
                    if label == "A" and period == "2025"
                    else 0
                )
                for case in ("base", "double"):
                    rows.append(
                        dict(
                            label=label,
                            period=period,
                            case=case,
                            net=100 + gain,
                            delta=gain,
                            utilization=40 + gain / 10,
                            drawdown=100,
                            no_best=gain - 1,
                        )
                    )
        screen = sim.screen(pd.DataFrame(rows))
        self.assertEqual(screen.loc[screen.selected, "label"].tolist(), ["A"])
        self.assertEqual(screen.loc[screen.passed & screen.primary, "label"].tolist(), ["B"])
