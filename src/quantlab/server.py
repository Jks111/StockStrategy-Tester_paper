import csv
import io
import json
import mimetypes
import re
import secrets
import select
import socket
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread
from time import monotonic
from urllib.parse import parse_qs, urlparse

from . import insider_health, machine
from .ac_watch import ACWatch
from .company_network import network
from .data.audit import audit
from .data.providers import (
    Alpaca,
    ProviderRequestError,
    credentials,
    fetch_form4,
    import_legacy,
    parse_csv,
    parse_insider_csv,
    request_json,
    sec_contact_ready,
)
from .data.synthetic import build_sample
from .data.trading212_demo import snapshot as demo_snapshot
from .dataroma import refresh as refresh_dataroma
from .dataroma import saved as saved_dataroma
from .dataroma_backtest import paper_strategies, ranked_results, submit_stock
from .dataroma_backtest import submit as submit_dataroma_backtest
from .dataroma_forward import enroll as enroll_dataroma
from .dataroma_forward import measure as measure_dataroma
from .dataroma_forward import report as report_dataroma
from .dataroma_strategy_forward import enroll as enroll_dataroma_strategies
from .dataroma_strategy_forward import measure as measure_dataroma_strategies
from .dataroma_strategy_forward import report as report_dataroma_strategies
from .errors import PublicError, public_error
from .factor_comparison import run_comparison
from .instance import InstanceLock
from .jobs import Service
from .markets import market_hours
from .paper_basket import PAPER_STRATEGIES, Broker, PaperBasket
from .research_data import browse
from .research_refresh import COLLECTORS, clean_saved_research, refresh_research
from .storage import Store
from .strategies import catalog
from .weekly_watch import WeeklyWatch
from .worker_activity import activity
from .worker_control import WorkerControl
from .worker_daily import local_day, save_report, saved_report
from .worker_returns import returns_report
from .worker_staging import staged_entries
from .worker_staging import update as update_staged_entries

UI = Path(__file__).parent / "ui"


def legacy_snapshot(root, name):
    """The dashboard accepts only a local snapshot file under the workspace's imports folder."""
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_ .-]{0,119}\.db", name, re.I):
        raise PublicError("Enter a .db filename from var/imports without a directory.")
    folder = root.resolve() / "imports"
    path = folder / name
    if folder.resolve() != folder or path.resolve() != path or not path.is_file():
        raise PublicError("Choose an existing .db file in var/imports. Links are not supported.")
    return import_legacy(path)


