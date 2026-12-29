"""Offline checks for the study 035 selection and execution protocol."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import weekly_retries_035 as w


class RetryTests(unittest.TestCase):
    def tearDown(self):
        w.offer.cache_clear()
        w.execution.cache_clear()

    def test_grid(self):
        self.assertEqual(len(set(w.GRID)), 48)
        self.assertEqual(w.CONTROL, "none/off/off")
        self.assertIn(tuple(w.PRIMARY.split("/")), w.GRID)

    def test_losses_remain_negative_in_pooled_attribution(self):
        trial = w.Trial(Mock(), w.GRID[0], 0, "base")
        for year in ("2025", "2026"):
            trial.totals[year].update({"days": 1, "retry_net": -12.5, "replacement_net": -1.0})
        trial.year_equity = [10000.0] * 3
        combined = next(r for r in trial.finish() if r["period"] == "all")
        self.assertEqual(combined["retry_net"], -25.0)
        self.assertEqual(combined["replacement_net"], -2.0)

    def test_holiday_no_false_monday(self):
        for rule in ("tuesday", "below_close", "below_open", "red_monday"):
            self.assertFalse(w.retry_due(rule, 1, False, True, True))
            self.assertTrue(w.retry_due(rule, 1, True, True, True))
        self.assertTrue(w.retry_due("next", 1, False, True, True))
        self.assertFalse(w.retry_due("next", 2, False, True, True))

    def test_dates_and_red_filter(self):
        for rule in w.RETRIES:
            self.assertTrue(w.retry_due(rule, 0, False, False, False))
        self.assertFalse(w.retry_due("none", 1, True, True, True))
        self.assertFalse(w.retry_due("red_monday", 1, True, True, False))
        self.assertFalse(w.retry_due("rerank", 2, False, False, True))
        self.assertTrue(w.retry_due("rerank", 2, False, True, True))
        self.assertTrue(w.retry_due("week", 4, False, False, False))

    def test_drop_must_be_strict(self):
        book = Mock(reference=100, ratio=0.5)
        book.signal.at.side_effect = lambda sec, age: (99.8, 100 if sec < 70 else 99.99)
        self.assertEqual(w.offer(book, 60, 50), (70, 99.99))
        self.assertEqual(w.offer(book, 60), (60, 101))
        self.assertIsNone(w.offer(book, 60, 49.5))
        self.assertEqual(w.strictly_below(10.006), 10.0)
        self.assertEqual(w.strictly_below(10.01), 10.0)
        self.assertIsNone(w.offer(book, 300))

    def test_lower_edge_and_missing_reference(self):
        book = Mock(reference=100, ratio=1.0)
        book.signal.at.return_value = (98.0, 98.99)
        self.assertIsNone(w.offer(book, 60, 102))
        self.assertIsNone(w.offer(Mock(reference=None), 60))
        self.assertIsNone(w.offer(Mock(reference=100, ratio=None), 60))

    def test_same_second_original_wins(self):
        plans = [SimpleNamespace(arm="mix")]
        events = [(240, 1, 0, 1, "B", 101, "replacement"), (240, 0, 0, 0, "A", 102, "retry")]
        self.assertEqual(list(w.select(plans, sorted(events), set(), set())), ["A"])
        self.assertFalse(w.select(plans, events, {0}, set()))

    def test_no_hindsight_or_double_purchase(self):
        plans = [SimpleNamespace(arm="mix"), SimpleNamespace(arm="mix")]
        events = [
            (240, 1, 0, 1, "B", 101, "replacement"),
            (240, 1, 1, 1, "B", 101, "replacement"),
            (240, 1, 1, 2, "C", 98, "replacement"),
            (250, 0, 0, 0, "A", 102, "retry"),
        ]
        self.assertEqual(list(w.select(plans, events, set(), set())), ["B", "C"])
        self.assertEqual(list(w.select(plans, events, set(), {("mix", "B")})), ["C", "A"])

    def test_reserve_pending_order_and_share_depth(self):
        plans = [SimpleNamespace(arm=a) for a in ["mix", "adaptive", "followers"]]
        events = [
            (60, 0, 0, 0, "A", 100, "retry"),
            (60, 0, 1, 0, "A", 100, "retry"),
            (65, 1, 0, 1, "B", 99, "replacement"),
            (240, 1, 2, 1, "A", 102, "replacement"),
        ]
        batch = w.select(plans, events, set(), set())
        self.assertEqual(list(batch), ["A"])
        self.assertEqual(len(batch["A"][1]), 2)

    def test_replacement_clock_and_joint_exit(self):
        m = SimpleNamespace(
            seed={0: 0, 1: 0},
            days=w.pd.to_datetime(["2025-01-06", "2025-01-07"]),
            dates=["mon", "tue"],
            weeks35={"mon": {"backups": {"joint/A": ["B"]}}},
            weeks={0: [SimpleNamespace(ticker="A", arm="joint")]},
            pair_exit=set(),
            live_rank={"joint": {"A"}},
            opens={"A": [100]},
            closes={"A": [101]},
            market35={s: Mock(reference=100, ratio=1.0) for s in ("A", "B")},
        )
        m.market35["A"].signal.at.return_value = None
        m.market35["B"].signal.at.return_value = (99, 100)
        self.assertEqual(w.proposals(m, 0, ("none", "first", "off"), 3, False)[0][0], 243)
        self.assertEqual(w.proposals(m, 1, ("tuesday", "off", "tue"), 3, False)[0][0], 243)
        self.assertEqual(w.proposals(m, 1, ("none", "off", "tue"), 3, False)[0][0], 63)
        for ticker in ("A", "B"):
            m.pair_exit = {ticker}
            self.assertFalse(w.proposals(m, 1, ("week", "off", "rest"), 3, False))
