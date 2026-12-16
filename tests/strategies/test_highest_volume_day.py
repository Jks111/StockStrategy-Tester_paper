import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from quantlab.calendars import sessions
from quantlab.data.highest_volume_day import historical_cap, levels, snapshot
from quantlab.domain import Bar
from quantlab.engine import backtest
from quantlab.recent import incompatibility
from quantlab.strategies import definition

DAY = "2025-01-07"
OPEN = datetime(2025, 1, 7, 14, 30, tzinfo=timezone.utc)


def candle(minute, o, h, low, c, vol):
    return Bar(
        "XYZ",
        (OPEN + timedelta(minutes=minute)).isoformat(),
        o,
        h,
        low,
        c,
        vol,
        DAY,
        (OPEN + timedelta(hours=6, minutes=30)).isoformat(),
    )


class HighestVolumeTests(unittest.TestCase):
    def setUp(self):
        self.pre = [candle(-35, 2, 2.35, 2, 2.30, 500_000)] + [
            candle(m, 2.30, 2.40, 2.30, 2.35, 300_000) for m in range(-30, 0, 5)
        ]
        self.regular = [
            candle(0, 2.38, 2.45, 2.33, 2.42, 500),
            candle(5, 2.42, 2.55, 2.35, 2.53, 500),
        ]
        self.reference = candle(-60, 2, 2.1, 1.95, 2, 2_000_000)

    def test_snapshot_and_real_engine(self):
        schedule = sessions("XNYS", "2023-12-04", DAY)
        daily = [replace(self.reference, session=d) for d in schedule if d < DAY]
        # Include a future-sized current daily bar; it must never enter the reference maximum.
        daily.append(replace(self.reference, session=DAY, volume=999_000_000))

        def history(symbols, start, end, timeframe, feed, **kwargs):
            return daily if timeframe == "1Day" else self.pre + self.regular

        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("quantlab.data.highest_volume_day.Alpaca") as api,
        ):
            api.return_value.history.side_effect = history
            Path(tmp, "hvd-market-caps.csv").write_text(
                "symbol,session,market_cap_usd,available_at,source,security_type\n"
                "XYZ,2025-01-07,200000000,2025-01-06T23:00:00Z,test,CS\n"
            )
            bars, meta = snapshot("XYZ", DAY, DAY, OPEN + timedelta(hours=7), "sip", Path(tmp))
        self.assertEqual(bars, self.regular)
        self.assertEqual(meta["hvd_counts"]["qualified_boxes"], 1)
        self.assertEqual(meta["hvd"]["XYZ"][DAY]["prior_max_volume"], 2_000_000)
        self.meta = dict(meta, id="fixture", start=DAY, end=DAY, symbols=["XYZ"])

        def run(bars, **params):
            return backtest(
                {"strategy": "highest_volume_day", "params": params}, self.meta, {"XYZ": bars}, []
            )

        result = run(bars)
        (trade,) = result["trades"]
        self.assertEqual(trade["entry_time"], bars[1].time)
        self.assertEqual(trade["exit_reason"], "Profit target")
        self.assertAlmostEqual(trade["exit_price"], 2.50 * 0.996)
        self.assertGreater(trade["total_cost"], 0)
        self.assertLess(trade["net_pnl"], trade["gross_pnl"])
        # Cross-session/late entries never fill, and a gap over the target is rejected.
        self.assertFalse(
            run([bars[0], replace(bars[1], time=(OPEN + timedelta(minutes=10)).isoformat())])[
                "trades"
            ]
        )
        self.assertFalse(run([bars[0], replace(bars[1], open=2.51)])["trades"])
        self.assertFalse(run([bars[0], replace(bars[1], open=2.39)])["trades"])
        both = run([bars[0], replace(bars[1], low=2.20)])
        self.assertIn("Stop", both["trades"][0]["exit_reason"])
        for rule in ("three_r", "five_percent"):
            unfinished = run([bars[0], replace(bars[1], high=2.45, close=2.44)], target_rule=rule)
            self.assertEqual(len(unfinished["open_positions"]), 1)
            self.assertNotEqual(unfinished["metrics"]["end_equity"], 1000)
        self.meta["hvd"]["XYZ"][DAY]["box"] = False
        self.assertFalse(run(bars)["trades"])
        self.assertEqual(len(run(bars, require_box=False)["trades"]), 1)

    def test_setup_invalidated_before_open_and_overhead_volume(self):
        self.assertFalse(
            levels(self.pre + [candle(-1, 2.30, 2.46, 2.29, 2.44, 100)], [self.reference], 1)["box"]
        )
        self.assertIsNone(levels(self.pre, [replace(self.reference, low=3, high=4)], 1))

    def test_cap_and_feed_are_point_in_time(self):
        row = dict(
            source="filing", available_at=OPEN.isoformat(), market_cap_usd="12", security_type="CS"
        )
        with self.assertRaisesRegex(ValueError, "before the open"):
            historical_cap("XYZ", DAY, "2025-01-06", OPEN, {("XYZ", DAY): row})
        with patch("quantlab.data.highest_volume_day.credentials", return_value={}):
            with self.assertRaisesRegex(ValueError, "Missing pre-open cap"):
                historical_cap("XYZ", DAY, "2025-01-06", OPEN, {})
        self.assertIn("SIP", incompatibility("XYZ", definition("highest_volume_day"), "1w", "iex"))
