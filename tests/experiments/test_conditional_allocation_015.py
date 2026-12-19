import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"),
    str(Path(__file__).resolve().parent),
]
import conditional_allocation_015 as study
from test_allocation_014 import market


class ConditionalTests(unittest.TestCase):
    def test_idle_uses_cost_including_protected_cash(self):
        self.assertEqual(study.idle(5000), 50)
        self.assertLess(study.idle(5000.01), 50)
        self.assertEqual(study.idle(8700), 13)
        self.assertEqual(study.idle(800), 92)

    def test_exact_threshold_and_third_day_recheck(self):
        r = study.Conditional(market(), "D", 97, "base")
        _, trades = r.run()
        self.assertEqual(set(trades.arm), {"mix", "top", "retry"})
        self.assertEqual([v["eligible"] for v in r.observations], [True, False])
        high = study.Conditional(market(), "D", 98, "base")
        _, trades = high.run()
        self.assertEqual(set(trades.arm), {"mix"})
        self.assertEqual(sum(v["buys"] for v in high.observations), 0)

    def test_ordinary_first_close_cannot_become_eligible_after_exit(self):
        m = market()
        r = study.Conditional(m, "E", 90, "base")
        r.i = 2
        r.start = 0
        r.daily = [dict(overnight=5000), dict(overnight=0)]
        r.supplemental()
        self.assertFalse(r.observations[0]["eligible"])

    def test_outage_suppresses_only_weekly_opening(self):
        for case in study.OUTAGES:
            r = study.Conditional(market(), "E", 90, case)
            _, trades = r.run()
            self.assertEqual("mix" in set(trades.arm), case != "outage0")
            self.assertIn("rotation", set(trades.arm))

    def test_empty_primary_feed_suppresses_later_trades_only_in_gap_check(self):
        m = market()
        del m.tape[0, "A"]
        _, base = study.Conditional(m, "E", 90, "base").run()
        _, gap = study.Conditional(m, "E", 90, "gap").run()
        self.assertIn("rotation", set(base.arm))
        self.assertTrue(gap.empty)

    def test_walk_forward_uses_only_training_year(self):
        rows = []
        for case in ("base", "double"):
            for config, k in study.grid(case):
                for period in ("2025", "2026", "all"):
                    gain = 0
                    if (config, k) == ("D", 50):
                        gain = 50 if period == "2025" else -100
                    if (config, k) == ("F", 55):
                        gain = 20 if period == "2025" else 200
                    rows.append(
                        dict(
                            config=config,
                            threshold=k,
                            period=period,
                            case=case,
                            delta=gain,
                            no_best=gain - 1,
                            utilization=55 + (config != "A"),
                            drawdown=100,
                            filled_weeks=10,
                        )
                    )
        result = study.screen(pd.DataFrame(rows))
        self.assertEqual(result.loc[result.walk_forward, "config"].tolist(), ["D"])
        self.assertEqual(result.loc[result.passed, "config"].tolist(), ["F"])

    def test_zero_threshold_matches_previous_results(self):
        m = market()
        for config in study.ref.CONFIGS:
            new = study.Conditional(m, config, 0, "base").run()
            old = study.ref.Replay(m, config, 5, "base").run()
            for a, b in zip(new, old):
                pd.testing.assert_frame_equal(a, b)

    def test_week_profit_preserves_annual_carry(self):
        days = ["2025-12-29", "2025-12-31", "2026-01-02", "2026-01-05"]
        weekly = study.week_profit(
            pd.DataFrame({"equity": [10100, 10150, 10140, 10090]}, index=days)
        )
        self.assertEqual(weekly.tolist(), [150, -10, -50])
        self.assertEqual(study.compare(weekly, weekly * 0, "all")["no_best"], -60)
        self.assertEqual(study.compare(weekly, weekly * 0, "2026")["delta"], -60)
