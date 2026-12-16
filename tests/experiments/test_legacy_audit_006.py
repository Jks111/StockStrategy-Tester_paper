import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import legacy_audit_006 as audit


class LegacyAuditTests(unittest.TestCase):
    def test_roundtrip_matches_daily_accounting(self):
        book = audit.Book("test", "base", 8)
        book.record("A", 0, 2, 100, 103, 1000, [98, 104], "end", 102)
        self.assertAlmostEqual(book.steps.sum(), 1000 * (103 / 100 * 0.9992 / 1.0008 - 1) - 0.02)
        self.assertEqual(book.active.sum(), 3)
        self.assertGreater(book.steps[1], 0)
        self.assertLess(book.steps[2], 0)

    def test_friday_is_a_subset_of_overnight(self):
        tape = {
            (s, i): (np.arange(10, dtype=float) + 100, np.arange(10, dtype=float) + 101)
            for i in range(len(audit.DATES))
            for s in audit.SYMBOLS
        }
        all_nights, fridays, other = [
            audit.Book(k, "base", 8) for k in ("overnight", "overnight_weekend", "nonfriday")
        ]
        for b in [all_nights, fridays, other]:
            audit.replay(b, tape, {}, 1)
        np.testing.assert_allclose(all_nights.steps, fridays.steps + other.steps)
        self.assertTrue(all(audit.CAL[t["entry"]][0].weekday() == 4 for t in fridays.trades))
        self.assertTrue(all(t["sell"] == 101 and t["buy"] == 106 for t in all_nights.trades))

    def test_stop_uses_later_print_and_no_rebuy_on_entry_day(self):
        tape = {}
        signals = {}
        for s in audit.SYMBOLS:
            for i in range(len(audit.DATES)):
                tape[s, i] = (
                    np.array([100.0, 100.0, 95.0, 103.0]),
                    np.array([100.0, 97.0, 105.0, 105.0]),
                )
                signals["profit_target", s, i] = (2 if i == 0 else 0, False, 60)
        b = audit.Book("profit_target", "base", 8)
        audit.replay(b, tape, signals, 1)
        self.assertEqual(len(b.trades), len(audit.SYMBOLS))
        self.assertTrue(all(t["reason"] == "stop" and t["sell"] == 95 for t in b.trades))
