"""Synthetic feed, timing, price and accounting checks for the offline 034 replay."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import weekly_execution_034 as study


class StudyTests(unittest.TestCase):
    def setUp(self):
        self.iex = Mock(reference=100, ratio=1)
        self.sip = Mock(reference=101, ratio=1)
        self.iex.signal.at.return_value = (99, 100)
        self.sip.signal.at.return_value = (100, 101)
        self.iex.book.execute.return_value = None

    def tearDown(self):
        study.decision.cache_clear()

    def test_complete_grid_and_original_configuration(self):
        self.assertEqual(len(set(study.GRID)), 120)
        self.assertEqual("/".join(study.GRID[0]), study.CONTROL)
        sim = study.Trial(Mock(), study.GRID[0], 0, "base")
        self.assertEqual(sim.rule, "fixed")
        self.assertEqual(sim.order_rule, "cap")

    def test_fallback_is_not_price_shopping(self):
        self.iex.signal.at.return_value = (99, 105)
        self.assertEqual(study.decision(self.iex, self.sip, "both", "1-1", 60)[0], "outside")
        self.sip.signal.at.assert_not_called()
        self.assertEqual(study.decision(self.iex, self.sip, "sip", "1-1", 60)[1], 60)
        self.sip.signal.at.assert_called_once_with(60, 5)

    def test_missing_open_and_stale_quote_are_different(self):
        self.iex.reference = None
        self.iex.signal.at.return_value = None
        for feed, expected in [
            ("iex", "missing_open"),
            ("quote", "missing_open"),
            ("open", "no_quote"),
            ("both", "eligible"),
        ]:
            self.assertEqual(study.decision(self.iex, self.sip, feed, "1-1", 60)[0], expected)
        self.iex.signal.at.assert_called_with(60, 60)

    def test_side_of_band_and_cutoff(self):
        self.iex.signal.at.return_value = (98, 98.5)
        for band, expected in [("2-1", "eligible"), ("1-2", "outside")]:
            self.assertEqual(study.decision(self.iex, self.sip, "iex", band, 299)[0], expected)
        self.assertIsNone(study.decision(self.iex, self.sip, "iex", "2-2", 300)[1])

    def test_no_retry_until_confirmed_and_requalified(self):
        self.iex.signal.at.side_effect = lambda sec, age: (99, 100) if sec >= 100 else None
        self.iex.book.execute.side_effect = [None, study.ex.Fill(101, 101.2, 101.2, 101, 100)]
        hit, n, above = study.execute(
            self.iex, self.sip, "iex", "1-1", "retry", 60, 100, 500, 1, False
        )
        self.assertEqual((hit.price, n, above), (101.2, 1, 1))
        self.assertEqual(
            [x.args for x in self.iex.book.execute.call_args_list],
            [(61, 95, 101, 500, False), (101, 300, 101.25, 500, False)],
        )

    def test_order_filled_while_cancelling_cannot_be_duplicated(self):
        self.iex.book.execute.return_value = study.ex.Fill(93, 99.85, 99.84, 99.83, 300)
        _, n, above = study.execute(
            self.iex, self.sip, "iex", "1-1", "patient", 60, 100, 250, 1, False
        )
        self.iex.book.execute.assert_called_once_with(61, 95, 99.85, 250, False)
        self.assertEqual((n, above), (0, 0))

    def test_deadline_and_bad_retry_quote(self):
        self.iex.signal.at.return_value = (99, 101.1)
        for sec, expiry in ((60, 95), (279, 300)):
            self.iex.book.execute.reset_mock()
            self.assertEqual(
                study.execute(self.iex, self.sip, "iex", "1-1", "retry", sec, 100, 500, 6, True),
                (None, 0, 0),
            )
            self.iex.book.execute.assert_called_once_with(sec + 6, expiry, 101, 500, True)
