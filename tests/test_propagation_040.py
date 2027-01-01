"""Tests for 040 use synthetic inputs only."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import propagation_040 as study

src = study.inputs


class PropagationTests(unittest.TestCase):
    def test_directed_response_needs_four_completed_shocks(self):
        shock = np.array([0.02, 0.02, 0.02, 0.02, 0, 0.50])
        target = np.array(
            [[0.50, 0.50], [0.01, np.nan], [0.01, 0.01], [0.01, 0.01], [0.08, 0.01], [-0.50, -0.50]]
        )
        link, n = src.response(shock, target)
        self.assertEqual(list(n), [4, 3])
        self.assertAlmostEqual(link[0], 0.008)
        self.assertEqual(link[1], 0)

    def test_confirmations_expire_and_count_distinct_names(self):
        latest = {"A": 6, "B": 7, "C": 11, "D": 12, "E": 8}
        groups = dict.fromkeys("ABCD", "food")
        self.assertEqual(src.breadth(latest, groups, "food", 11), {"B", "C"})

    def test_delay_uses_only_completed_dates(self):
        choices = [(0, 30), (0, 150), (1, 30)]
        sample = [("2025-03-10", (1, 30), "food", "staples", 0.01)] * 3
        self.assertEqual(src.entry_slot(sample, "2025-03-10", "food", "staples", choices), (0, 30))
        self.assertEqual(src.entry_slot(sample, "2025-03-11", "food", "staples", choices), (1, 30))
        self.assertEqual(
            src.entry_slot(sample, "2025-03-11", "food", "staples", choices[:2]), (0, 30)
        )
        self.assertEqual(src.entry_slot(sample, "2025-03-11", "oil", "energy", choices), (0, 30))

    def test_options_need_calls_and_abnormal_total(self):
        def row(i, side, amount, n=1):
            return SimpleNamespace(date=f"{i:02}", side=side, n=n, volume=amount)

        past = [row(i, side, 100) for i in range(10) for side in "CP"]
        self.assertTrue(src.unusual(past + [row(10, "C", 225), row(10, "P", 75)]))
        self.assertFalse(src.unusual(past + [row(10, "C", 224), row(10, "P", 75)]))
        self.assertFalse(src.unusual(past + [row(10, "P", 500), row(10, "C", 75)]))
        self.assertFalse(src.unusual(past + [row(10, "C", 500), row(10, "P", 0, 0)]))
        self.assertFalse(src.unusual(past[:8] + [row(10, "C", 500), row(10, "P", 50)]))

    def test_standard_expiry_and_nearby_strikes(self):
        contracts = src.month_contracts("XYZ", "2025-01-10", 101)
        self.assertEqual(len(set(contracts)), 6)
        self.assertEqual(contracts[1], "XYZ250221C00100000")
        self.assertEqual(contracts[4], "XYZ250221P00100000")

    def test_merged_priority_and_suppression(self):
        def item(rule, s, minute=30):
            return (SimpleNamespace(rule=rule, symbol=s, signal="2025-01-03", minute=minute), 2)

        a, b, c, d, plain = (
            item("A", "X"),
            item("B", "X"),
            item("C", "Y", 150),
            item("D", "Z"),
            item("plain", "P"),
        )
        rows = [c, b, d, a, plain]
        self.assertEqual(study.select("control", rows), [])
        self.assertEqual(study.select("ABCD", rows), [a, d, c])
        self.assertEqual(study.select("plain", rows), [plain])
        self.assertEqual(study.select("B", rows), [b])

    def test_timing_and_budget(self):
        trial = object.__new__(study.Trial)
        trial.variant = "C"
        trial.i = 0
        trial.day = "2025-02-05"
        r = SimpleNamespace(rule="C", symbol="X", signal=trial.day, source="Y", minute=150)
        trial.m = SimpleNamespace(
            proposals40={0: [(r, 0)]},
            opens={"X": [100]},
            raw_open={},
            bidask={(trial.day, "noon", "X"): object()},
            minutes=[390],
        )
        trial.schedule = [5]
        trial.orders = [{"status": "expired"}]
        trial.context = Mock()
        trial.blocked = set()
        trial.sector = Mock(return_value="industry")
        trial.shadow = [SimpleNamespace(amount=6400)]
        trial.single = Mock(return_value=True)
        with (
            patch.object(study.prior.Trial, "allocate"),
            patch.object(study.reserve.old, "observation", return_value=(0, 0, 0, 101)),
        ):
            trial.allocate()
            trial.single.assert_not_called()
            trial.shadow[0].amount = 6100
            trial.allocate()
            trial.single.assert_called_once_with(
                "rotation", "X", 400, 0, 150, 375, 101, event_window="noon"
            )
            self.assertEqual(trial.offset, 0)
