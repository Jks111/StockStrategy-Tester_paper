import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts" / "replays")]

from replay_breakout_limits import resume_rows
from test_breakout_entry_filter import features

from quantlab.strategies.sideways_range import visits_both_edges


class ReplayHelperTests(unittest.TestCase):
    def test_partial_replay_keeps_row_order_and_ignores_final_output(self):
        with TemporaryDirectory() as folder:
            final = Path(folder) / "trades.csv"
            final.write_text("symbol,entry\nOLD,01\n")
            partial = final.with_name("trades.partial.csv")
            self.assertEqual(resume_rows(final), (partial, []))
            self.assertFalse(partial.exists())
            partial.write_text("symbol,entry\nB,02\nA,03\n")
            self.assertEqual(
                resume_rows(final),
                (partial, [{"symbol": "B", "entry": "02"}, {"symbol": "A", "entry": "03"}]),
            )

    def test_features_use_only_the_thirteen_preceding_bars(self):
        prior = SimpleNamespace(high=100, low=96, volume=10)
        trigger = SimpleNamespace(high=102, low=98, close=101, volume=20)
        bars = [prior] * 12 + [trigger, None]
        self.assertEqual(
            features(bars, 13),
            {"volume": 2, "close_location": 0.75, "extension": 0.25, "range_pct": 4},
        )

    def test_two_visits_per_half_at_exact_quarter_boundaries(self):
        lower = SimpleNamespace(low=101, high=102)
        upper = SimpleNamespace(low=102, high=103)
        for half in (6, 10):
            complete = [lower] * (half - 1) + [upper]
            self.assertTrue(visits_both_edges(complete * 2, 100, 104))
            self.assertFalse(visits_both_edges([lower] * half + complete, 100, 104))
            self.assertFalse(visits_both_edges(complete + [upper] * half, 100, 104))
