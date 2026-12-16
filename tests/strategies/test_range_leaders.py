import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.calendars import sessions
from quantlab.domain import Bar
from quantlab.engine import backtest


class RangeLeaderTest(unittest.TestCase):
    def test_decide_at_month_end_and_limit_fills_only_on_trade_through(self):
        days = list(sessions("XNYS", "2024-01-01", "2024-09-30").items())
        bars = {}
        for symbol in ("A", "B", "C", "D"):
            series = []
            for i, (day, (opening, close)) in enumerate(days):
                price = 90 if day < "2024-07-01" else 100 + i % 2
                high, low = price + 2, price - 2
                if day >= "2024-09-01":
                    price, low = 100, 99
                    high = 105 if day == "2024-09-03" else 106
                series.append(Bar(symbol, opening.isoformat(), price, high, low, price,
                                  500000, day, close.isoformat()))
            bars[symbol] = series
        meta = dict(id="test", source="fixture", timeframe="1Day", symbols=list(bars),
                    currency="USD", start="2024-08-30", end="2024-09-30")
        spec = dict(strategy="range_leaders", risk=dict(max_positions=3, spread_bps=0, slippage_bps=0))
        trades = backtest(spec, meta, bars, [])["trades"]
        self.assertEqual([t["symbol"] for t in trades], ["A", "B", "C"])
        for t in trades:
            self.assertEqual(t["entry_time"][:10], "2024-09-03")
            self.assertEqual(t["exit_time"][:10], "2024-09-04")
            self.assertEqual(t["exit_price"], 105)
