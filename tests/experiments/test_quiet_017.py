import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"),
    str(Path(__file__).resolve().parent),
]
import quiet_017 as study
from test_independent_016 import fixture


def market():
    m = fixture()
    m.market = {i: True for i in m.ranks}
    m.week_end = {i: 4 for i in m.ranks}
    m.ranks = {i: {"quiet": ["X"]} for i in m.ranks}
    m.spy = {(m.dates[0], k): 100 for k in range(5)}
    return m


def entries(m, rule):
    _, trades = study.Replay(m, rule, "base").run()
    return trades[trades.arm == "independent"]


class QuietImprovements(unittest.TestCase):
    def test_grid_and_reference(self):
        self.assertEqual(len(set(study.RULES)), 17)
        m = market()
        for rule in ("fixed", "quiet"):
            a = study.Replay(m, rule, "base").run()
            b = study.original.Portfolio(m, rule, "base").run()
            for left, right in zip(a, b):
                pd.testing.assert_frame_equal(left, right)

    def test_limit_no_repricing_or_touch_fill(self):
        bars = {0: {"o": 100}, 15: {"c": 100}, 16: {"o": 99.90, "c": 100.5}, 17: {"o": 100}}
        self.assertIsNone(study.patient(bars, 0.0008))
        bars[19] = {"o": 99.8}
        minute, ratio = study.patient(bars, 0.0008)
        self.assertEqual(minute, 19)
        self.assertAlmostEqual(ratio, 0.999)
        bars[20] = bars.pop(19)
        self.assertIsNone(study.patient(bars, 0.0008))

    def test_no_missing_or_out_of_band_reference(self):
        bars = {15: {"c": 102}, 16: {"o": 98}}
        self.assertIsNone(study.patient(bars, 0.0008))
        bars[0] = {"o": 100}
        self.assertIsNone(study.patient(bars, 0.0008))

    def test_limit_fill_sensitivity(self):
        bars = {0: {"o": 100}, 15: {"c": 100}, 16: {"o": 99.70, "l": 99.60}}
        self.assertIsNone(study.patient(bars, 0.0008, case="lag1"))
        bars[16]["o"] = 100
        self.assertIsNone(study.patient(bars, 0.0008))
        self.assertEqual(study.patient(bars, 0.0008, case="through")[0], 16)

    def test_follow_up_limits_keep_deadline_and_costs(self):
        m = market()
        r = study.Replay(m, "L", "through_double")
        self.assertEqual((r.bp, r.fee), (0.0016, 0.02))
        bars = {0: {"o": 100}, 18: {"c": 100}, 19: {"o": 100, "l": 99.70}}
        self.assertIsNotNone(r.entry_fill(bars))
        self.assertIsNone(study.Replay(m, "L", "through_lag1").entry_fill(bars))

    def test_extend_once_using_first_close_only(self):
        m = market()
        m.closes["X"][2] = 120
        self.assertEqual(entries(m, "E").exit.tolist(), [m.dates[3]])
        m.closes["X"][2] = 80
        self.assertEqual(entries(m, "E").exit.tolist(), [m.dates[3]])
        m.closes["SPY"][1] = 103
        self.assertEqual(entries(m, "E").exit.tolist(), [m.dates[2], m.dates[4]])

    def test_preserve_week_end(self):
        m = market()
        m.market[1] = False
        m.market[2] = False
        m.closes["X"][3] = 110
        self.assertEqual(entries(m, "EM").exit.tolist(), [m.dates[4]])

    def test_coordination_prior_close_and_empty_book(self):
        m = market()
        m.closes["A"] = [101, 98, 105, 105, 100]
        self.assertEqual(entries(m, "C").entry.tolist(), [m.dates[2]])
        m.weeks = {}
        self.assertEqual(entries(m, "C").entry.tolist(), [m.dates[1], m.dates[3]])

    def test_market_requires_both_tests(self):
        self.assertTrue(study.market_filter(pd.Series(range(100, 161))))
        self.assertFalse(study.market_filter(pd.Series(range(160, 99, -1))))
        self.assertFalse(study.market_filter(pd.Series([100] * 60 + [110])))

    def test_screen_requires_improvement_over_both_and_training_is_separate(self):
        rows = []
        for rule in study.RULES:
            for period in ("2025", "2026", "all"):
                for case in ("base", "double"):
                    gain = 0 if rule == "fixed" else 10
                    if rule == "E":
                        gain = 50 if period == "2025" else 1
                    if rule == "L":
                        gain = 20
                    rows.append(
                        dict(
                            rule=rule,
                            case=case,
                            period=period,
                            delta=gain,
                            net=100 + gain,
                            entry_dates=30,
                            matched=1,
                            extra=gain,
                            utilization=50 + gain / 10,
                            drawdown=100,
                            no_best=gain - 1,
                        )
                    )
        result = study.screen(pd.DataFrame(rows))
        self.assertEqual(result.loc[result.walk_forward, "rule"].tolist(), ["E"])
        self.assertEqual(result.loc[result.passed, "rule"].tolist(), ["L"])
