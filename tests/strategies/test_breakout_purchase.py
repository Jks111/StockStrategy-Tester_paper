import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.data.fx import usd_per_eur
from quantlab.domain import Bar
from quantlab.engine import backtest


class BreakoutPurchaseTest(unittest.TestCase):
    def test_fractional_purchase_uses_prior_ecb_rate_and_respects_budget(self):
        day = "2026-10-02"
        self.assertAlmostEqual(usd_per_eur(day), 1.1298)
        opening = datetime(2026, 10, 2, 13, 30, tzinfo=timezone.utc)
        candles = [(100.5, 101, 100, 100.5, 1000)] * 12 + [
            (100.8, 101.3, 100.7, 101.2, 2000),
            (101.2, 102.2, 101, 102, 1500),
        ]
        bars = [Bar("A", (opening + timedelta(minutes=5*i)).isoformat(), *candle, day,
                    day + "T20:00:00+00:00") for i, candle in enumerate(candles)]
        metadata = dict(id="test", source="fixture", timeframe="5Min", symbols=["A"],
                        currency="USD", start=day, end=day)
        result = backtest({"strategy": "sideways_breakout"}, metadata, {"A": bars}, [])
        trade, = result["trades"]
        principal = trade["quantity"] * trade["entry_price"]
        self.assertLessEqual(principal, 112.98)
        self.assertAlmostEqual(principal, 112.98, places=3)
