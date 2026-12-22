import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import allocation_029 as sim
import diagnostic_029 as diagnostic
import score_029 as score


def quote(rows):
    anchor = "2025-01-02T14:46:00Z"
    return sim.base.ex.Series(
        [(f"2025-01-02T14:46:{sec:02}Z", ask - 0.01, ask, 100, depth) for sec, ask, depth in rows],
        anchor,
        1,
    )


class AllocationTests(unittest.TestCase):
    def test_capacity_diagnostics_isolate_the_two_changes(self):
        self.assertEqual(diagnostic.fixed_groups("D", 1, [0, 0.02], 1000), ([2000, 1000], 1))
        self.assertEqual(diagnostic.fixed_size("D", 1, 1, 1, 1), 500)
        self.assertEqual(sim.target("D", 1, 1, 1, 1), 750)
        lots = [SimpleNamespace(arm="rotation", ticker=str(i), amount=1000) for i in range(3)]
        args = ("rotation", "X", str, 1000, lots, 10000, 4000)
        self.assertEqual(diagnostic.fixed_ceiling(*args), 0)
        self.assertEqual(sim.base.maximum(*args), 1000)

    def test_move_only_when_returns_and_environment_agree(self):
        for env, returns, expected in [
            (1, [0, 0.02], [1500, 1500]),
            (-1, [0, -0.02], [2500, 500]),
            (1, [0, -0.02], [2000, 1000]),
            (0, [0, 0.05], [2000, 1000]),
            (1, [0, 0], [2000, 1000]),
        ]:
            self.assertEqual(sim.budget("A", env, returns, 0), (expected, None))

    def test_spare_capacity_is_conditional(self):
        self.assertEqual(sim.budget("AD", 1, [0.03, 0.01], 3500), ([2500, 1500], 0))
        self.assertEqual(sim.budget("AD", 1, [0.01, 0.03], 3500), ([1500, 2500], 1))
        self.assertEqual(sim.budget("D", 1, [0.01, 0.03], 3501), ([2000, 1000], None))
        for returns in [[-0.03, -0.01], [0.01, 0.01], [0, -0.01]]:
            self.assertEqual(sim.budget("D", 1, returns, 0), ([2000, 1000], None))

    def test_capacity_override_keeps_combined_and_sector_limits(self):
        def lot(arm, s, amount):
            return SimpleNamespace(arm=arm, ticker=s, amount=amount)

        lots = [lot("rotation", str(k), 1000) for k in range(3)]
        lots.append(lot("adaptive", "weekly", 3500))

        def room(cap):
            return sim.base.maximum("rotation", "X", str, 1000, lots, 10000, event_cap=cap)

        self.assertEqual(room(3000), 0)
        self.assertEqual(room(4000), 1000)
        lots.append(lot("joint", "Y", 500))
        self.assertEqual(room(4000), 500)
        lots[-1] = lot("joint", "Y", 1000)
        self.assertEqual(room(4000), 0)
        self.assertEqual(
            sim.base.maximum(
                "rotation", "X", lambda s: "same", 1000, lots[:3], 10000, event_cap=4000
            ),
            0,
        )

    def test_size_controls_and_scaling(self):
        for flag, expected in [
            ("control", (1000, 500)),
            ("equal", (750, 750)),
            ("raise", (1000, 750)),
            ("trim", (750, 500)),
            ("both", (1000, 500)),
            ("limits", (750, 750)),
        ]:
            self.assertEqual(tuple(sim.target(flag, k, 1, 1, None) for k in (0, 1)), expected)
        self.assertEqual(sim.target("CD", 1, -1, 0.6, 1), 225)
        self.assertEqual(sim.target("CD", 0, 1, 1.5, 0), 1000)
        self.assertEqual(sim.target("CD", 1, 1, 1.5, 0), 750)
        self.assertEqual(sim.scale(0.1), 0.6)
        self.assertEqual(sim.scale(0.005), 1.5)
        self.assertEqual(sim.scale(np.nan), 1.0)

    def test_volatility_excludes_today(self):
        px = pd.Series([100 + i % 3 for i in range(24)], dtype=float)
        expected = sim.volatility(px).iloc[21]
        px.iloc[21:] = 500
        self.assertEqual(sim.volatility(px).iloc[21], expected)
        self.assertTrue(np.isnan(sim.volatility(px).iloc[20]))

    def test_rule_specific_recovery_and_timeout(self):
        self.assertEqual(
            [sim.checks(k, 1, 2) for k in ("B", "C", "D", "new_B", "new_D")], [3, 2, 0, 4, 4]
        )
        self.assertEqual(sim.checks("new_B", -1, 3), 0)
        self.assertEqual(sim.checks("new_D", 1, 1), 0)
        q = quote([(0, 102, 100), (2, 100, 10), (3, 100, 1), (4, 100, 10)])
        self.assertIsNone(sim.decide(q, 100, 0, 0, None))
        for need in [2, 3, 4]:
            self.assertEqual(sim.decide(q, 100, 0, need, None)[0], 3 + need)
        self.assertIsNone(sim.decide(quote([(53, 100, 20)]), 100, 12, 4, None))
        self.assertEqual(sim.decide(q, 100, 3, 4, None)[0], 3)

    def test_prediction_with_and_without_retry(self):
        q = quote([(0, 100, 20)])
        self.assertIsNone(sim.decide(q, 100, 0, 0, lambda sec: -1))
        self.assertEqual(sim.decide(q, 100, 0, 3, lambda sec: sec - 3)[0], 3)

    def test_forecast_groups_wait_for_completion_and_do_not_mix(self):
        days = ["2025-01-02", "2025-01-03", "2025-01-06", "2025-01-07"]
        rows = []
        for group in (0, 1):
            for i in range(40):
                for sec in range(1 + i % 3):
                    rows.append(
                        dict(
                            day=days[0],
                            symbol=f"{group}-{i:02}",
                            second=sec,
                            exit=days[1 + group],
                            response=0.01 if group else -0.02,
                            constant=1.0,
                            spread=0.1,
                            imbalance=0.0,
                            from_open=0.0,
                            mid_move=0.0,
                            scheduled=group,
                            time=0.1,
                        )
                    )
        data = pd.DataFrame(rows)
        models = pd.DataFrame(sim.fit_history(data, days))
        self.assertEqual(models["count"].tolist(), [0, 0, 0, 0, 40, 0, 40, 40])
        self.assertAlmostEqual(models.iloc[4].constant, -0.02)
        self.assertAlmostEqual(models.iloc[7].constant, 0.01)
        self.assertEqual(len(score.forecasts(models, data)), len(data))

    def test_no_diagnostics_in_selection(self):
        self.assertEqual(len(sim.LABELS), 42)
        self.assertEqual(len(set(sim.LABELS)), 42)
        self.assertFalse(set(score.NAMES) & set(sim.old.VARIANTS))
        self.assertEqual(set(sim.LABELS) - set(score.NAMES), set(sim.old.VARIANTS))
