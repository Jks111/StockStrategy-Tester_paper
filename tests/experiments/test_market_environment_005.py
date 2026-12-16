import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from market_environment_005 import decide

from quantlab.strategies.weekly_adaptive import shadow_net, winner
from quantlab.worker_adaptive import compute, past, previous_weeks, validate
from quantlab.worker_weekly import START


def example():
    return dict(
        entry=START,
        signal="2026-12-11",
        source="test",
        history=[dict(week=week[-1], pairs=1, vote=2) for week in previous_weeks(past(START))],
        choice="vote",
        books=dict(pairs=list("ABCD"), vote=list("EFGH")),
    )


class TestEnvironment(unittest.TestCase):
    def test_only_completed_weeks_and_two_checks(self):
        delta = pd.Series([-10, -8, 2, 3, -99, 100])
        evidence = pd.DataFrame([[1, 1, -1]] * 6)
        result = decide(delta, evidence)
        self.assertFalse(result.iloc[:4].to_numpy().any())
        self.assertTrue(result.environment.iloc[4])
        self.assertFalse(result.unanimous.iloc[4])
        delta.iloc[4:] = 100
        pd.testing.assert_frame_equal(decide(delta, evidence).iloc[:5], result.iloc[:5])

    def test_tie_stale_and_duplicate(self):
        plan = example()
        validate(plan, START)
        self.assertEqual(winner([dict(pairs=1, vote=1)] * 4), "pairs")
        plan["books"]["vote"][0] = "F"
        with self.assertRaises(ValueError):
            validate(plan, START)
        plan = example()
        plan["history"][0]["week"] = "2026-12-11"
        with self.assertRaises(ValueError):
            validate(plan, START)
        with self.assertRaises(ValueError):
            shadow_net(["A"], pd.Series({"A": 1}), pd.Series({"A": float("nan")}), 100)

    def test_next_week_uses_both_shadow_returns(self):
        from test_research import temporary

        seed = example()
        folder = Path(self.enterContext(temporary()))
        (folder / f"{START}.json").write_text(json.dumps(seed))
        first = "2026-12-21"
        days = past(first)
        frame = pd.DataFrame(100.0, index=pd.to_datetime(days), columns=[*list("ABCDEFGH"), "SPY"])
        closes = frame.copy()
        closes.loc["2026-12-18", "A"] = 120.0
        with patch("quantlab.worker_adaptive.shadows", return_value=seed["books"]):
            result = compute(first, days, closes, frame, frame, None, folder, seed, 108.2)
        self.assertEqual(result["choice"], "pairs")
        self.assertEqual(result["history"][-1]["source"], "saved")
        self.assertGreater(result["history"][-1]["pairs"], 19)
        self.assertLess(result["history"][-1]["vote"], 0)
        self.assertEqual(previous_weeks(past("2027-01-04"))[-1][-1], "2026-12-31")
