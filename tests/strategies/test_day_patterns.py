import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from quantlab.domain import Bar, Context
from quantlab.engine import backtest
from quantlab.strategies import load

DAY = "2026-11-27"
OPEN = datetime(2026, 11, 27, 14, 30, tzinfo=timezone.utc)
CLOSE = (OPEN + timedelta(hours=3, minutes=30)).isoformat()


def opening_bars():
    prior = OPEN - timedelta(days=2)
    history = [
        Bar(
            "AAPL",
            (prior + timedelta(minutes=5 * i)).isoformat(),
            99,
            99,
            99,
            99,
            100,
            prior.date().isoformat(),
            (prior + timedelta(hours=6, minutes=30)).isoformat(),
        )
        for i in range(15)
    ]
    return history + [Bar("AAPL", OPEN.isoformat(), 99, 100, 99, 100, 200, DAY, CLOSE)]


def bars_for(strategy):
    values = [(100, 102, 99, 100, 100)] * 6
    if strategy == "failed_breakdown":
        values += [(99, 101, 98, 100, 160)]
    elif strategy == "quiet_pullback":
        values[-2:] = [(101, 104, 100, 103, 100), (103, 103, 101, 102, 50)]
        values += [(102, 104, 101, 103.5, 110)]
    elif strategy == "compression_break":
        values[-3:] = [(100, 100.5, 99.5, 100, 100)] * 3
        values += [(100, 101.5, 100, 101, 160)]
    return [
        Bar("AAPL", (OPEN + timedelta(minutes=i * 5)).isoformat(), *row, DAY, CLOSE)
        for i, row in enumerate(values)
    ]


class DayPatternTests(unittest.TestCase):
    def test_same_candles_can_hit_a_raised_stop_or_survive_to_target(self):
        from scripts.replays.replay_day_patterns import path_exit

        first = replace(opening_bars()[-1], open=100, high=102, low=99, close=101)
        second = replace(
            first,
            time=(OPEN + timedelta(minutes=5)).isoformat(),
            open=101,
            high=106,
            low=101,
            close=105,
        )
        self.assertEqual(path_exit([first, second], 100, 2, high_first=True), 100)
        self.assertEqual(path_exit([first, second], 100, 2, high_first=False), 105)

    def test_atr_trail_scales_with_volatility_and_quantity_with_dollar_budget(self):
        history = opening_bars()
        meta = dict(
            id="fixture", timeframe="5Min", symbols=["AAPL"], source="mock", start=DAY, end=DAY
        )

        def position(half_range, capital):
            warm = [replace(b, high=99 + half_range, low=99 - half_range) for b in history[:-1]]
            first = replace(history[-1], high=99 + half_range, low=99 - half_range)
            fill = replace(
                first,
                time=(OPEN + timedelta(minutes=5)).isoformat(),
                open=100,
                high=100,
                low=100,
                close=100,
            )
            result = backtest(
                dict(
                    strategy="opening_ema_atr_trailing",
                    risk=dict(
                        capital=capital,
                        risk_fraction=0.001,
                        position_fraction=1,
                        spread_bps=0,
                        slippage_bps=0,
                    ),
                ),
                meta,
                {"AAPL": warm + [first, fill]},
                [],
            )
            return result["open_positions"][0]

        for half_range, capital, stop, target, qty in [
            (1, 1000, 96, 110, 0.25),
            (1, 2000, 96, 110, 0.5),
            (2, 1000, 92, 120, 0.125),
        ]:
            p = position(half_range, capital)
            self.assertEqual((p["stop"], p["target"], p["quantity"]), (stop, target, qty))

    def test_opening_ema_trail_ratchets_from_fill_and_exits_on_stop_or_target(self):
        history = opening_bars()
        meta = dict(
            id="fixture", timeframe="5Min", symbols=["AAPL"], source="mock", start=DAY, end=DAY
        )

        def replay(prices):
            series = history + [
                replace(
                    history[-1],
                    time=(OPEN + timedelta(minutes=i * 5)).isoformat(),
                    open=o,
                    high=h,
                    low=lo,
                    close=c,
                )
                for i, (o, h, lo, c) in enumerate(prices, 1)
            ]
            return backtest(
                {"strategy": "opening_ema_trailing", "risk": {"spread_bps": 0, "slippage_bps": 0}},
                meta,
                {"AAPL": series},
                [],
            )

        advance = (100, 102, 99, 101)
        (still_open,) = replay([advance])["open_positions"]
        self.assertEqual(
            (still_open["entry"], still_open["stop"], still_open["target"]), (100, 100, 105)
        )
        for prices, expected in [
            ([advance, (101, 101, 100, 100)], 100),
            ([advance, (99, 101, 98, 99)], 99),
            ([advance, (102, 106, 101, 105)], 105),
            ([(100, 102, 99, 99.5)], 100),
        ]:
            (trade,) = replay(prices)["trades"]
            self.assertEqual(trade["exit_price"], expected)

    def test_rules_require_completed_consecutive_bars_and_have_fixed_levels(self):
        for strategy, levels in [
            ("failed_breakdown", (98, 102)),
            ("quiet_pullback", (101, 107.25)),
            ("compression_break", (99.5, 102)),
        ]:
            with self.subTest(strategy=strategy):
                evaluate = load(strategy)
                bars = bars_for(strategy)
                signal = evaluate(Context(bars, 6, [], {}))
                self.assertEqual((signal.stop_price, signal.target_price), levels)
                self.assertIsNone(evaluate(Context(bars, 5, [], {})))
                bars[3] = replace(bars[3], time=bars[2].time)
                self.assertIsNone(evaluate(Context(bars, 6, [], {})))

    def test_engine_rejects_late_and_gapped_entries_and_uses_adverse_first(self):
        bars = bars_for("failed_breakdown")
        meta = dict(
            id="fixture", timeframe="5Min", symbols=["AAPL"], source="mock", start=DAY, end=DAY
        )

        def run(extra):
            return backtest({"strategy": "failed_breakdown"}, meta, {"AAPL": bars + [extra]}, [])

        next_bar = replace(
            bars[-1], time=(OPEN + timedelta(minutes=35)).isoformat(), open=100, high=103, low=97
        )
        (trade,) = run(next_bar)["trades"]
        self.assertEqual(trade["entry_time"], next_bar.time)
        self.assertIn("Stop", trade["exit_reason"])
        self.assertLess(trade["net_pnl"], trade["gross_pnl"])
        for skipped in (
            replace(next_bar, open=102.5),
            replace(next_bar, time=(OPEN + timedelta(minutes=40)).isoformat()),
        ):
            self.assertEqual(run(skipped)["metrics"]["rejected_entries"], 1)