class LocalServer(ThreadingHTTPServer):
    # Only arm automatic shutdown after a dashboard has actually connected.
    # Refreshing the page briefly disconnects the last browser.
    close_delay = 4
    close_at = None
    dashboards = 0

    def attach_dashboard(self):
        with self.control_lock:
            if self.closing:
                return False
            self.dashboards += 1
            self.close_at = None
            return True

    def detach_dashboard(self):
        with self.control_lock:
            self.dashboards -= 1
            if not self.dashboards and not self.closing:
                self.close_at = monotonic() + self.close_delay

    def service_actions(self):
        # Called on the serve_forever thread, where shutdown() would deadlock.
        with self.control_lock:
            if self.close_at is None or monotonic() < self.close_at or self.closing:
                return
            self.stop_controllers()
        Thread(target=self.shutdown, daemon=True).start()

    def stop_controllers(self):
        """Caller holds control_lock so a concurrent Start cannot undo shutdown."""
        self.closing = True
        if hasattr(self, "worker"):
            self.worker.stop_event.set()
        if hasattr(self, "basket"):
            self.basket.stop.set()
        if hasattr(self, "weekly_watch"):
            self.weekly_watch.stop.set()
        if hasattr(self, "ac_watch"):
            self.ac_watch.stop.set()

    def worker_command(self, worker, body):
        with self.control_lock:
            if self.closing:
                raise PublicError("QuantLab is shutting down")
            worker.command(body)

    def server_close(self):
        try:
            if hasattr(self, "control_lock"):
                with self.control_lock:
                    self.stop_controllers()
            super().server_close()
            for name in ("worker", "basket"):
                controller = getattr(self, name, None)
                if controller and controller.thread:
                    controller.thread.join()
            if hasattr(self, "service"):
                self.service.pool.shutdown(wait=True, cancel_futures=True)
        finally:
            if hasattr(self, "instance"):
                self.instance.close()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            # Windows SO_REUSEADDR lets two servers accept requests on the same port.
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def create_server(port=8765, store=None, *, recover_runs=True, keep_running=False):
    store = store or Store()
    token = secrets.token_urlsafe(32)
    research_lock = Lock()
    research_task = None
    dataroma_task = None
    dataroma_measurement = None
    dataroma_backtest = None
    dataroma_stock_tasks = {}
    dataroma_strategy_measurement = None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, value, status=200, mime="application/json", filename=None):
            body = (
                json.dumps(value, allow_nan=False).encode()
                if mime == "application/json"
                else value.encode()
                if isinstance(value, str)
                else value
            )
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; object-src 'none'",
            )
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True

        def allowed(self):
            host = self.headers.get("Host", "")
            if host not in (
                f"127.0.0.1:{self.server.server_port}",
                f"localhost:{self.server.server_port}",
            ):
                self.send({"error": "Local host required"}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin and origin not in (
                f"http://127.0.0.1:{self.server.server_port}",
                f"http://localhost:{self.server.server_port}",
            ):
                self.send({"error": "Cross-origin requests denied"}, 403)
                return False
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.send({"error": "Cross-site requests denied"}, 403)
                return False
            return True

        def dashboard_session(self):
            # A background tab can have its JS timers suspended. Track the browser
            # connection itself, including when a crash prevents pagehide delivery.
            if keep_running:
                self.send({"keep_running": True})
                return
            if not self.server.attach_dashboard():
                self.send({"error": "QuantLab is shutting down"}, 503)
                return
            self.close_connection = True
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                while not self.server.closing:
                    self.wfile.write(b": connected\n\n")
                    if select.select([self.connection], [], [], 1)[0]:
                        break
            except OSError:
                pass  # The browser closed this connection.
            finally:
                self.server.detach_dashboard()

        def do_GET(self):
            if not self.allowed():
                return
            try:
                parsed = urlparse(self.path)
                path = parsed.path
                q = parse_qs(parsed.query)
                if path == "/api/bootstrap":
                    env = credentials()
                    self.send(
                        {
                            "token": token,
                            "paper_enabled": machine.paper_enabled(),
                            "market_hours": market_hours(),
                            "strategies": catalog(),
                            "paper_strategy_usage": self.server.basket.strategy_usage(),
                            "paper_strategy_names": {item["id"]: item["name"] for item in paper_strategies()},
                            "datasets": [
                                {**d, "holdout": service.holdout(d)} for d in store.datasets()
                            ],
                            "connections": {
                                "alpaca": bool(
                                    env.get("ALPACA_API_KEY") and env.get("ALPACA_API_SECRET")
                                ),
                                "trading212": bool(
                                    env.get("TRADING212_DEMO_API_KEY")
                                    and env.get("TRADING212_DEMO_API_SECRET")
                                ),
                                "sec": sec_contact_ready(env.get("SEC_USER_AGENT")),
                            },
                            "version": "0.1.0",
                        }
                    )
                elif path == "/api/worker-journal":
                    day = q.get("day", [""])[0]
                    rows = self.server.basket.journal_day(day)
                    out = io.StringIO()
                    writer = csv.DictWriter(
                        out,
                        fieldnames=[
                            "id",
                            "time",
                            "kind",
                            "strategy",
                            "symbol",
                            "message",
                            "context",
                        ],
                    )
                    writer.writeheader()
                    writer.writerows(rows)
                    self.send(out.getvalue(), mime="text/csv", filename=f"worker-{day}.csv")
                elif path == "/api/factor-comparison":
                    self.send(store.latest_factor_comparison())
                elif path == "/api/spy-open-close":
                    from .spy_open_close import dashboard_report

                    self.send(dashboard_report(store))
                elif path == "/api/spy-open-close/report":
                    dataset_id = q.get("dataset", [""])[0]
                    if not re.fullmatch(r"[a-f0-9]{16}", dataset_id):
                        raise PublicError("Invalid SPY report dataset")
                    report = store.root / "experiments" / "spy-open-close" / dataset_id / "report.json"
                    if report.is_file():
                        self.send(report.read_bytes(), mime="application/octet-stream",
                                  filename=f"spy-open-close-{dataset_id}.json")
                    else:
                        self.send({"error": "SPY report unavailable"}, 404)
                elif path == "/api/paper-basket/stop-check":
                    self.send({"warnings": self.server.basket.stop_warnings()})
                elif path == "/api/paper-basket":
                    self.send(self.server.basket.view())
                elif path == "/api/paper-basket/activity":
                    self.send(activity(self.server.basket, q.get("cursor", [None])[0]))
                elif path == "/api/paper-basket/weekly-observation":
                    self.send(self.server.weekly_watch.view(
                        self.server.basket.account_id, q.get("day", [None])[0]))
                elif path == "/api/paper-basket/ac-shadow":
                    self.send(self.server.ac_watch.view(
                        self.server.basket.account_id, q.get("day", [None])[0]))
                elif path == "/api/paper-basket/insider-health":
                    self.send(insider_health.view(store, self.server.basket.account_id))
                elif path == "/api/paper-basket/budget-preview":
                    account = self.server.basket.broker().get("/account")
                    self.send({key: float(account[key]) for key in ("equity", "cash")})
                elif path == "/api/paper-basket/daily-report":
                    self.send(saved_report(store, self.server.basket.account_id, q.get("day", [local_day()])[0]))
                elif path == "/api/paper-basket/returns":
                    self.send(returns_report(store, self.server.basket.account_id, q.get("day", [local_day()])[0]))
                elif path == "/api/paper-basket/alerts":
                    cursor = q.get("after", [None])[0]
                    self.send({"alerts": self.server.basket.alerts(None if cursor is None else max(0, int(cursor)))})
                elif path == "/api/paper-basket/staged":
                    self.send({"entries": staged_entries(store)})
                elif path == "/api/worker":
                    self.send(self.server.worker.view())
                elif path == "/api/runs":
                    self.send(store.runs())
                elif path == "/api/database":
                    self.send(store.overview())
                elif path == "/api/stock-backtest-history":
                    self.send(store.stock_backtest_history())
                elif path == "/api/stock-backtest-batches":
                    self.send(store.stock_batches())
                elif path.startswith("/api/stock-backtest-batches/"):
                    batch_id = path.rsplit("/", 1)[1]
                    report = store.stock_batch(batch_id)
                    filename = f"{batch_id}.json" if q.get("format") == ["json"] else None
                    self.send(report, filename=filename)
                elif path == "/api/research-refresh":
                    with research_lock, service.lock:
                        task = dict(service.tasks[research_task]) if research_task else None
                    self.send(task)
                elif path == "/api/research-data":
                    self.send(browse(store.root, {key: values[0] for key, values in q.items()}))
                elif path == "/api/dataroma":
                    with research_lock, service.lock:
                        task = dict(service.tasks[dataroma_task]) if dataroma_task else None
                    self.send({"snapshot": saved_dataroma(store.root), "task": task,
                               "paper_strategies": PAPER_STRATEGIES,
                               "paper_strategy_names": {item["id"]: item["name"] for item in paper_strategies()}})
                elif path == "/api/dataroma/forward":
                    self.send(report_dataroma(store))
                elif path == "/api/dataroma/forward-strategies":
                    self.send({"cohorts": report_dataroma_strategies(store)})
                elif path == "/api/dataroma/backtest":
                    report = store.latest_dataroma_batch()
                    self.send({"report": report, "ranking": ranked_results(report) if report else []})
                elif path == "/api/dataroma/stock-backtest":
                    symbol = q.get("symbol", [""])[0]
                    with research_lock, service.lock:
                        task_id = dataroma_stock_tasks.get(symbol)
                        if task_id and service.tasks[task_id]["status"] not in {"queued", "running"}:
                            task_id = None
                    self.send({"report": store.latest_dataroma_stock_batch(symbol), "task_id": task_id})
                elif path == "/api/dataroma/asset":
                    symbol = q.get("symbol", [""])[0]
                    if not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", symbol):
                        raise PublicError("Invalid ticker")
                    broker = Broker()
                    try:
                        asset = broker.get("/assets/" + symbol)
                    except ProviderRequestError as error:
                        if error.status != 404:
                            raise
                        self.send({"listed": False, "tradable": False})
                        return
                    clock = broker.get("/clock")
                    self.send({"listed": asset.get("status") == "active", "exchange": asset.get("exchange"),
                               "tradable": asset.get("status") == "active" and asset.get("tradable") is True,
                               "market_open": clock.get("is_open"), "next_open": clock.get("next_open")})
                elif path == "/api/tasks":
                    with service.lock:
                        self.send(
                            [
                                {k: v for k, v in task.items() if k != "result"}
                                if task["kind"] == "stock backtest"
                                else task
                                for task in service.tasks.values()
                            ]
                        )
                elif path.startswith("/api/tasks/"):
                    with service.lock:
                        task = dict(service.tasks[path.rsplit("/", 1)[1]])
                    self.send(task)
                elif path == "/api/insiders":
                    self.send([asdict(e) for e in store.events()])
                elif path == "/api/company-network":
                    self.send(network(store.root))
                elif path == "/api/replay":
                    self.send(service.replay())
                elif path == "/api/bars":
                    data = service.data(q["dataset"][0])
                    symbol = q["symbol"][0]
                    if symbol not in data:
                        raise PublicError("Symbol not found")
                    limit = min(int(q.get("limit", ["1200"])[0]), 20000)
                    if limit < 1:
                        raise PublicError("Invalid bar limit")
                    bars = data[symbol]
                    if "sessions" in q:
                        count = int(q["sessions"][0])
                        if count < 0:
                            raise PublicError("Invalid session count")
                        if count:
                            sessions = sorted({bar.session for bar in bars})
                            cutoff = sessions[-min(count, len(sessions))]
                            bars = [bar for bar in bars if bar.session >= cutoff]
                        if len(bars) > limit:
                            # Sample the full window while preserving the prices at both endpoints.
                            bars = (
                                [bars[i * (len(bars) - 1) // (limit - 1)] for i in range(limit)]
                                if limit > 1
                                else bars[-1:]
                            )
                    else:
                        bars = bars[-limit:]
                    self.send([asdict(b) for b in bars])
                elif path.startswith("/api/results/"):
                    run_id = path.split("/")[-1]
                    result = store.result(run_id)
                    if q.get("format") == ["csv"]:
                        out = io.StringIO()
                        trades = result["trades"]
                        if trades:
                            writer = csv.DictWriter(out, fieldnames=list(trades[0]))
                            writer.writeheader()
                            writer.writerows(trades)
                        self.send(out.getvalue(), mime="text/csv", filename=f"{run_id}-trades.csv")
                    else:
                        self.send(result)
                elif path == "/api/health":
                    status = "closing" if self.server.closing or self.server.close_at is not None else "ok"
                    self.send({"status": status, "mode": "research-only", "instance_id": self.server.instance.id})
                else:
                    name = "index.html" if path == "/" else path.lstrip("/")
                    if name not in ("index.html", "app.js", "style.css", "company-network.js", "company-network.css",
                                    "research-data.js", "research-data.css", "dataroma.js",
                                    "live-worker.js", "live-worker.css", "dashboard-session.js",
                                    "worker-reports.css", "worker-reports.js",
                                    "weekly-observation.js", "weekly-observation.css"):
                        self.send({"error": "Not found"}, 404)
                        return
                    content = (UI / name).read_bytes()
                    if name == "index.html":
                        # Connect before the potentially expensive dashboard bootstrap.
                        content = content.replace(b"__DASHBOARD_TOKEN__", token.encode("ascii"))
                    self.send(content, mime=mimetypes.guess_type(name)[0] or "text/plain")
            except Exception as error:
                self.send_failure(error)

        def send_failure(self, error):
            status = 400 if isinstance(error, (ValueError, KeyError, TypeError)) else 500
            self.send({"error": public_error(error)}, status)

        def do_POST(self):
            nonlocal research_task, dataroma_task, dataroma_measurement, dataroma_backtest, dataroma_strategy_measurement
            if not self.allowed():
                return
            if not secrets.compare_digest(self.headers.get("X-Quantlab-Token", ""), token):
                self.send({"error": "Reload the app to refresh the session"}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 20_000_000:
                    raise PublicError("Request must be under 20 MB")
                body = json.loads(self.rfile.read(length))
                path = urlparse(self.path).path
                if path == "/api/dashboard/session":
                    self.dashboard_session()
                elif path == "/api/dashboard/quit":
                    with self.server.control_lock:
                        self.server.stop_controllers()
                    try:
                        self.send({"ok": True})
                    finally:
                        self.server.shutdown()
                elif path == "/api/spy-open-close":
                    from .spy_open_close import run_dashboard

                    self.send({"task_id": service.task("SPY open-to-close", lambda: run_dashboard(store))}, 202)
                elif path == "/api/factor-comparison":
                    report = run_comparison()
                    store.save_factor_comparison(report)
                    self.send(report)
                elif path == "/api/paper-basket":
                    self.server.worker_command(self.server.basket, body)
                    self.send({"ok": True})
                elif path == "/api/paper-basket/weekly-observation":
                    self.server.weekly_watch.control(body["action"])
                    self.send({"ok": True})
                elif path == "/api/paper-basket/daily-report":
                    self.send(save_report(store, self.server.basket.account_id, body.get("day", local_day())))
                elif path == "/api/paper-basket/staged":
                    self.send({"entries": update_staged_entries(store, body["action"], body["entries"])})
                elif path == "/api/dataroma":
                    def collect_and_enroll(progress):
                        result = refresh_dataroma(store.root, progress)
                        enroll_dataroma(store)
                        return result

                    with research_lock:
                        with service.lock:
                            active = dataroma_task and service.tasks[dataroma_task]["status"] in {"queued", "running"}
                        if not active:
                            dataroma_task = service.task(
                                "Dataroma insider buys", collect_and_enroll, total=2,
                            )
                        task_id = dataroma_task
                    self.send({"task_id": task_id}, 202)
                elif path == "/api/dataroma/forward":
                    with research_lock:
                        with service.lock:
                            active = dataroma_measurement and service.tasks[dataroma_measurement]["status"] in {"queued", "running"}
                        if not active:
                            dataroma_measurement = service.task("Dataroma forward returns", lambda: measure_dataroma(store))
                        task_id = dataroma_measurement
                    self.send({"task_id": task_id}, 202)
                elif path == "/api/dataroma/forward-strategies":
                    if "batch_id" in body:
                        self.send(enroll_dataroma_strategies(store, body["batch_id"]), 201)
                    else:
                        with research_lock:
                            with service.lock:
                                active = dataroma_strategy_measurement and service.tasks[dataroma_strategy_measurement]["status"] in {"queued", "running"}
                            if not active:
                                dataroma_strategy_measurement = service.task(
                                    "Dataroma strategy forward returns", lambda: measure_dataroma_strategies(store),
                                )
                            task_id = dataroma_strategy_measurement
                        self.send({"task_id": task_id}, 202)
                elif path == "/api/dataroma/stock-backtest":
                    symbol = body["symbol"]
                    with research_lock:
                        with service.lock:
                            current = dataroma_stock_tasks.get(symbol)
                            active = current and service.tasks[current]["status"] in {"queued", "running"}
                        if not active:
                            dataroma_stock_tasks[symbol] = submit_stock(service, symbol)
                        task_id = dataroma_stock_tasks[symbol]
                    self.send({"task_id": task_id}, 202)
                elif path == "/api/dataroma/backtest":
                    with research_lock:
                        with service.lock:
                            active = dataroma_backtest and service.tasks[dataroma_backtest]["status"] in {"queued", "running"}
                        if not active:
                            dataroma_backtest = submit_dataroma_backtest(service, body)
                        task_id = dataroma_backtest
                    self.send({"task_id": task_id}, 202)
                elif path in ("/api/research-refresh", "/api/research-data/clean"):
                    with research_lock:
                        with service.lock:
                            active = research_task and service.tasks[research_task]["status"] in {"queued", "running"}
                        if not active:
                            clean_only = path == "/api/research-data/clean"
                            operation = clean_saved_research if clean_only else refresh_research
                            research_task = service.task(
                                "research cleaning" if clean_only else "research refresh",
                                lambda progress: operation(store.root, progress),
                                total=1 if clean_only else len(COLLECTORS) + 1,
                            )
                        task_id = research_task
                    self.send({"task_id": task_id}, 202)
                elif path == "/api/worker":
                    self.server.worker_command(self.server.worker, body)
                    self.send({"ok": True})
                elif path == "/api/run":
                    self.send({"run_id": service.submit(body)}, 202)
                elif path == "/api/recent":
                    self.send({"run_id": service.recent(body)})
                elif path == "/api/recent-batch":
                    self.send({"task_id": service.submit_recent_batch(body)}, 202)
                elif path == "/api/batch":
                    self.send(service.batch(body["spec"], body["grid"]), 202)
                elif path == "/api/portfolio":
                    self.send({"run_id": service.submit_portfolio(body)}, 202)
                elif path == "/api/audit":
                    dataset_id = body["dataset"]
                    report = audit(store.dataset(dataset_id), service.data(dataset_id))
                    with store.connect() as c:
                        c.execute(
                            "CREATE TABLE IF NOT EXISTS data_audits(dataset_id TEXT PRIMARY KEY, report TEXT NOT NULL)"
                        )
                        c.execute(
                            "INSERT OR REPLACE INTO data_audits VALUES(?,?)",
                            (dataset_id, json.dumps(report)),
                        )
                    self.send(report)
                elif path == "/api/walk-forward":
                    self.send(service.walk_forward(body), 202)
                elif path == "/api/sample":
                    self.send({"task_id": service.task("sample", lambda: build_sample(store))}, 202)
                elif path == "/api/import/bars":
                    if body.get("timeframe") not in ("1Day", "5Min", "1Min"):
                        raise PublicError("Choose 1Day, 5Min or 1Min")
                    data = store.save_bars(
                        parse_csv(body["text"]),
                        {
                            "name": str(body.get("name", "CSV import"))[:120],
                            "source": "csv",
                            "feed": "user",
                            "timeframe": body["timeframe"],
                            "currency": "USD",
                            "adjustment": "user-supplied",
                            "quality": [
                                "CSV provenance, session calendar, corporate actions and historical universe require verification."
                            ],
                        },
                    )
                    self.send(data)
                elif path == "/api/import/insiders":
                    self.send({"added": store.put_events(parse_insider_csv(body["text"]))})
                elif path == "/api/import/legacy":
                    self.send({"added": store.put_events(legacy_snapshot(store.root, body["path"]))})
                elif path == "/api/import/sec":
                    cik = str(int(body["cik"]))
                    limit = max(1, min(25, int(body.get("limit", 10))))
                    self.send(
                        {
                            "task_id": service.task(
                                "SEC filings",
                                lambda: {"added": store.put_events(fetch_form4(cik, limit))},
                            )
                        },
                        202,
                    )
                elif path == "/api/import/alpaca":
                    symbols = [s.strip().upper() for s in body["symbols"].split(",") if s.strip()]
                    if (
                        not symbols
                        or len(symbols) > 30
                        or any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", s) for s in symbols)
                    ):
                        raise PublicError("Enter 1–30 valid ticker symbols")
                    start, end = body["start"], body["end"]
                    timeframe = body.get("timeframe", "1Day")
                    feed = body.get("feed", "sip")
                    from datetime import date

                    if date.fromisoformat(start) > date.fromisoformat(end):
                        raise PublicError("Invalid dates")

                    def download():
                        data = Alpaca().history(symbols, start, end, timeframe, feed)
                        return store.save_bars(
                            data,
                            {
                                "name": f"Alpaca {timeframe} · {', '.join(symbols)}",
                                "source": "alpaca",
                                "feed": feed,
                                "timeframe": timeframe,
                                "currency": "USD",
                                "adjustment": "split",
                                "quality": [
                                    "Historical requests end at least 16 minutes ago. Real-time IEX is an incomplete exchange feed.",
                                    "Split adjusted; cash dividends not included. Current ticker universe can introduce survivorship bias.",
                                ],
                            },
                        )

                    self.send({"task_id": service.task("Alpaca history", download)}, 202)
                elif path == "/api/quotes":
                    symbols = body.get("symbols", [])
                    if (
                        not isinstance(symbols, list)
                        or not 1 <= len(symbols) <= 30
                        or any(not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,14}", s) for s in symbols)
                    ):
                        raise PublicError("Invalid ticker list")
                    self.send(
                        {"task_id": service.task("IEX quotes", lambda: Alpaca().quotes(symbols))},
                        202,
                    )
                elif path == "/api/paper-account":
                    self.send(
                        {
                            "task_id": service.task(
                                "Paper account read",
                                lambda: request_json(
                                    "https://paper-api.alpaca.markets/v2/account", Alpaca().headers
                                ),
                            )
                        },
                        202,
                    )
                elif path == "/api/trading212-demo":
                    self.send(
                        {"task_id": service.task("Trading 212 demo read", demo_snapshot)}, 202
                    )
                elif path == "/api/replay":
                    self.send(service.replay(body.get("spec"), body.get("advance", False)))
                else:
                    self.send({"error": "Not found"}, 404)
            except Exception as error:
                self.send_failure(error)

    instance = InstanceLock(store.root)
    try:
        server = LocalServer(("127.0.0.1", port), Handler)
    except BaseException:
        instance.close()
        raise
    server.instance = instance
    server.control_lock = Lock()
    server.closing = False
    try:
        service = server.service = Service(store, recover_runs=recover_runs)
        server.worker = WorkerControl(store)
        server.basket = PaperBasket(store)
        server.weekly_watch = WeeklyWatch(store, server.basket.observation_context)
        server.weekly_watch.start()

        def observed_account():
            if server.weekly_watch.enabled:
                context = server.basket.observation_context()
                if context:
                    return context[0]
            return None

        server.ac_watch = ACWatch(store, observed_account)
        server.ac_watch.start()
        enroll_dataroma(store)
        instance.publish(server.server_port)
    except BaseException:
        server.server_close()
        raise
    return server
