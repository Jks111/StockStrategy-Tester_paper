import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.domain import Bar
from quantlab.engine import backtest


class SidewaysExitTest(unittest.TestCase):
    def test_target_can_extend_then_raised_stop_catches_pullback(self):
        opening = datetime(2026, 11, 2, 14, 30, tzinfo=timezone.utc)
        day = opening.date().isoformat()
        closing = (opening + timedelta(hours=6, minutes=30)).isoformat()
        candles = [(100.2, 101, 100, 100.2)] * 13 + [
            (100.2, 100.64, 100.01, 100.60),
            (100.60, 100.85, 100.40, 100.81),
            (100.80, 100.88, 100.25, 100.35),
        ]
        bars = [
            Bar("A", (opening + timedelta(minutes=5 * i)).isoformat(), *prices, 10000, day, closing)
            for i, prices in enumerate(candles)
        ]
        meta = dict(
            id="fixture", source="fixture", timeframe="5Min", symbols=["A"], start=day, end=day
        )
        for moving, price, reason in [
            (False, 100.80, "Profit target"),
            (True, 100.3575, "Protective stop"),
        ]:
            with self.subTest(moving=moving):
                result = backtest(
                    {
                        "strategy": "sideways_intraday",
                        "params": {"moving_exits": moving},
                        "risk": {"spread_bps": 0, "slippage_bps": 0},
                    },
                    meta,
                    {"A": bars},
                    [],
                )
                (trade,) = result["trades"]
                self.assertAlmostEqual(trade["exit_price"], price)
                self.assertEqual(trade["exit_reason"], reason)
        for bounce, entry_index in [(False, 13), (True, 14)]:
            result = backtest(
                {"strategy": "sideways_intraday",
                 "params": {"fixed_target": True, "confirm_bounce": bounce},
                 "risk": {"spread_bps": 0, "slippage_bps": 0}},
                meta, {"A": bars}, [],
            )
            trade, = result["trades"]
            self.assertEqual(trade["entry_time"], bars[entry_index].time)
            self.assertAlmostEqual(trade["exit_price"], 100.80)
