import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from test_research import TEST_ROOT, bar

from quantlab.instance import InstanceInUse
from quantlab.server import create_server
from quantlab.storage import Store


class RecentClock(datetime):
    @classmethod
    def now(cls, tz=None):
        timestamp = datetime(2026, 3, 18, 15, 2, tzinfo=timezone.utc)
        return timestamp.astimezone(tz) if tz else timestamp.replace(tzinfo=None)


class RecentAlpacaFixture:
    def __init__(self, earliest=date(2026, 2, 17)):
        self.earliest = earliest
        self.sessions = []
        self.bar_requests = []

    def request_json(self, url, headers):
        request = urllib.parse.urlsplit(url)
        params = dict(urllib.parse.parse_qsl(request.query))
        if request.path == "/v2/calendar":
            start = max(date.fromisoformat(params["start"]), self.earliest)
            end = date.fromisoformat(params["end"])
            self.sessions = [
                day.isoformat()
                for offset in range((end - start).days + 1)
                if (day := start + timedelta(days=offset)).weekday() < 5
            ]
            return [{"date": day, "open": "09:30", "close": "16:00"} for day in self.sessions]
        if request.path != "/v2/stocks/bars":
            raise AssertionError(f"Unexpected Alpaca request: {request.path}")
        self.bar_requests.append(params)
        rows = []
        for day in self.sessions:
            midnight = datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("America/New_York"))
            # Include premarket, after-hours and unfinished bars to exercise provider filtering.
            minutes = (
                range(565, 966, int(params["timeframe"][:-3]))
                if params["timeframe"] != "1Day"
                else (0,)
            )
            for minute in minutes:
                stamp = midnight + timedelta(minutes=minute)
                rows.append(
                    {"t": stamp.isoformat(), "o": 100, "h": 101, "l": 99, "c": 100, "v": 1000}
                )
        return {
            "bars": {
                symbol: rows for symbol in ("AAPL", "SPY") if symbol in params["symbols"].split(",")
            }
        }


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(dir=TEST_ROOT)
        cls.store = Store(cls.temp.name)
        cls.store.save_bars(
            [bar("2026-01-05"), bar("2026-01-06"), bar("2026-01-07")],
            {"source": "csv", "timeframe": "1Day"},
        )
        cls.server = create_server(0, cls.store)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
        cls.server.service.pool.shutdown(wait=True)
        cls.temp.cleanup()

    def request(self, path, body=None, headers=None):
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode() if body is not None else None,
            headers=headers or {},
        )
        return urllib.request.urlopen(request, timeout=5)

    def test_development_mode_rejects_even_authenticated_worker_requests(self):
        with patch("quantlab.machine.paper_enabled", return_value=False):
            with self.request("/api/bootstrap") as response:
                boot = json.load(response)
            self.assertFalse(boot["paper_enabled"])
            headers = {"X-Quantlab-Token": boot["token"]}
            for path, action in (("/api/paper-basket", "start"), ("/api/worker", "once"),
                                 ("/api/worker", "start")):
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    self.request(path, {"action": action, "paper_enabled": True}, headers)
                with denied.exception as response:
                    self.assertEqual(response.code, 400)
                    self.assertIn("Development mode", json.load(response)["error"])
                with self.request(path) as response:
                    self.assertFalse(json.load(response)["running"])

    def test_weekly_observation_controls_never_start_or_change_trading(self):
        path = "/api/paper-basket/weekly-observation"
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        with patch.object(self.server.basket, "command", side_effect=AssertionError), patch.object(
            self.server.basket, "broker", side_effect=AssertionError
        ):
            shadow = "/api/paper-basket/ac-shadow"
            health = "/api/paper-basket/insider-health"
            with self.request(health) as response:
                status = json.load(response)
                self.assertEqual(status["missed"], [])
                self.assertIsInstance(status["configured"], bool)
            with self.assertRaises(urllib.error.HTTPError) as denied:
                self.request(health, {"action": "start"}, headers)
            self.assertEqual(denied.exception.code, 404)
            denied.exception.close()
            with self.request(shadow) as response:
                self.assertIn("calendar", json.load(response))
            with self.assertRaises(urllib.error.HTTPError) as denied:
                self.request(shadow, {"action": "start"}, headers)
            self.assertEqual(denied.exception.code, 404)
            denied.exception.close()
            for url in ("/weekly-observation.css", "/weekly-observation.js"):
                with self.request(url) as response:
                    self.assertEqual(response.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as denied:
                self.request(path, {"action": "pause"})
            self.assertEqual(denied.exception.code, 403)
            denied.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as denied:
                self.request(path, {"action": "start"}, headers)
            self.assertEqual(denied.exception.code, 400)
            denied.exception.close()
            for action, expected in (("pause", False), ("resume", True)):
                with self.request(path, {"action": action}, headers) as response:
                    self.assertTrue(json.load(response)["ok"])
                with self.request(path) as response:
                    data = json.load(response)
                self.assertEqual(data["enabled"], expected)
                self.assertIsNone(data["comparison"])

    def test_live_worker_read_only_monitor(self):
        with patch.object(self.server.basket, "broker", side_effect=AssertionError):
            with self.request("/api/paper-basket/activity") as response:
                data = json.load(response)
            self.assertFalse(data["running"])
            self.assertEqual(data["check"]["steps"], [])
            with self.request("/api/paper-basket/activity?cursor=" + data["cursor"]) as response:
                self.assertNotIn("events", json.load(response))
        for path in ("/live-worker.js", "/live-worker.css"):
            with self.request(path) as response:
                self.assertEqual(response.status, 200)

    def test_worker_returns_are_read_only_and_link_the_selected_week(self):
        with (
            patch.object(self.server.basket, "broker", side_effect=AssertionError),
            patch("quantlab.worker_returns.local_day", return_value="2026-12-18"),
            self.request("/api/paper-basket/returns?day=2026-12-08") as response,
        ):
            data = json.load(response)
        self.assertEqual(data["version"]["start"], "2026-12-14")
        self.assertEqual(data["week"]["start"], "2026-12-07")
        self.assertEqual(len(data["week"]["days"]), 7)
        for path in ("/worker-reports.css", "/worker-reports.js"):
            with self.request(path) as response:
                self.assertEqual(response.status, 200)

    def test_disconnect_during_response(self):
        handler_type = self.server.RequestHandlerClass
        for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            for stage in ("headers", "body"):
                with self.subTest(error=error, stage=stage):
                    handler = Mock(close_connection=False)
                    writer = handler.end_headers if stage == "headers" else handler.wfile.write
                    writer.side_effect = error()
                    handler_type.send(handler, {"ok": True})
                    self.assertTrue(handler.close_connection)
                    writer.assert_called_once()
                    if stage == "headers":
                        handler.wfile.write.assert_not_called()

    def test_bootstrap_has_no_credentials(self):
        with self.request("/api/bootstrap") as response:
            body = json.load(response)
        self.assertIn("token", body)
        self.assertNotIn("ALPACA_API_SECRET", json.dumps(body))
        ids = {s["id"] for s in body["strategies"]}
        self.assertTrue({"spy_open_close_linear", "spy_open_close_forest", "buy_hold"} <= ids)

    def test_chart_window_samples_latest_sessions_and_preserves_endpoints(self):
        days = ["2026-01-05", "2026-01-06", "2026-01-08"]
        rows = [
            replace(bar(day), time=f"{day}T14:{minute:02}:00+00:00")
            for day in days
            for minute in (30, 35, 40)
        ]
        meta = self.store.save_bars(rows, {"source": "csv", "timeframe": "5Min"})
        path = f"/api/bars?dataset={meta['id']}&symbol=SPY&limit=3"
        with self.request(path) as response:
            self.assertEqual([r["time"] for r in json.load(response)], [b.time for b in rows[-3:]])
        with self.request(path + "&sessions=2") as response:
            self.assertEqual([r["time"] for r in json.load(response)], [rows[i].time for i in (3, 5, 8)])
        with self.request(path + "&sessions=0") as response:
            self.assertEqual([r["time"] for r in json.load(response)], [rows[i].time for i in (0, 4, 8)])

    def test_company_network_uses_saved_evidence_and_verified_relationships(self):
        root = self.store.root / "company_profiles"
        root.mkdir(exist_ok=True)
        document = "https://www.govinfo.gov/content/pkg/FR-example/html/example.htm"
        common = {"source": "govinfo_foreign_sales", "event_type": "possible_foreign_sale",
                  "source_url": document, "publication_date": "2026-11-20"}
        (root / "LMT.txt").write_text((json.dumps({**common, "ticker": "LMT"}) + "\n") * 2, encoding="utf8")
        (root / "RTX.txt").write_text(json.dumps({**common, "ticker": "RTX"}) + "\n", encoding="utf8")
        (root / "NOC.txt").write_text(json.dumps({"ticker": "NOC", "source": "sec_edgar",
                                                  "source_url": "javascript:alert(1)"}) + "\n", encoding="utf8")
        with self.request("/api/company-network") as response:
            body = json.load(response)
        self.assertEqual({n["id"] for n in body["nodes"] if n["kind"] == "company"}, {"LMT", "NOC", "RTX"})
        self.assertTrue(any(e["kind"] == "corporate" and e["to"] == "sikorsky" for e in body["edges"]))
        shared, = [e for e in body["edges"] if e["kind"] == "shared"]
        self.assertEqual((shared["from"], shared["to"], shared["url"], shared["count"]), ("LMT", "RTX", document, 1))
        connection, = [e for e in body["edges"] if e["from"] == "LMT" and e["to"] == "govinfo"]
        self.assertEqual(connection["count"], 1)
        self.assertNotIn("javascript:", json.dumps(body))

    def test_post_requires_session_token(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/api/sample", {})
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_legacy_import_is_limited_to_named_local_snapshots(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        folder = self.store.root / "imports"
        folder.mkdir(exist_ok=True)
        snapshot = folder / "test snapshot.db"
        db = sqlite3.connect(snapshot)
        try:
            with db:
                db.execute("CREATE TABLE simulations(symbol,insider,snapshot_date,total_insider_shares,weighted_avg_price)")
                db.execute("INSERT INTO simulations VALUES('QAA','Example','2026-01-02',8,20)")
        finally:
            db.close()
        before = snapshot.read_bytes()
        with self.request("/api/import/legacy", {"path": snapshot.name}, headers) as response:
            self.assertEqual(json.load(response)["added"], 1)
        self.assertEqual(snapshot.read_bytes(), before)
        for value in (str(snapshot), "../test.db", "subfolder/test.db", "test.sqlite", "missing.db", None):
            with self.subTest(value=value), self.assertRaises(urllib.error.HTTPError) as error:
                self.request("/api/import/legacy", {"path": value}, headers)
            with error.exception as response:
                self.assertEqual(response.code, 400)
                self.assertNotIn(str(folder), json.load(response)["error"])

    def test_unexpected_error_text_stays_out_of_responses(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        for method, path, body in (
            ("overview", "/api/database", None),
            ("put_events", "/api/import/insiders", {"text": ""}),
        ):
            with (
                self.subTest(method=method),
                patch.object(self.store, method, side_effect=OSError("private-file-name")),
                self.assertLogs("quantlab.errors") as messages,
                self.assertRaises(urllib.error.HTTPError) as error,
            ):
                self.request(path, body, headers)
            with error.exception as response:
                self.assertEqual(response.code, 500)
                self.assertNotIn("private-file-name", json.load(response)["error"])
            self.assertNotIn("private-file-name", str(messages.output))
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/api/bars?limit=invalid-private-number")
        with error.exception as response:
            self.assertEqual(response.code, 400)
            self.assertNotIn("invalid-private-number", json.load(response)["error"])

    def test_research_refresh_reuses_an_active_task(self):
        finished = threading.Event()

        def collect(root, progress):
            try:
                self.assertEqual(root, self.store.root)
                finished.wait(5)
                progress(7)
                return [{"source": "Fixture", "status": "Complete"}]
            finally:
                finished.set()

        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        with patch("quantlab.server.refresh_research", side_effect=collect):
            try:
                with self.request("/api/research-refresh", {}, headers) as response:
                    first = json.load(response)
                with self.request("/api/research-refresh", {}, headers) as response:
                    self.assertEqual(json.load(response), first)
                with self.request("/api/research-refresh") as response:
                    self.assertEqual(json.load(response)["id"], first["task_id"])
            finally:
                finished.set()
            for _ in range(50):
                with self.request("/api/research-refresh") as response:
                    task = json.load(response)
                if task["status"] == "complete":
                    break
                time.sleep(0.02)
        self.assertEqual(task["result"], [{"source": "Fixture", "status": "Complete"}])

    def test_research_catalog_clean_and_search(self):
        directory = self.store.root / "contract_announcements"
        directory.mkdir(exist_ok=True)
        input_file = directory / "sam.txt"
        row = {"source": "sam", "source_id": "notice", "first_observed_at_utc": "2026-11-22T00:00:00Z",
               "posted_at_source": "2026-11-20 12:00:00", "award_date": "2027-11-20",
               "source_url": "https://sam.gov/opp/notice/view",
               "source_record": {"Awardee": "Lockheed Martin Corporation", "Title": "<b>Example contract</b>", "Award$": "$1,250"}}
        data = "\n".join((json.dumps(row), json.dumps(row), "{invalid")) + "\n"
        input_file.write_text(data, encoding="utf8")
        from quantlab.research_data import rebuild
        result = rebuild(self.store.root)
        self.assertEqual((result["records"], result["duplicates"], result["skipped"]), (1, 1, 1))
        self.assertEqual(input_file.read_text(encoding="utf8"), data)
        with self.request("/api/research-data?ticker=LMT&q=Example") as response:
            listing = json.load(response)
        record, = listing["rows"]
        self.assertEqual(record["title"], "Example contract")
        self.assertEqual(record["amount_usd"], "1250")
        self.assertEqual((record["date"], record["sort_date"]), ("2027-11-20", "2026-11-20"))
        self.assertEqual(record["details"]["raw_line"], 1)

    def test_spy_report_summary_and_download(self):
        with self.request("/api/spy-open-close") as response:
            self.assertIsNone(json.load(response))
        dataset = "1" * 16
        path = self.store.root / "experiments" / "spy-open-close" / dataset / "report.json"
        path.parent.mkdir(parents=True)
        report = {
            "dataset": {"id": dataset}, "capital": 1000, "allocation": 0.2,
            "per_side_bps": 4, "fee_per_fill": 0.01,
            "periods": {"holdout": {"start": "2024-01-02", "end": "2025-12-31",
                                    "arms": {}, "trades": []}}, "predictions": [],
        }
        path.write_text(json.dumps(report), encoding="utf8")
        with self.request("/api/spy-open-close") as response:
            summary = json.load(response)
            self.assertEqual(summary["dataset"], dataset)
            self.assertNotIn("predictions", summary)
            self.assertNotIn("trades", summary["periods"]["holdout"])
        with self.request("/api/spy-open-close/report?dataset=" + dataset) as response:
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertEqual(json.load(response), report)

    def test_duplicate_listener_does_not_initialize_service(self):
        with patch("quantlab.server.Service") as service:
            with self.assertRaises(InstanceInUse):
                create_server(self.port, self.store)
            with self.assertRaises(InstanceInUse) as duplicate:
                create_server(0, Store(self.store.root / "."))
            self.assertEqual(duplicate.exception.running_port(), self.port)
            service.assert_not_called()

    def test_workspace_lock_releases_after_close_or_failed_bind(self):
        test_store = Store(tempfile.mkdtemp(dir=self.temp.name))
        with self.assertRaises(OSError) as occupied:
            create_server(self.port, test_store)
        self.assertNotIsInstance(occupied.exception, InstanceInUse)
        with create_server(0, test_store):
            with self.assertRaises(InstanceInUse):
                create_server(0, test_store)
        with create_server(0, test_store) as restarted:
            self.assertGreater(restarted.server_port, 0)

    def test_paper_staging_is_shared_and_idempotent(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        route = "/api/paper-basket/staged"
        item = {"symbol": "GPI", "strategy": "buy_hold", "backtest_id": "recent-123456789"}
        with self.request(route, {"action": "add", "entries": [item]}, headers) as response:
            first, = json.load(response)["entries"]
        with self.request(route, {"action": "add", "entries": [item]}, headers) as response:
            self.assertEqual(json.load(response)["entries"], [first])
        with self.request(route) as response:
            self.assertEqual(json.load(response)["entries"], [first])
        self.assertEqual(first["backtest_id"], item["backtest_id"])
        with self.request(route, {"action": "remove", "entries": [item]}, headers) as response:
            self.assertEqual(json.load(response)["entries"], [])

    def test_recent_rejects_unsupported_input(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        valid = {"symbol": "AAPL", "strategy": "buy_hold", "period": "1w", "feed": "iex"}
        with patch("quantlab.data.providers.request_json") as provider:
            for field, value in (
                ("symbol", "AAPL,MSFT"),
                ("strategy", "unknown_strategy"),
                ("period", "5w"),
                ("feed", "unknown_feed"),
            ):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        self.request("/api/recent", {**valid, field: value}, headers)
                    with error.exception as response:
                        self.assertEqual(response.code, 400)
                        self.assertIn("error", json.load(response))
            provider.assert_not_called()

    def test_recent_completes_synchronously_for_each_period_and_feed(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        alpaca = RecentAlpacaFixture()
        credentials = {"ALPACA_API_KEY": "test-key", "ALPACA_API_SECRET": "test-secret"}
        with (
            patch("quantlab.recent.datetime", RecentClock),
            patch("quantlab.data.providers.credentials", return_value=credentials),
            patch("quantlab.data.providers.request_json", side_effect=alpaca.request_json),
        ):
            expected_starts = {
                "today": "2026-03-18",
                "1w": "2026-03-12",
                "2w": "2026-03-05",
                "3w": "2026-02-26",
                "4w": "2026-02-19",
                "3m": "2025-12-18",
                "6m": "2025-09-18",
                "1y": "2025-03-18",
            }
            for period, start in expected_starts.items():
                for feed in ("iex", "sip"):
                    with self.subTest(period=period, feed=feed):
                        strategy = "opening_ema" if period == "today" else "regression_trend"
                        payload = {
                            "symbol": "AAPL",
                            "strategy": strategy,
                            "period": period,
                            "feed": feed,
                        }
                        with self.request("/api/recent", payload, headers) as response:
                            self.assertEqual(response.status, 200)
                            body = json.load(response)
                        self.assertEqual(set(body), {"run_id"})
                        self.assertIsInstance(body["run_id"], str)
                        self.assertTrue(body["run_id"])
                        with self.request(f"/api/results/{body['run_id']}") as response:
                            result = json.load(response)
                        query = alpaca.bar_requests[-1]
                        self.assertEqual(query["symbols"], "AAPL")
                        self.assertEqual(query["feed"], feed)
                        self.assertEqual(result["manifest"]["run_id"], body["run_id"])
                        self.assertEqual(result["spec"]["strategy"], strategy)
                        self.assertEqual(result["spec"]["symbols"], ["AAPL"])
                        self.assertEqual(result["spec"]["start"], start)
                        dataset = result["manifest"]["dataset"]
                        self.assertLess(query["start"], start)
                        if period == "today" or period.endswith("w"):
                            self.assertLess(dataset["start"], start)
                        sessions = [point["session"] for point in result["equity"]]
                        if period == "today":
                            self.assertEqual(query["timeframe"], "5Min")
                            self.assertEqual(sessions, ["2026-03-18"])
                            self.assertEqual(dataset["timeframe"], "5Min")
                            with self.request(
                                f"/api/bars?dataset={dataset['id']}&symbol=AAPL"
                            ) as response:
                                bars = [
                                    b for b in json.load(response) if b["session"] == sessions[0]
                                ]
                            self.assertEqual(len(bars), 18 if feed == "iex" else 15)
                            self.assertEqual(bars[0]["time"], "2026-03-18T13:30:00+00:00")
                            end = "14:55" if feed == "iex" else "14:40"
                            self.assertEqual(bars[-1]["time"], f"2026-03-18T{end}:00+00:00")
                        else:
                            self.assertEqual(dataset["timeframe"], "1Day")
                            if period.endswith("w"):
                                self.assertEqual(len(sessions), 5 * int(period[0]) - 1)
                            self.assertEqual(sessions[-1], "2026-03-17")

    def test_recent_batch_isolates_failures_and_reuses_downloads(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        alpaca = RecentAlpacaFixture()
        with (
            patch("quantlab.recent.datetime", RecentClock),
            patch(
                "quantlab.data.providers.credentials",
                return_value={
                    "ALPACA_API_KEY": "test-key",
                    "ALPACA_API_SECRET": "test-secret",
                },
            ),
            patch("quantlab.data.providers.request_json", side_effect=alpaca.request_json),
        ):
            with self.request(
                "/api/recent-batch",
                {
                    "symbols": ["MSFT", "AAPL", "aapl"],
                    "strategies": ["regression_trend", "opening_ema", "opening_range"],
                    "period": "today",
                    "feed": "iex",
                },
                headers,
            ) as response:
                self.assertEqual(response.status, 202)
                task_id = json.load(response)["task_id"]
            for _ in range(100):
                with self.request(f"/api/tasks/{task_id}") as response:
                    task = json.load(response)
                if task["status"] in ("complete", "failed"):
                    break
                time.sleep(0.05)
            self.assertEqual(task["status"], "complete", task.get("error"))
            self.assertEqual(task["progress"], {"processed": 6, "total": 6})
            outcomes = task["result"]["outcomes"]
            self.assertEqual(
                [r["status"] for r in outcomes],
                ["skipped", "failed", "failed", "skipped", "complete", "complete"],
            )
            self.assertEqual([q["symbols"] for q in alpaca.bar_requests], ["MSFT", "SPY", "AAPL"])
            with self.request("/api/stock-backtest-history") as response:
                history = {row["run_id"]: row for row in json.load(response)}
            for row in outcomes[-2:]:
                with self.request(f"/api/results/{row['run_id']}") as response:
                    result = json.load(response)
                self.assertEqual(result["spec"]["symbols"], ["AAPL"])
                self.assertEqual(result["spec"]["strategy"], row["strategy"])
                self.assertEqual(result["spec"]["risk"]["capital"], 10000)
                self.assertEqual(row["net_pnl"], round(result["metrics"]["end_equity"] - 10000, 2))
                self.assertEqual((row["trades"], row["wins"], row["win_rate"]), (0, 0, None))
                saved = history[row["run_id"]]
                for field in ("symbol", "strategy", "start", "end", "net_pnl", "wins", "win_rate"):
                    self.assertEqual(saved[field], row[field])
                self.assertEqual(saved["feed"], "iex")

    def test_dataroma_comparison_saves_and_ranks_matched_returns(self):
        test_store = Store(tempfile.mkdtemp(dir=self.temp.name))
        server = create_server(0, test_store)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        baseline = {"symbol": "AAPL", "net_pnl": 5}
        sample = {"symbol": "AAPL", "strategy": "opening_ema", "status": "complete", "run_id": "result",
                  "start": "2026-03-01", "end": "2026-03-17", "comparisons": [baseline]}
        first = {"symbols": ["AAPL"], "outcomes": [
            {**sample, "name": "Cash", "trades": 0, "net_pnl": 0},
            {**sample, "name": "Active", "trades": 1, "net_pnl": -2},
            {**sample, "name": "No benchmark", "trades": 2, "net_pnl": 100, "comparisons": []},
            {**sample, "name": "Failed", "status": "failed"},
        ]}
        test_store.save_stock_batch("study", {**first, "study": "dataroma"})
        test_store.save_stock_batch("other", {**first, "study": "other"})
        with urllib.request.urlopen(f"{base}/api/dataroma/backtest", timeout=5) as response:
            data = json.load(response)
        self.assertEqual(data["report"]["study"], "dataroma")
        row, = data["ranking"]
        self.assertEqual((row["ranked"], row["beat_hold"], row["idle"]), (1, 0, 1))
        self.assertEqual(row["winner"]["name"], "Active")
        self.assertEqual(row["winner"]["excess"], -7)

    def test_dataroma_stock_dialog_runs_worker_strategies_and_open_benchmark(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        with self.request("/api/dataroma") as response:
            paper_strategies = json.load(response)["paper_strategies"]
        self.assertIn("buy_hold", paper_strategies)
        expected = ["buy_hold", *(key for key in paper_strategies if key != "buy_hold")]
        alpaca = RecentAlpacaFixture(date(2026, 1, 1))
        with (
            patch("quantlab.dataroma_backtest.saved", return_value={"ratings": [{"ticker": "AAPL"}]}),
            patch("quantlab.recent.datetime", RecentClock),
            patch("quantlab.data.providers.credentials", return_value={"ALPACA_API_KEY": "key", "ALPACA_API_SECRET": "secret"}),
            patch("quantlab.data.providers.request_json", side_effect=alpaca.request_json),
            patch("quantlab.jobs.replay_fast_quotes", return_value={"status": "complete", "net_pnl": 2, "trades": 1}) as replay,
        ):
            with self.request("/api/dataroma/stock-backtest", {"symbol": "AAPL"}, headers) as response:
                task_id = json.load(response)["task_id"]
            for _ in range(120):
                with self.request(f"/api/tasks/{task_id}") as response:
                    task = json.load(response)
                if task["status"] in {"complete", "failed"}:
                    break
                time.sleep(0.05)
            self.assertEqual(task["status"], "complete", task.get("error"))
            replay.assert_not_called()
        with self.request("/api/dataroma/stock-backtest?symbol=AAPL") as response:
            saved = json.load(response)
        report = saved["report"]
        self.assertEqual(report["period"], "1m")
        self.assertEqual([row["strategy"] for row in report["outcomes"]], expected)
        self.assertIsNone(saved["task_id"])
        baseline = report["outcomes"][0]
        self.assertEqual((baseline["start"], baseline["end"]), ("2026-02-17", "2026-03-17"))
        with self.request(f"/api/results/{baseline['run_id']}") as response:
            trade, = json.load(response)["trades"]
        self.assertEqual(trade["entry_time"], "2026-02-17T14:30:00+00:00")
        self.assertNotIn("fast_dollar_exit", expected)

    def test_deep_backtest_saves_windows_and_matched_references(self):
        with self.request("/api/bootstrap") as response:
            headers = {"X-Quantlab-Token": json.load(response)["token"]}
        alpaca = RecentAlpacaFixture(date(2026, 1, 1))
        with (
            patch("quantlab.recent.datetime", RecentClock),
            patch(
                "quantlab.data.providers.credentials",
                return_value={
                    "ALPACA_API_KEY": "test-key",
                    "ALPACA_API_SECRET": "test-secret",
                },
            ),
            patch("quantlab.data.providers.request_json", side_effect=alpaca.request_json),
        ):
            with self.request(
                "/api/recent-batch",
                {
                    "symbols": ["AAPL"],
                    "strategies": ["opening_ema"],
                    "period": "today",
                    "mode": "deep",
                    "feed": "iex",
                },
                headers,
            ) as response:
                task_id = json.load(response)["task_id"]
            for _ in range(150):
                with self.request(f"/api/tasks/{task_id}") as response:
                    task = json.load(response)
                if task["status"] in ("complete", "failed"):
                    break
                time.sleep(0.05)
        self.assertEqual(task["status"], "complete", task.get("error"))
        self.assertEqual(task["progress"], {"processed": 8, "total": 8})
        report = task["result"]
        with self.request(
            f"/api/stock-backtest-batches/{report['batch_id']}?format=json"
        ) as response:
            self.assertIn("attachment", response.headers["Content-Disposition"])
            self.assertEqual(json.load(response), report)
        with self.request("/api/stock-backtest-batches") as response:
            self.assertIn(report["batch_id"], {row["id"] for row in json.load(response)})
        self.assertEqual(report["window_end_offsets_days"], list(range(1, 51, 7)))
        outcomes = report["outcomes"]
        self.assertEqual(len(outcomes), 8)
        self.assertEqual([q["symbols"] for q in alpaca.bar_requests], ["AAPL", "SPY"])
        for i, outcome in enumerate(outcomes):
            self.assertEqual(outcome["status"], "complete", outcome.get("message"))
            self.assertEqual(outcome["window"], i + 1)
            if i:
                self.assertLess(outcome["end"], outcomes[i - 1]["start"])
            self.assertEqual([ref["symbol"] for ref in outcome["comparisons"]], ["AAPL", "SPY"])
            for ref in outcome["comparisons"]:
                with self.request(f"/api/results/{ref['run_id']}") as response:
                    result = json.load(response)
                spec = result["spec"]
                self.assertEqual((spec["start"], spec["end"]), (outcome["start"], outcome["end"]))
                self.assertEqual(spec["risk"]["position_fraction"], 1)
                self.assertEqual(spec["risk"]["capital"], 10000)
                self.assertEqual(spec["split"], "stock_reference")

    def test_cross_origin_blocked_even_with_token(self):
        with self.request("/api/bootstrap") as response:
            token = json.load(response)["token"]
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(
                "/api/sample", {}, {"X-Quantlab-Token": token, "Origin": "https://outside.example"}
            )
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_dns_rebinding_host_rejected(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("/api/bootstrap", headers={"Host": "outside.example"})
        self.assertEqual(error.exception.code, 403)
        error.exception.close()

    def test_static_traversal_and_live_order_route_absent(self):
        for path in ("/../.env", "/api/orders", "/api/live-order"):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.request(path)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()

    def test_csv_export_matches_saved_trades(self):
        spec = {"dataset": self.store.datasets()[0]["id"], "strategy": "buy_hold"}
        run_id = self.store.create_run(spec)
        result = {"manifest": {}, "trades": [{"symbol": "SPY", "net_pnl": 5}]}
        self.store.save_result(run_id, result)
        with self.request(f"/api/results/{run_id}?format=csv") as response:
            self.assertIn("symbol,net_pnl", response.read().decode())
            self.assertIn("attachment", response.headers["Content-Disposition"])


class DashboardLifetimeTests(unittest.TestCase):
    def launch(self, *, keep_running=False):
        root = self.enterContext(tempfile.TemporaryDirectory(dir=TEST_ROOT))
        self.store = Store(root)
        server = self.server = create_server(0, self.store, keep_running=keep_running)
        server.close_delay = 0.3
        self.base = f"http://127.0.0.1:{server.server_port}"

        def run():
            with server:
                server.serve_forever(poll_interval=0.02)

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join, 3)
        self.addCleanup(server.shutdown)
        with urllib.request.urlopen(self.base, timeout=5) as response:
            html = response.read().decode()
        self.assertIn('src="/dashboard-session.js"', html)
        self.token = html.split('data-session="')[1].split('"')[0]
        self.assertNotEqual(self.token, "__DASHBOARD_TOKEN__")

    def post(self, action, token=None):
        request = urllib.request.Request(
            self.base + "/api/dashboard/" + action, data=b"{}",
            headers={"X-Quantlab-Token": self.token if token is None else token},
        )
        return self.enterContext(urllib.request.urlopen(request, timeout=5))

    def connect(self):
        stream = self.post("session")
        self.assertEqual(stream.readline(), b": connected\n")
        return stream

    def wait_for_disconnect(self, remaining):
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            with self.server.control_lock:
                if self.server.dashboards == remaining:
                    return
            time.sleep(0.01)
        self.fail("Server did not observe browser disconnect")

    def test_reload_and_other_tabs_keep_workers_alive_until_last_disconnect(self):
        self.launch()
        server = self.server
        for controller, stop in ((server.basket, server.basket.stop),
                                 (server.worker, server.worker.stop_event)):
            controller.thread = threading.Thread(target=stop.wait, daemon=True)
            controller.thread.start()
        first = self.connect()
        other = self.connect()
        first.close()
        self.wait_for_disconnect(1)
        self.assertIsNone(server.close_at)
        other.close()
        self.wait_for_disconnect(0)
        self.assertIsNotNone(server.close_at)
        with self.assertRaises(InstanceInUse) as pending:
            create_server(0, self.store)
        self.assertIsNone(pending.exception.running_port(timeout=0))
        refreshed = self.connect()
        self.assertIsNone(server.close_at)
        self.assertEqual(pending.exception.running_port(), server.server_port)
        self.thread.join(0.45)
        self.assertTrue(self.thread.is_alive())
        self.assertFalse(server.basket.stop.is_set())
        self.assertFalse(server.worker.stop_event.is_set())
        refreshed.close()
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        self.assertFalse(server.worker.thread.is_alive())
        self.assertFalse(server.basket.thread.is_alive())
        with create_server(server.server_port, self.store) as restarted:
            self.assertNotEqual(restarted.instance.id, server.instance.id)

    def test_quit_requires_current_token_and_prevents_new_worker_starts(self):
        self.launch()
        for action in ("session", "quit"):
            with self.assertRaises(urllib.error.HTTPError) as error:
                self.post(action, "stale")
            self.assertEqual(error.exception.code, 403)
            error.exception.close()
        self.assertIsNone(self.server.close_at)
        self.connect()
        self.assertTrue(json.load(self.post("quit"))["ok"])
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())
        with self.assertRaisesRegex(ValueError, "shutting down"):
            self.server.worker_command(Mock(), {"action": "start"})

    def test_background_mode_waits_for_explicit_quit(self):
        self.launch(keep_running=True)
        self.assertTrue(json.load(self.post("session"))["keep_running"])
        self.assertIsNone(self.server.close_at)
        self.assertTrue(json.load(self.post("quit"))["ok"])
        self.thread.join(3)
        self.assertFalse(self.thread.is_alive())


if __name__ == "__main__":
    unittest.main()
