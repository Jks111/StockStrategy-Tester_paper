import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import fallback_028 as policy
import quality_028 as model
import run_028 as run
import score_028 as score


def book(rows):
    anchor = "2025-01-02T14:46:00Z"
    return policy.base.ex.Series(
        [(f"2025-01-02T14:46:{sec:02}Z", ask - 0.01, ask, 100, depth) for sec, ask, depth in rows],
        anchor,
        1,
    )


class FallbackTests(unittest.TestCase):
    def test_immediate_preempts_future_observations(self):
        for later in (100, 103):
            q = book([(0, 100, 1), (1, later, 100)])
            self.assertEqual(policy.decide(q, 100, 0, "AB", None), (0, 100.05, "immediate"))

    def test_missed_initial_quote_requires_three_good_checks(self):
        q = book([(0, 102, 100), (2, 100, 50), (3, 100, 1), (4, 100, 50)])
        self.assertIsNone(policy.decide(q, 100, 0, "B", None))
        self.assertEqual(policy.decide(q, 100, 0, "A", None), (6, 100.05, "fallback"))
        self.assertIsNone(policy.decide(book([(54, 100, 100)]), 100, 12, "A", None))

    def test_adaptive_delay(self):
        q = book([(9, 100, 10)])
        self.assertEqual(policy.decide(q, 100, 9, "B", None)[0], 9)
        self.assertEqual(policy.decide(q, 100, 10, "A", None)[0], 10)
        self.assertEqual(policy.decide(q, 100, 10, "AB", None), (12, 100.05, "late"))

    def test_predict_before_order(self):
        q = book([(0, 100, 10)])
        self.assertIsNone(policy.decide(q, 100, 0, "E", lambda t: -1))
        observed = []

        def predict(sec):
            observed.append(sec)
            return sec - 3

        self.assertEqual(policy.decide(q, 100, 0, "AE", predict), (3, 100.05, "fallback"))
        self.assertEqual(observed, [0, 2, 3])

    def test_caps_include_pending_orders(self):
        self.assertEqual(policy.capacity("C", True, True, 0), 375)
        self.assertEqual(policy.capacity("CD", True, True, 0), 250)
        self.assertEqual(policy.capacity("CD", True, False, 0), 500)
        self.assertEqual(policy.capacity("CD", False, True, 0), 1000)
        self.assertEqual(policy.capacity("D", True, False, 1000), 0)
        self.assertEqual(policy.capacity("D", False, False, 1750), 250)
        self.assertEqual(policy.capacity("C", False, True, 1750), 750)

    def test_training_uses_one_weight_and_waits_for_exits(self):
        fit = model.Fit()
        x = np.array([1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        fit.pending[0] = [[(x, 0.01)]] * 39
        fit.pending[1] = [[(x, -0.03)] * 6]
        self.assertFalse(fit.update(0).any())
        self.assertFalse(fit.update(1).any())
        self.assertEqual(fit.count, 39)
        self.assertAlmostEqual(fit.update(2)[0], 0.009)
        self.assertAlmostEqual(fit.gram[0, 0], 40)
        self.assertEqual(fit.count, 40)

    def test_observed_features_exclude_later_updates(self):
        q = book([(0, 100, 10), (2, 101, 20), (4, 99, 200)])
        sizes = np.array([90, 20, 900])
        x, limit = model.features(q, sizes, 100, 0, True)
        self.assertAlmostEqual(x[2], 0.8)
        self.assertEqual(x[4], 0)
        self.assertEqual(limit, 100.05)
        self.assertEqual(x[5], 1)
        self.assertIsNone(model.features(q, sizes, 100, 10, True))

    def test_schedules_and_policy_equivalence(self):
        schedules = list(run.schedules(488))
        self.assertEqual(len(schedules), 42)
        self.assertEqual(schedules, list(run.schedules(488)))
        self.assertEqual(run.canonical("ABCDE", "random", 0), "ABCDE")
        q = book([(0, 100, 100), (5, 100, 1), (10, 100.1, 10), (15, 99.9, 10), (18, 100, 10)])
        for k in run.old.VARIANTS:
            for start in range(20):

                def action(flags):
                    return policy.decide(q, 100, start, flags, lambda sec: sec - 8)

                self.assertEqual(action(k), action(run.canonical(k, "base", start)))

    def test_random_pairs_and_zero_fill_modes(self):
        rows = [
            dict(
                trial=trial,
                label=k,
                period=year,
                net=trial + (k == "A"),
                drawdown=100,
                utilization=45,
            )
            for k in run.old.LABELS
            for trial in range(10)
            for year in ("2025", "2026", "all")
        ]
        df = score.paired_random(pd.DataFrame(rows))
        self.assertTrue((df[df.label == "A"].random_wins == 10).all())
        self.assertTrue((df[df.label == "B"].random_delta == 0).all())
        orders = pd.DataFrame(
            [
                dict(label=k, case=case, second=sec, scheduled=(k == "B"), net=5, mode="immediate")
                for k in ["control", *run.old.VARIANTS]
                for case, sec, _ in run.schedules(1)
                if case in ("base", "random")
            ]
        )
        output = score.contributions(orders)
        self.assertEqual(output.scheduled_buys.sum(), 30)
        self.assertEqual(output.older_buys.sum(), 930)
        self.assertTrue((output.immediate_net == 5).all())
