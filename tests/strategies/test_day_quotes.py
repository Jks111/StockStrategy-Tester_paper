import sys
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from quantlab.domain import Bar, Context
from quantlab.strategies import fast_dollar_exit, intraday_reclaim
from scripts.replays import replay_intraday_reclaim
from scripts.replays.fast_entry_holdout import QuoteHistory, confirmed_breakout
from scripts.replays.replay_day_quotes import Quote, historical_updates, sample_updates, simulate


class QuoteReplayTests(unittest.TestCase):
    start = datetime(2026, 11, 20, 14, 35, tzinfo=timezone.utc)
    close = start + timedelta(hours=6)

    def test_follow_skips_holiday_and_resumes_after_early_close(self):
        with (
            TemporaryDirectory() as tmp,
            patch("scripts.replays.replay_intraday_reclaim.hist.STATE", Path(tmp)),
            patch("scripts.replays.replay_intraday_reclaim.datetime") as clock,
            patch("scripts.replays.replay_intraday_reclaim.run") as replay,
            patch("scripts.replays.replay_intraday_reclaim.time.sleep", side_effect=KeyboardInterrupt),
        ):
            for now in ("2026-11-27T18:16:00+00:00", "2026-11-30T15:01:00+00:00"):
                clock.now.return_value = datetime.fromisoformat(now)
                with self.assertRaises(KeyboardInterrupt):
                    replay_intraday_reclaim.follow("2026-11-26", ("sip",), False)
            times = [(c.args[2], c.kwargs["cutoff"].isoformat()) for c in replay.call_args_list]
            self.assertEqual(
                times,
                [
                    ("2026-11-27", "2026-11-27T18:00:00+00:00"),
                    ("2026-11-30", "2026-11-30T14:45:00+00:00"),
                ],
            )

    def test_reclaim_repeats_after_open_and_requires_consecutive_bars(self):
        # A midday opportunity with a later bar that would invalidate the recovery.
        start = self.start + timedelta(hours=2)
        bars = [
            Bar(
                "AAPL",
                (start + timedelta(minutes=5 * i)).isoformat(),
                o,
                max(o, c) + 0.02,
                min(o, c) - 0.02,
                c,
                100,
                "2026-11-20",
                self.close.isoformat(),
            )
            for i, (o, c) in enumerate(
                [
                    (99.7, 99.8),
                    (99.8, 100),
                    (100, 100.2),
                    (100.2, 100.0),
                    (100.05, 100.15),
                    (100.15, 99.5),
                ]
            )
        ]
        self.assertTrue(intraday_reclaim.evaluate(Context(bars, 4, [], {})))
        self.assertIsNone(
            intraday_reclaim.evaluate(Context(bars, 4, [], {"require_headroom": True}))
        )
        self.assertIsNone(intraday_reclaim.evaluate(Context(bars[:2] + bars[3:], 3, [], {})))
        gap = [replace(bars[0], time=self.start.isoformat()), *bars[1:]]
        self.assertIsNone(intraday_reclaim.evaluate(Context(gap, 4, [], {})))
        early = [replace(b, session_end=(start + timedelta(minutes=55)).isoformat()) for b in bars]
        self.assertIsNone(intraday_reclaim.evaluate(Context(early, 4, [], {})))

    def test_reclaim_size_and_delayed_open_position_replay(self):
        market = Mock()

        def latest(symbol, tick):
            price = D("100.40") if tick >= self.start + timedelta(minutes=2) else D(100)
            return [tick.isoformat(), str(price), str(price + D(".005"))]

        market.latest.side_effect = latest
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)

            def replay(available):
                return replay_intraday_reclaim.score(
                    ("2026-11-20", "AAPL", self.close, available, [self.start]), market, folder
                )

            partial = replay(self.start + timedelta(seconds=20))
            self.assertTrue(
                all(r["outcome"] == "position open at cutoff" and r["net"] is None for r in partial)
            )
            resolved = replay(self.close)
            self.assertEqual([r["outcome"] for r in resolved], ["target"] * 3)
            self.assertEqual([round(r["filled"]) for r in resolved], [500, 1500, 5000])
            self.assertTrue(
                all(
                    r["gross_mid"] - r["spread_cost"] - r["slippage"] - r["fees"] == r["net"]
                    for r in resolved
                )
            )
            market.latest.side_effect = AssertionError("Restart must reuse cached market data")
            self.assertEqual(replay(self.close), resolved)

    def test_breakout_requires_rising_first_bar_held_midpoint_and_close_above_high(self):
        first = Bar(
            "AAPL",
            self.start.isoformat(),
            100,
            100.40,
            99.80,
            100.30,
            500,
            "2026-11-20",
            self.close.isoformat(),
        )
        second = replace(first, low=100.10, high=100.50, close=100.41)
        self.assertTrue(confirmed_breakout(first, second))
        self.assertFalse(confirmed_breakout(first, replace(second, low=100.09)))
        self.assertFalse(confirmed_breakout(first, replace(second, close=first.high)))
        self.assertFalse(confirmed_breakout(replace(first, close=first.open), second))

    def test_alpaca_quote_lookup_bounds_history_at_poll_time(self):
        source = QuoteHistory(download=False)
        source.headers = {}
        response = {"quotes": [{"t": self.start.isoformat(), "bp": 100, "ap": 100.01}]}
        with patch("scripts.replays.fast_entry_holdout.request_json", return_value=response) as get:
            self.assertEqual(source.latest("AAPL", self.start)[1:], ["100", "100.01"])
        params = parse_qs(urlsplit(get.call_args.args[0]).query)
        self.assertEqual(
            params,
            dict(
                feed=["iex"],
                end=[self.start.isoformat()],
                start=[(self.start - timedelta(minutes=1)).isoformat()],
                sort=["desc"],
                limit=["1"],
            ),
        )

    def test_fast_net_budgets_follow_filled_amount_and_price(self):
        for fill, qty, gain, loss in [
            (D(125), D(8), D(2), D("1.50")),
            (D(125), D(2), D(".50"), D(".375")),
            (D(250), D(4), D(2), D("1.50")),
        ]:
            stop, target, actual_gain, actual_loss = fast_dollar_exit.levels(fill, qty, fill)
            self.assertEqual((actual_gain, actual_loss), (gain, loss))
            self.assertAlmostEqual(fast_dollar_exit.sale_value(target, qty) - fill * qty, gain)
            self.assertAlmostEqual(fast_dollar_exit.sale_value(stop, qty) - fill * qty, -loss)
        self.assertFalse(fast_dollar_exit.affordable_entry(D("99"), D("100"), D(1000)))

    def test_fast_quote_exit_on_target_trailing_stop_and_deadline(self):
        def tick(seconds, bid):
            stamp = self.start + timedelta(seconds=seconds)
            return Quote(stamp, stamp, D(bid), D(bid) + D(".01"))

        for follow, reason in [
            ([(20, "100.40")], "target"),
            ([(20, "100.20"), (40, "100.02")], "trailing stop"),
            ([(280, "100.00"), (300, "100.01")], "five-minute exit"),
        ]:
            details = {}
            result, _ = simulate(
                [tick(0, "100")] + [tick(t, p) for t, p in follow],
                self.start,
                self.close,
                None,
                True,
                fast=True,
                details=details,
            )
            self.assertEqual(result, reason)
            self.assertAlmostEqual(float(details["target"]), 3, places=5)
            self.assertEqual(details["hold"], follow[-1][0])

    def test_sampling_uses_only_received_updates_and_preserves_withdrawal(self):
        changes = [
            (self.start + timedelta(seconds=s), D(b), D(a))
            for s, b, a in [
                (0, "99", "100"),
                (20, "101", "102"),
                (20.01, "0", "0"),
                (44, "98", "99"),
            ]
        ]
        quotes = list(sample_updates(changes, self.start, self.start + timedelta(seconds=80)))
        self.assertEqual([q.bid for q in quotes], [99, 101, 0, 98])
        self.assertFalse(quotes[2].usable())

    def test_retries_narrower_entry_and_keeps_wide_spread_exit(self):
        def tick(seconds, bid, ask):
            t = self.start + timedelta(seconds=seconds)
            return Quote(t, t, D(bid), D(ask))

        quotes = [
            tick(1, "99", "100"),
            tick(20, "100", "100.10"),
            tick(40, "102", "102.1"),
            tick(60, "100.90", "103"),
        ]
        reason, pnl = simulate(quotes, self.start, self.close, D(1), True)
        self.assertEqual(reason, "trailing stop")
        self.assertGreater(pnl, 0)
        self.assertEqual(
            simulate(quotes[:1], self.start, self.close, D(1), True), ("spread filter", None)
        )
        self.assertEqual(
            simulate(quotes[:1], self.start, self.close, D(1), False), ("unresolved exit", None)
        )
        self.assertEqual(
            simulate(quotes[1:2], self.start, self.close, D(1), True), ("unresolved exit", None)
        )

    def test_pagination_and_nanosecond_boundary(self):
        rows = [dict(t="2026-11-20T14:35:00.000000001Z", bp=99, ap=100)]
        fake_get = Mock(
            side_effect=[
                dict(quotes=rows, next_page_token="page2"),
                dict(quotes=[], next_page_token=None),
            ]
        )
        with (
            patch("quantlab.data.quote_replay.Alpaca"),
            patch("quantlab.data.quote_replay.request_json", fake_get),
            patch("quantlab.data.quote_replay.time.sleep"),
        ):
            updates = list(historical_updates("AAPL", "iex", self.start, self.close))
        self.assertGreater(updates[0][0], self.start)
        self.assertIn("page_token=page2", fake_get.call_args.args[0])
