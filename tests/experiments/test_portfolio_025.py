import sys
import unittest
from collections import namedtuple
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import portfolio_025 as study
import timing_025

cal = study.signals.cal
Plan = namedtuple("Plan", "symbol rule rank")


class ScheduledEarningsTests(unittest.TestCase):
    def test_only_arrival_changes_in_entry_delay_diagnostic(self):
        from unittest.mock import Mock

        book = Mock()
        delayed = timing_025.Delayed(book, 17)
        delayed.at(0, 5)
        delayed.execute(1, 60, 101, 750, False)
        book.at.assert_called_once_with(17, 5)
        book.execute.assert_called_once_with(18, 60, 101, 750, False)

    def test_calendar_rejects_later_and_stale_vintages(self):
        stamp = pd.Timestamp("2025-01-30T14:15:00Z")
        now = int(stamp.timestamp())
        choices = [(now - 60, "past"), (now + 1, "after")]
        self.assertEqual(cal.select(choices, stamp), (now - 60, "past"))
        self.assertIsNone(cal.select(choices[1:], stamp))
        self.assertIsNone(cal.select(choices, stamp + pd.Timedelta(days=5)))

    def test_announcement_schedule_is_not_a_result(self):
        row = {"time": "time-after-hours"}
        self.assertTrue(cal.planned(row, "time-after-hours"))
        self.assertFalse(cal.planned(row, "time-pre-market"))
        self.assertFalse(cal.planned(dict(row, eps="1.25"), "time-after-hours"))
        self.assertFalse(cal.planned(dict(row, surprise="9%"), "time-after-hours"))

    def test_vote_requires_distinct_positive_majority(self):
        self.assertEqual(study.signals.vote(dict(a=0.04, b=0.015, c=-0.02)), 2)
        self.assertEqual(study.signals.vote(dict(a=0.04, b=0.015, c=-0.02, d=-0.01)), 0)
        self.assertEqual(study.signals.vote(dict(a=0.04)), 0)

    def test_disclosure_cutoff_and_archive_expiry(self):
        d = pd.Timestamp("2026-09-10")
        p = {
            "X": [
                (d, 100000),
                (d - pd.Timedelta(days=91), 200000),
                (d - pd.Timedelta(days=1), 120000),
            ]
        }
        self.assertEqual(study.signals.insiders(p, "X", d), 120000)
        self.assertEqual(study.signals.insiders(p, "X", d + pd.Timedelta(days=1)), 220000)
        self.assertEqual(study.signals.insiders(p, "X", pd.Timestamp("2026-10-01")), 0)

    def test_existing_and_scheduled_orders_merge_before_reserving(self):
        existing = [(Plan("X", "B", 1), 5), (Plan("Y", "C", 2), 5)]
        scheduled = [(Plan("Y", "A", 1), 4), (Plan("Z", "B", 1), 4), (Plan("Z", "C", 1), 4)]
        plain = study.rank_plans(existing, scheduled, "ABC", {"Y", "Z"})
        self.assertEqual(
            [(t.symbol, j, size) for t, j, size in plain],
            [("X", 5, 750), ("Y", 5, 750), ("Z", 4, 750)],
        )
        ranked = study.rank_plans(existing, scheduled, "ABCE", {"Y", "Z"})
        self.assertEqual(
            [(t.symbol, j, size) for t, j, size in ranked],
            [("Y", 5, 1000), ("Z", 4, 1000), ("X", 5, 750)],
        )
        self.assertEqual(
            study.rank_plans(existing, scheduled, "E", {"Y"})[0], (existing[1][0], 5, 1000)
        )
        self.assertEqual(len(study.LABELS), 33)
