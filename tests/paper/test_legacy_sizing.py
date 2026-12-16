import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import legacy_sizing, paper_basket
from quantlab.legacy_sizing import entry_sizing, released_budget


class LegacySizingTests(unittest.TestCase):
    def test_saved_replay_imports_still_resolve(self):
        self.assertIs(paper_basket.entry_sizing, legacy_sizing.entry_sizing)
        self.assertIs(paper_basket.released_budget, legacy_sizing.released_budget)

    def test_budget_only_releases_unused_funds_after_window(self):
        active = ("mean_reversion", "opening_ema", "overnight_weekend")
        used = {
            "mean_reversion": Decimal(8000),
            "opening_ema": Decimal(0),
            "overnight_weekend": Decimal(10000),
        }
        for minutes, expected in [(4, 0), (5, 1000), (10, 6000)]:
            _, pool = released_budget(active, Decimal(10000), used, minutes, 100, 4)
            self.assertEqual(pool, expected)

    def test_sizing_matches_budget_and_stop_risk_limits(self):
        size = entry_sizing(
            "overnight",
            Decimal(12000),
            Decimal(1000),
            Decimal(0),
            Decimal(100000),
            Decimal(0),
            Decimal(800),
        )
        self.assertEqual((size["base"], size["cap"], size["budget"]), (2400, 2640, 1000))
        size = entry_sizing(
            "opening_ema",
            Decimal(12000),
            Decimal(2000),
            Decimal(11900),
            Decimal(100000),
            Decimal(0),
            Decimal(0),
            ask=Decimal(50),
            distance=100,
        )
        self.assertEqual((size["remaining"], size["risk_cap"], size["budget"]), (100, 60, 60))
