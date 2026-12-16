import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

from test_research import temporary

from quantlab.analytics import annual_breakdown
from quantlab.data.providers import NY, Alpaca
from quantlab.domain import instant
from quantlab.engine import backtest
from quantlab.extended import trade_bars, venue_sessions
from quantlab.jobs import Service
from quantlab.storage import Store


def eastern(value):
    return datetime.fromisoformat(value).replace(tzinfo=NY)


def trade(value, exchange="Q", price=100, conditions=None):
    return {
        "x": exchange,
        "t": eastern(value).isoformat(),
        "p": price,
        "s": 100,
        "c": ["T"] if conditions is None else conditions,
    }


class ExtendedBacktestTests(unittest.TestCase):
    def test_calendar_keeps_sunday_open_short_days_and_dst(self):
        windows = venue_sessions("nasdaq", date(2026, 12, 4), date(2027, 3, 16))
        first = date(2026, 12, 7)
        self.assertEqual(min(windows), first)
        self.assertEqual(windows[first][0][0], eastern("2026-12-06T21:00"))
        self.assertEqual(windows[first][0][1], eastern("2026-12-07T03:55"))
        self.assertEqual(windows[first][1][0], eastern("2026-12-07T04:00"))
        self.assertNotIn(date(2026, 12, 25), windows)
        self.assertEqual(windows[date(2026, 12, 24)][2][1], eastern("2026-12-24T13:00"))
        self.assertEqual(windows[date(2026, 12, 24)][3][1], eastern("2026-12-24T17:00"))
        self.assertEqual(windows[date(2027, 3, 15)][0][0].isoformat(), "2027-03-15T01:00:00+00:00")

    def test_bars_filter_venue_breaks_trade_conditions_and_incomplete_prices(self):
        day = date(2026, 12, 7)
        rows = [
            trade("2026-12-06T20:59"),
            trade("2026-12-06T21:00", price=101),
            trade("2026-12-06T21:01", price=103),
            trade("2026-12-06T21:02", price=1, conditions=["U"]),
            trade("2026-12-06T21:03", price=102),
            trade("2026-12-06T21:04", exchange="P"),
            trade("2026-12-07T00:00"),
            trade("2026-12-07T03:54"),
            trade("2026-12-07T03:55"),
            trade("2026-12-07T03:55", exchange="P"),
            trade("2026-12-07T04:00"),
            trade("2026-12-07T04:09"),
        ]
        cutoff = eastern("2026-12-07T04:09")
        nasdaq = trade_bars("AAPL", "Q", venue_sessions("nasdaq", day, day), cutoff, rows)
        self.assertEqual(
            [instant(b.time) for b in nasdaq],
            [
                eastern("2026-12-06T21:00"),
                eastern("2026-12-07T00:00"),
                eastern("2026-12-07T03:50"),
                eastern("2026-12-07T04:00"),
            ],
        )
        self.assertEqual({b.session for b in nasdaq}, {"2026-12-07"})
        first = nasdaq[0]
        self.assertEqual(
            (first.open, first.high, first.low, first.close, first.volume),
            (101, 103, 101, 102, 300),
        )
        arca = trade_bars("AAPL", "P", venue_sessions("nyse_arca", day, day), cutoff, rows)
        self.assertEqual(instant(arca[-1].time), eastern("2026-12-07T03:55"))

    def test_trade_pagination_and_sip_selection(self):
        with (
            patch(
                "quantlab.data.providers.credentials",
                return_value={
                    "ALPACA_API_KEY": "test-key",
                    "ALPACA_API_SECRET": "test-secret",
                },
            ),
            patch(
                "quantlab.data.providers.request_json",
                side_effect=[
                    {"trades": [{"i": 1}], "next_page_token": "second"},
                    {"trades": [{"i": 2}], "next_page_token": None},
                ],
            ) as request,
        ):
            start = eastern("2026-12-06T21:00")
            rows = list(Alpaca().sip_trades("AAPL", start, start + timedelta(hours=1)))
        self.assertEqual(rows, [{"i": 1}, {"i": 2}])
        first, second = [urlparse(call.args[0]) for call in request.call_args_list]
        self.assertEqual(first.path, "/v2/stocks/AAPL/trades")
        self.assertEqual(parse_qs(first.query)["feed"], ["sip"])
        self.assertEqual(parse_qs(second.query)["page_token"], ["second"])

    def test_recent_batch_saves_mode_and_trade_dates_with_a_single_download(self):
        rows = [
            trade(f"2026-12-06T21:{minute:02}", price=100 + minute / 50)
            for minute in range(0, 50, 5)
        ]
        payload = {
            "symbols": ["AAPL"],
            "strategies": ["sip_night_momentum", "overnight"],
            "period": "today",
            "feed": "sip",
            "session_mode": "23_5",
            "venue": "nasdaq",
        }
        with temporary() as path:
            store = Store(path)
            service = Service(store)
            with (
                patch("quantlab.jobs.batch_clock", return_value=eastern("2026-12-06T22:06")),
                patch("quantlab.extended.Alpaca") as alpaca,
            ):
                history = alpaca.return_value.sip_trades
                history.return_value = iter(rows)
                try:
                    task_id = service.submit_recent_batch(payload)
                finally:
                    service.pool.shutdown(wait=True)
                self.assertEqual(history.call_args.args[1], eastern("2026-12-06T21:00"))
                self.assertEqual(history.call_args.args[2], eastern("2026-12-06T21:50"))
                history.assert_called_once()
            task = service.tasks[task_id]
            self.assertEqual(task["status"], "complete", task)
            tested, skipped = task["result"]["outcomes"]
            self.assertEqual(tested["status"], "complete", tested)
            self.assertEqual(skipped["status"], "skipped")
            result = store.result(tested["run_id"])
            self.assertEqual(result["spec"]["session_mode"], "23_5")
            self.assertEqual(result["manifest"]["dataset"]["venue"], "nasdaq")
            self.assertEqual(result["equity"][0]["session"], "2026-12-07")
            (fill,) = result["trades"]
            self.assertEqual(instant(fill["entry_time"]), eastern("2026-12-06T21:30"))
            self.assertEqual(fill["entry_trade_date"], "2026-12-07")
            self.assertEqual(fill["exit_trade_date"], "2026-12-07")
            with self.assertRaisesRegex(ValueError, "23/5 mode"):
                service.prepare(
                    {
                        "dataset": result["spec"]["dataset"],
                        "strategy": "buy_hold",
                        "split": "final_holdout",
                    }
                )

    def test_annual_trade_summary_uses_exchange_trade_date(self):
        equity = [{"session": "2026-12-31", "equity": 1005}]
        fills = [
            {
                "exit_time": "2027-01-01T00:30:00+00:00",
                "exit_trade_date": "2026-12-31",
                "net_pnl": 5,
                "total_cost": 2,
            }
        ]
        (annual,) = annual_breakdown(equity, fills, 1000)
        self.assertEqual(annual["trades"], 1)

    def test_orders_expire_at_segment_boundaries_and_respect_the_limit(self):
        day = date(2026, 12, 7)
        for exchange, venue in (("Q", "nasdaq"), ("P", "nyse_arca")):
            with self.subTest(venue=venue):
                last_night = "2026-12-07T03:50" if exchange == "Q" else "2026-12-07T03:55"
                rows = [
                    trade(last_night, exchange),
                    trade("2026-12-07T04:00", exchange),
                    trade("2026-12-07T04:05", exchange, price=102),
                    trade("2026-12-07T04:10", exchange, price=102),
                ]
                bars = trade_bars(
                    "AAPL",
                    exchange,
                    venue_sessions(venue, day, day),
                    eastern("2026-12-07T04:15"),
                    rows,
                )
                metadata = {
                    "id": "test",
                    "source": "alpaca",
                    "symbols": ["AAPL"],
                    "timeframe": "5Min",
                    "start": day.isoformat(),
                    "end": day.isoformat(),
                    "session_mode": "23_5",
                    "venue": venue,
                }
                spec = {"strategy": "buy_hold", "session_mode": "23_5", "venue": venue}
                result = backtest(spec, metadata, {"AAPL": bars}, [])
                (fill,) = result["trades"]
                self.assertEqual(instant(fill["entry_time"]), eastern("2026-12-07T04:10"))
                self.assertEqual(result["metrics"]["rejected_entries"], 2)
