"""All tests use synthetic stores, invented identities and local ephemeral ports."""

import http.client
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.monitor.contract import LIMIT, encode
from quantlab.monitor.demo import example
from quantlab.monitor.guard import check_deployment, require_denied, runtime_policy
from quantlab.monitor.viewer import FILES, Viewer, read_snapshot
from quantlab.monitor_export import Publisher, ledger, snapshot
from quantlab.monitor_paper import PaperReader, publish_once, read_activity
from quantlab.paper_basket import PaperBasket
from quantlab.storage import Store
from quantlab.worker_activity import activity


class ProjectionTests(unittest.TestCase):
    def setUp(self):
        store = Store(self.enterContext(tempfile.TemporaryDirectory()))
        self.basket = PaperBasket(store, broker=Mock(side_effect=AssertionError))
        self.basket.account_id = "private-account"
        self.basket.heartbeat = "2026-12-10T18:04:00+00:00"
        self.basket.entry_gate = dict(state="retrying", detail="secret")
        self.basket.thread = Mock()
        self.basket.thread.is_alive.return_value = True
        self.basket.trace.begin()
        self.basket.trace.step("ledger", "secret")
        with store.connect() as db:
            for i, (account, strategy, symbol, side, qty) in enumerate(
                (
                    ("private-account", "buy_hold", "XYZ", "buy", "0.123456789"),
                    ("private-account", "buy_hold", "XYZ", "sell", "0.02"),
                    ("private-account", "mean_reversion", "XYZ", "buy", "3"),
                    ("other", "buy_hold", "ABC", "buy", "1.5"),
                )
            ):
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        "secret-id" + str(i),
                        account,
                        strategy,
                        symbol,
                        "2026-12-10",
                        side,
                        "filled",
                        qty,
                        "100",
                        0,
                        "secret text",
                    ),
                )
        self.event(
            "decision",
            "Holding · monitoring exit",
            state="holding",
            quote={"bp": 102, "ap": 103, "t": "2026-12-10T18:03:59Z"},
        )
        self.event("order_unconfirmed", "secret broker error", side="buy", order_id="secret-id0")
        self.event("broker", "partially_filled", side="buy", order_id="secret-id0")
        self.event(
            "decision",
            "secret",
            account="other",
            state="rejected",
            quote={"bp": 505, "ap": 506, "t": "2026-12-10T18:04:00Z"},
        )
        self.event(
            "decision",
            "secret",
            account=None,
            state="rejected",
            quote={"bp": 900, "ap": 901, "t": "2026-12-10T18:04:00Z"},
        )

    def event(self, kind, message, account="private-account", **fields):
        with self.basket.store.connect() as db:
            db.execute(
                "INSERT INTO worker_journal(time,kind,strategy,symbol,message,context)"
                " VALUES (?,?,?,?,?,?)",
                (
                    "2026-12-10T18:04:00Z",
                    kind,
                    "buy_hold",
                    "XYZ",
                    message,
                    json.dumps(dict(account=account, secret="secret", **fields)),
                ),
            )

    def test_independent_publisher(self):
        reader = PaperReader(self.basket.store.db)
        path = self.basket.store.root / "phone.json"
        self.basket.trace.finish("secret result")
        status = activity(self.basket)
        with patch("quantlab.monitor_paper.read_activity", return_value=status):
            self.assertTrue(publish_once(reader, path))
        raw = path.read_bytes()
        data = json.loads(raw)
        self.assertFalse(data["demo"])
        self.assertTrue(data["heartbeat"])
        self.assertEqual(data["lots"], snapshot(self.basket)["lots"])
        for token in (b"secret", b"private-account", b"ABC", b"cursor", b"broker error"):
            self.assertNotIn(token, raw)
        self.basket.account_id = "other"
        with patch("quantlab.monitor_paper.read_activity", side_effect=[status, activity(self.basket)]):
            self.assertFalse(publish_once(reader, path))
        self.assertEqual(path.read_bytes(), b"{}")
        self.basket.account_id = None
        with patch("quantlab.monitor_paper.read_activity", return_value=activity(self.basket)):
            self.assertIsNone(json.loads(reader.sample())["lots"])
        with patch("quantlab.monitor_paper.read_activity", side_effect=TimeoutError("secret")):
            self.assertFalse(publish_once(reader, path))
        self.assertEqual(path.read_bytes(), b"{}")
        self.basket.broker.assert_not_called()

    def test_read_activity_rejects_redirect_and_untrusted_cursor(self):
        with patch("quantlab.monitor_paper.http.client.HTTPConnection") as factory:
            response = factory.return_value.getresponse.return_value.__enter__.return_value
            response.status = 302
            with self.assertRaises(ValueError):
                read_activity()
            with self.assertRaises(ValueError):
                read_activity("1-abcdef123456&redirect=other")
            factory.assert_called_once_with("127.0.0.1", 8765, timeout=4)
            factory.return_value.request.assert_called_once_with("GET", "/api/paper-basket/activity")
            response.read.assert_not_called()

    def test_scoped_projection(self):
        data = snapshot(self.basket)
        raw = encode(data)
        for token in (b"secret", b"private-account", b"ABC", b"broker error", b"account_id"):
            self.assertNotIn(token, raw)
        self.assertEqual(data["state"], "retrying")
        self.assertEqual(data["heartbeat"], "2026-12-10T18:04:00Z")
        a, b = data["lots"]
        self.assertEqual(a["qty"], "0.103456789")
        self.assertEqual(a["bid"], 102)
        self.assertAlmostEqual(a["pnl"], 0.206913578)
        self.assertEqual(b["pnl"], 6)
        self.assertNotEqual(a["strategy"], b["strategy"])
        self.assertEqual(
            [e["action"] for e in data["activity"]], ["partial", "unconfirmed", "held"]
        )
        self.basket.broker.assert_not_called()

    def test_no_identity_no_fallback(self):
        self.basket.account_id = None
        self.basket.heartbeat = None
        result = snapshot(self.basket)
        self.assertIsNone(result["lots"])
        self.assertEqual(result["activity"], [])
        self.assertNotIn(b"XYZ", encode(result))

    def test_missing_quote_is_not_zero(self):
        with self.basket.store.connect() as db:
            db.execute("DELETE FROM worker_journal WHERE kind='decision'")
        data = snapshot(self.basket)
        self.assertTrue(all(h["pnl"] is None and h["quoteTime"] is None for h in data["lots"]))
        encode(data)

    def test_consistent_worker_state(self):
        self.basket.entry_gate = {"state": "checking"}
        self.assertEqual(snapshot(self.basket)["step"], "ledger")
        self.basket.thread.is_alive.return_value = False
        self.assertEqual(snapshot(self.basket)["state"], "stopped")
        self.basket.entry_gate = {"state": "error"}
        self.assertEqual(snapshot(self.basket)["state"], "error")

    def test_read_only(self):
        with ledger(self.basket.store.db, "private-account") as db:
            self.assertEqual(db.execute("PRAGMA query_only").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM paper_basket_orders")
            db.execute("PRAGMA query_only=OFF")
            with self.assertRaises(sqlite3.OperationalError):
                db.execute("DELETE FROM paper_basket_orders")

    def test_publisher_lifecycle(self):
        publisher = Publisher(self.basket)
        publisher.folder.mkdir()
        publisher.publish()
        self.assertEqual([publisher.path], list(publisher.folder.iterdir()))
        self.assertEqual(json.loads(read_snapshot(publisher.folder))["state"], "retrying")
        with patch.object(publisher, "publish", side_effect=ValueError("private-account")):
            with self.assertLogs(level="WARNING") as logs:
                publisher.start()
                publisher.close()
            self.assertNotIn("private-account", str(logs.output))
        self.assertFalse(publisher.path.exists())


class ViewerTests(unittest.TestCase):
    host = "viewer.test.ts.net"
    login = "viewer@example.com"

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.folder / "snapshot.json"
        self.good = example()
        self.good["demo"] = False
        self.path.write_bytes(encode(self.good))
        # HTTP tests run on disposable fixtures under the test runner. Test the actual
        # production launch gate independently below.
        with patch("quantlab.monitor.viewer.check_deployment"):
            self.server = self.enterContext(
                Viewer(0, folder=self.folder, hostname=self.host, login=self.login)
            )
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(self.server.shutdown)

    def request(self, url="/snapshot.json", method="GET", headers=(), body=None):
        with closing(http.client.HTTPConnection(*self.server.server_address, timeout=3)) as c:
            c.putrequest(method, url, skip_host=True)
            for k, v in headers or [("Host", self.host), ("Tailscale-User-Login", self.login)]:
                c.putheader(k, v)
            c.endheaders(body)
            response = c.getresponse()
            self.assertEqual(response.getheader("Cache-Control"), "private, no-store")
            self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            return response.status, response.read()

    def test_read_surface(self):
        for url in FILES:
            code, body = self.request(url)
            self.assertEqual(code, 200)
            self.assertTrue(body)
            self.assertNotIn(b"/api/", body)
        self.assertEqual(self.request(), (200, encode(self.good)))
        self.assertEqual(self.request(method="HEAD"), (200, b""))

    def test_requests_cannot_write_or_select_a_path(self):
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT", "PROPFIND"):
            self.assertEqual(self.request(method=method), (405, b""))
        for path in (
            "/api/paper-basket",
            "/api/worker",
            "/api/shutdown",
            "/api/paper-account",
            "/.env",
            "/../.env",
            "/%2e%2e/.env",
            "/snapshot.json?file=other",
            "/research.sqlite",
            "/viewer.py",
            "/web/",
            "http://127.0.0.1:8765/",
        ):
            self.assertEqual(self.request(path), (404, b""))
        self.assertEqual(self.request("//snapshot.json"), (400, b""))
        self.assertEqual(list(self.folder.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), encode(self.good))

    def test_require_exact_identity_and_origin(self):
        host = ("Host", self.host)
        login = ("Tailscale-User-Login", self.login)
        for headers in (
            [host],
            [login],
            [host, login, login],
            [host, host, login],
            [host, ("Tailscale-User-Login", "other@example.com")],
            [("Host", "other.test.ts.net"), login],
            [host, login, ("Origin", "null")],
            [host, login, ("Sec-Fetch-Site", "cross-site")],
            [host, login, ("Sec-Fetch-Site", "same-origin"), ("Sec-Fetch-Site", "cross-site")],
        ):
            self.assertEqual(self.request(headers=headers), (403, b""))
        self.assertEqual(
            self.request(headers=[host, login, ("Content-Length", "1")], body=b"x"), (400, b"")
        )
        for extra in [
            ("Transfer-Encoding", "chunked"),
            ("Upgrade", "websocket"),
            ("X-HTTP-Method-Override", "POST"),
        ]:
            self.assertEqual(self.request(headers=[host, login, extra]), (400, b""))

    def test_missing_oversized_or_unsanitized_data_fails_closed(self):
        for raw in (
            encode({**self.good, "time": "2000-01-01T10:00:00Z"}),
            encode({**self.good, "time": "2099-01-01T10:00:00Z"}),
            b"{",
            b"[]",
            b"x" * (LIMIT + 1),
            encode(example()),
            json.dumps({**self.good, "account": "secret"}).encode(),
            json.dumps(self.good).replace("NVDA", "<script>").encode(),
            json.dumps(self.good).replace("Monitoring exit conditions", "secret").encode(),
        ):
            self.path.write_bytes(raw)
            self.assertEqual(self.request(), (503, b""))
        self.path.unlink()
        self.assertEqual(self.request(), (503, b""))
        other = self.folder / "other.json"
        other.write_bytes(encode(self.good))
        self.path.hardlink_to(other)
        self.assertEqual(self.request(), (503, b""))

    def test_no_insecure_mode(self):
        with self.assertRaises(ValueError):
            Viewer(0, folder=self.folder)
        with self.assertRaises(ValueError):
            Viewer(0, folder=self.folder, demo=example)


class IsolationTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = self.base / "trader" / "var" / "monitor"
        self.folder.mkdir(parents=True)
        self.file = self.folder / "snapshot.json"
        data = example()
        data["demo"] = False
        self.file.write_bytes(encode(data))

    def test_refuse_trader_identity_or_writable_folder(self):
        with patch("quantlab.monitor.guard.dedicated_user", return_value=False):
            with self.assertRaises(PermissionError):
                Viewer(0, folder=self.folder, hostname="unit.test.ts.net", login="test")
        with patch("quantlab.monitor.guard.dedicated_user", return_value=True):
            with self.assertRaises(PermissionError):
                check_deployment(self.folder, self.folder)
            with patch("quantlab.monitor.guard.require_denied", side_effect=PermissionError):
                with self.assertRaises(PermissionError):
                    check_deployment(self.base / "reader", self.folder)

    @unittest.skipUnless(sys.platform == "win32", "Windows access masks")
    def test_real_windows_write_permission_detected_without_writing(self):
        before = self.file.stat()
        for path in (self.folder, self.file):
            with self.assertRaisesRegex(PermissionError, "excess"):
                require_denied(path, [2])
        self.assertEqual(self.file.stat().st_mtime_ns, before.st_mtime_ns)

    def test_runtime_rules(self):
        audit = runtime_policy(self.file)
        audit("open", (str(self.file), "r", 0))
        for event, args in (
            ("open", (str(self.file), "w", 1)),
            ("open", ("elsewhere", "r", 0)),
            ("os.remove", ()),
            ("os.rename", ()),
            ("os.system", ()),
            ("subprocess.Popen", ()),
            ("socket.connect", ()),
            ("socket.sendto", ()),
            ("sqlite3.connect", ()),
            ("winreg.OpenKey", ()),
        ):
            with self.assertRaises(PermissionError):
                audit(event, args)

    def test_guarded_full_request_cycle(self):
        # Exercise the real HTTP handler and Python audit events, isolated from the
        # test runner. The only substitute is the Windows account check on synthetic data.
        script = """
import sys
sys.path.insert(0,sys.argv[1])
from pathlib import Path
import viewer
from guard import guard_runtime
from unittest.mock import patch
path=Path(sys.argv[2])
with patch.object(viewer,'check_deployment'):
    server=viewer.Viewer(0,folder=path,hostname='unit.test.ts.net',login='test')
server.timeout=6
observed=[]
def observe(event,args):
    if event=='open' or event.startswith(('subprocess.', 'os.', 'sqlite3.', 'socket.connect')):
        observed.append((event,args[:2]))
sys.addaudithook(observe)
guard_runtime(path/'snapshot.json')
print(server.server_port,flush=True)
for _ in range(4):
    server.handle_request()
server.server_close()
assert observed==[('open',(str(path/'snapshot.json'),'r'))],observed
"""
        web = Path(__file__).resolve().parents[2] / "src" / "quantlab" / "monitor"
        before = self.file.read_bytes()
        with subprocess.Popen(
            [sys.executable, "-I", "-S", "-B", "-c", script, str(web), str(self.folder)],
            stdout=subprocess.PIPE,
            text=True,
        ) as process:
            try:
                port = int(process.stdout.readline())
                headers = {"Host": "unit.test.ts.net", "Tailscale-User-Login": "test"}
                for method, url, code in (
                    ("GET", "/", 200),
                    ("GET", "/snapshot.json", 200),
                    ("POST", "/snapshot.json", 405),
                    ("GET", "/other", 404),
                ):
                    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=4)) as c:
                        c.request(method, url, headers=headers)
                        r = c.getresponse()
                        self.assertEqual(r.status, code)
                        r.read()
                self.assertEqual(process.wait(timeout=5), 0)
            finally:
                if process.poll() is None:
                    process.terminate()
        self.assertEqual(self.file.read_bytes(), before)
