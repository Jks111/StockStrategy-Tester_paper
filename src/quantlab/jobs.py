import itertools
import json
import math
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from .engine import DEFAULT_RISK, backtest, validate
from .errors import PublicError, public_error
from .fast_quote_backtest import replay as replay_fast_quotes
from .portfolio import backtest_portfolio
from .recent import (
    batch_clock,
    batch_history,
    completed_batch_clock,
    incompatibility,
    selection,
    session_venue,
    snapshot,
    snapshot_data,
)
from .storage import now
from .strategies.highest_volume_day import HVD_COSTS
from .strategies.spy_timing import FILL_FEE


class Service:
    def __init__(self, store, *, recover_runs=True):
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="quantlab")
        self.tasks = {}
        self.lock = threading.Lock()
        self.replay_lock = threading.Lock()
        self.cache = {}
        with store.connect() as c:
            c.executescript(
                "CREATE TABLE IF NOT EXISTS replay(id INTEGER PRIMARY KEY, payload TEXT)"
            )
            if recover_runs:
                c.execute(
                    "UPDATE runs SET status='interrupted',message='Server restarted; resubmit to rerun' WHERE status IN ('queued','running')"
                )

    def data(self, dataset_id):
        with self.lock:
            data = self.cache.get(dataset_id)
        if data is not None:
            return data
        data = self.store.load_bars(dataset_id)
        with self.lock:
            if len(self.cache) > 2:
                self.cache.clear()
            return self.cache.setdefault(dataset_id, data)

    def holdout(self, metadata):
        with self.store.connect() as c:
            row = c.execute(
                "SELECT * FROM holdouts WHERE dataset_id=?", (metadata["id"],)
            ).fetchone()
            if row:
                return dict(row)
            dates = sorted(
                {b.session for series in self.data(metadata["id"]).values() for b in series}
            )
            start = dates[min(len(dates) - 1, int(len(dates) * 0.8))]
            c.execute(
                "INSERT INTO holdouts VALUES(?,?,NULL) ON CONFLICT(dataset_id) DO NOTHING",
                (metadata["id"], start),
            )
            return dict(
                c.execute("SELECT * FROM holdouts WHERE dataset_id=?", (metadata["id"],)).fetchone()
            )

    def prepare(self, raw):
        meta = self.store.dataset(raw["dataset"])
        holdout = self.holdout(meta)
        if raw.get("split") == "final_holdout":
            if holdout["final_run"]:
                raise PublicError(
                    "Final holdout already used for this dataset; use a new future dataset"
                )
            return validate({**raw, "start": holdout["start"], "end": meta["end"]}, meta)
        if not raw.get("end"):
            dates = sorted(
                {
                    b.session
                    for series in self.data(meta["id"]).values()
                    for b in series
                    if b.session < holdout["start"]
                }
            )
            if not dates:
                raise PublicError("Dataset needs more sessions before its reserved holdout")
            raw = {**raw, "end": dates[-1]}
        spec = validate(raw, meta)
        if spec["end"] >= holdout["start"]:
            raise PublicError(
                f"Dates from {holdout['start']} are reserved for one final holdout evaluation"
            )
        return spec

    def run_one(self, run_id, *, raise_errors=False):
        store = self.store
        spec = store.run(run_id)["spec"]
        try:
            store.update_run(run_id, "running", 0, "Replaying completed bars")
            execute = backtest_portfolio if spec["strategy"] == "portfolio" else backtest
            result = execute(
                spec,
                store.dataset(spec["dataset"]),
                self.data(spec["dataset"]),
                store.events(),
                lambda p: store.update_run(run_id, "running", p, "Replaying completed bars"),
            )
            result["manifest"]["run_id"] = run_id
            store.save_result(run_id, result)
            store.update_run(run_id, "complete", 1, "", result["metrics"])
            return result
        except Exception as error:
            store.update_run(run_id, "failed", 0, public_error(error))
            if raise_errors:
                raise

    def recent(self, raw):
        bars, metadata, spec = snapshot(raw, root=self.store.root)
        with self.lock:
            dataset = self.store.save_bars(bars, metadata)
        run_id = self.store.create_run(validate(spec, dataset))
        self.run_one(run_id, raise_errors=True)
        return run_id

    def submit_recent_batch(self, raw, *, study=None):
        symbols, strategies, period, feed = selection(raw)
        venue = session_venue(raw, feed)
        if study and venue:
            raise PublicError("Use Stock backtest for 23/5 venue replay.")
        mode = raw.get("mode", "standard")
        if mode not in ("standard", "deep"):
            raise PublicError("Choose a standard or deep stock backtest")
        windows = list(range(1, 51, 7)) if mode == "deep" else [0]
        if mode == "deep":
            period = "1w"

        def work(report_progress):
            single_stock = study == "dataroma_stock"
            as_of = completed_batch_clock(feed) if study == "dataroma" or single_stock else batch_clock()
            history = batch_history(extra_days=windows[-1] - windows[0])
            batch_id = "recent-" + uuid.uuid4().hex[:9]
            snapshots = {}
            references = {}
            outcomes = []

            def dataset_for(symbol, strategy, days_ago):
                daily = strategy["timeframe"] == "1Day"
                special = strategy["id"] if strategy["id"] in ("highest_volume_day", "residual_reversion") else ""
                key = symbol, daily, special, days_ago
                if key not in snapshots:
                    bars, meta, spec = snapshot_data(
                        symbol, strategy, period, feed, as_of, history, days_ago=days_ago, root=self.store.root,
                        **({"venue": venue} if venue else {}),
                    )
                    snapshots[key] = self.store.save_bars(bars, meta), spec
                return snapshots[key]

            def comparison(symbol, strategy, days_ago):
                timeframe = "5Min" if single_stock else strategy["timeframe"]
                fee = FILL_FEE if strategy["family"] == "spy_timing" else DEFAULT_RISK["commission"]
                costs = HVD_COSTS if strategy["id"] == "highest_volume_day" else {"commission": fee}
                key = symbol, timeframe == "1Day", days_ago, tuple(sorted(costs.items()))
                if key not in references:
                    try:
                        dataset, spec = dataset_for(
                            symbol, {"id": "buy_hold", "timeframe": timeframe}, days_ago
                        )
                        baseline = validate(
                            {
                                **spec,
                                "strategy": "buy_hold",
                                "split": "stock_dialog_reference" if single_stock else "stock_reference",
                                "label": (
                                    f"{spec['label']} · Buy and hold"
                                    if venue
                                    else f"{symbol} buy and hold · {spec['start']} to {spec['end']}"
                                ),
                                "risk": {**spec["risk"], "position_fraction": 1, **costs},
                            },
                            dataset,
                        )
                        run_id = self.store.create_run(baseline, batch_id)
                        result = self.run_one(run_id, raise_errors=True)
                        if not result["trades"]:
                            raise PublicError("Too few bars to enter and close the reference")
                        references[key] = {
                            "symbol": symbol,
                            "run_id": run_id,
                            "net_pnl": round(result["metrics"]["end_equity"] - baseline["risk"]["capital"], 2) or 0,
                        }
                        if single_stock:
                            references[key].update(start=spec["start"], end=spec["end"], trades=result["metrics"]["trades"])
                    except Exception as error:
                        references[key] = {"symbol": symbol, "message": public_error(error)}
                return references[key]

            for (window, days_ago), symbol, strategy in itertools.product(
                enumerate(windows, 1), symbols, strategies
            ):
                outcome = {
                    "symbol": symbol,
                    "strategy": strategy["id"],
                    "name": strategy["name"],
                    "window": window,
                }
                outcomes.append(outcome)
                try:
                    reason = incompatibility(symbol, strategy, period, feed, venue=venue)
                    if reason:
                        outcome.update(status="skipped", message=reason)
                        continue
                    if single_stock:
                        matched = comparison(symbol, strategy, days_ago)
                        outcome["comparisons"] = [matched]
                        if strategy["id"] == "buy_hold":
                            outcome.update(matched, status="complete" if "net_pnl" in matched else "failed")
                            continue
                        if strategy["family"] == "quote_replay":
                            dataset, spec = dataset_for(symbol, strategy, days_ago)
                            outcome.update(start=spec["start"], end=spec["end"])
                            outcome.update(replay_fast_quotes(
                                symbol, self.data(dataset["id"])[symbol], spec["start"], spec["end"], feed,
                                {**DEFAULT_RISK, **spec["risk"]},
                            ))
                            continue
                    else:
                        outcome["comparisons"] = [comparison(symbol, strategy, days_ago)]
                        if not venue:
                            outcome["comparisons"].append(comparison("SPY", strategy, days_ago))
                    dataset, spec = dataset_for(symbol, strategy, days_ago)
                    if venue:
                        spec = {**spec, "label": f"{spec['label']} · {strategy['name'].removeprefix('23/5 · ')}"}
                    spec = validate({**spec, "strategy": strategy["id"]}, dataset)
                    outcome.update(start=spec["start"], end=spec["end"])
                    run_id = self.store.create_run(spec, batch_id)
                    result = self.run_one(run_id, raise_errors=True)
                    if strategy["id"] == "highest_volume_day":
                        control = {**spec, "params": {**spec["params"], "require_box": False},
                                   "split": "stock_reference", "label": "Premarket breakout without consolidation filter"}
                        control_id = self.store.create_run(control, batch_id)
                        metrics = self.run_one(control_id, raise_errors=True)["metrics"]
                        outcome["hvd_control"] = {"run_id": control_id, "trades": metrics["trades"],
                                                  "net_pnl": round(metrics["end_equity"] - spec["risk"]["capital"], 2)}
                    metrics = result["metrics"]
                    winners = sorted(
                        (t for t in result["trades"] if t["net_pnl"] > 0),
                        key=lambda t: -t["net_pnl"],
                    )
                    losers = sorted(
                        (t for t in result["trades"] if t["net_pnl"] < 0),
                        key=lambda t: t["net_pnl"],
                    )
                    outcome.update(
                        status="complete",
                        run_id=run_id,
                        start=spec["start"],
                        end=spec["end"],
                        risk=spec["risk"],
                        costs=metrics["costs"],
                        drawdown=metrics["max_drawdown"],
                        trades=metrics["trades"],
                        wins=len(winners),
                        losses=len(losers),
                        win_rate=metrics["win_rate"],
                        net_pnl=round(metrics["end_equity"] - spec["risk"]["capital"], 2) or 0,
                        assumptions=result["warnings"],
                        top_trades=winners[:5],
                        bottom_trades=losers[:5],
                    )
                except Exception as error:
                    outcome.update(status="failed", message=public_error(error))
                finally:
                    report_progress(len(outcomes))
            report = {
                "batch_id": batch_id,
                "mode": mode,
                "as_of": as_of.isoformat(),
                "symbols": symbols,
                "strategies": strategies,
                "period": period,
                "feed": feed,
                "window_end_offsets_days": windows,
                "risk": dict(DEFAULT_RISK),
                "outcomes": outcomes,
            }
            if study:
                report["study"] = study
            if venue:
                report.update(session_mode="23_5", venue=venue)
            self.store.save_stock_batch(batch_id, report)
            return report

        return self.task(
            "stock backtest", work, total=len(symbols) * len(strategies) * len(windows)
        )

    def submit(self, raw, batch_id=None):
        spec = self.prepare(raw)
        run_id = self.store.create_run(spec, batch_id)
        self.pool.submit(self.run_one, run_id)
        return run_id

    def submit_portfolio(self, raw):
        components = raw.get("components")
        if not isinstance(components, list) or not 2 <= len(components) <= 5:
            raise PublicError("Choose 2–5 strategy allocations")
        capital = float(raw.get("capital", DEFAULT_RISK["capital"]))
        weights = [float(c["weight"]) for c in components]
        if not math.isfinite(capital) or not 200 <= capital <= 1e9:
            raise PublicError("Portfolio capital must be between $200 and $1 billion")
        if any(not math.isfinite(w) or w <= 0 for w in weights) or abs(sum(weights) - 1) > 1e-8:
            raise PublicError("Positive allocation weights must total 100%")
        prepared = []
        for c, weight in zip(components, weights):
            child = c["spec"]
            if child.get("split", "exploratory") != "exploratory":
                raise PublicError("Combined testing currently supports exploratory dates only")
            child = self.prepare(
                {**child, "risk": {**child.get("risk", {}), "capital": capital * weight}}
            )
            prepared.append({"weight": weight, "spec": child})
        first = prepared[0]["spec"]
        if any(
            any(c["spec"][k] != first[k] for k in ("dataset", "start", "end")) for c in prepared
        ):
            raise PublicError("All allocations must use the same dataset and date range")
        spec = {
            **first,
            "strategy": "portfolio",
            "params": {},
            "components": prepared,
            "symbols": sorted({s for c in prepared for s in c["spec"]["symbols"]}),
            "risk": {**first["risk"], "capital": capital},
            "label": str(raw.get("label", "Combined portfolio"))[:120],
        }
        run_id = self.store.create_run(spec)
        self.pool.submit(self.run_one, run_id)
        return run_id

    def batch(self, raw, grid):
        if raw.get("split") == "final_holdout":
            raise PublicError("Final holdout allows only one frozen strategy, not a sweep")
        if not isinstance(grid, dict) or any(
            not isinstance(v, list) or not v for v in grid.values()
        ):
            raise PublicError("Grid must map parameters to nonempty lists")
        count = 1
        for v in grid.values():
            count *= len(v)
        if count > 500:
            raise PublicError("Maximum 500 variants per batch")
        specs = []
        for combination in itertools.product(*grid.values()):
            params = {**raw.get("params", {}), **dict(zip(grid, combination))}
            specs.append(self.prepare({**raw, "params": params}))
        batch_id = uuid.uuid4().hex[:12]
        return {
            "batch_id": batch_id,
            "runs": [self.submit(s, batch_id) for s in specs],
            "count": count,
        }

    def evaluation_dates(self, spec):
        data = self.data(spec["dataset"])
        return sorted(
            {
                b.session
                for symbol in spec["symbols"]
                for b in data[symbol]
                if spec["start"] <= b.session <= spec["end"]
            }
        )

    def walk_forward(self, raw):
        spec = self.prepare(raw)
        if spec["split"] == "final_holdout":
            raise PublicError("Walk-forward cannot access final holdout")
        dates = self.evaluation_dates(spec)
        if len(dates) < 60:
            raise PublicError("Walk-forward needs at least 60 sessions")
        # Fixed parameters, no refitting or hidden winner selection. Nonoverlapping evaluation windows.
        batch_id = "wf-" + uuid.uuid4().hex[:9]
        runs = []
        for i in range(3):
            left = int(len(dates) * (0.4 + i * 0.2))
            right = min(len(dates) - 1, int(len(dates) * (0.6 + i * 0.2)) - 1)
            runs.append(
                self.submit(
                    {
                        **spec,
                        "start": dates[left],
                        "end": dates[right],
                        "split": "walk_forward",
                        "label": f"Walk-forward fold {i + 1}",
                    },
                    batch_id,
                )
            )
        return {"batch_id": batch_id, "runs": runs, "count": 3}

    def task(self, kind, operation, *, total=None):
        task_id = uuid.uuid4().hex[:12]
        with self.lock:
            self.tasks[task_id] = {
                "id": task_id,
                "kind": kind,
                "status": "queued",
                "created": now(),
            }
            if total is not None:
                self.tasks[task_id]["progress"] = {"processed": 0, "total": total}

        def report_progress(processed):
            with self.lock:
                self.tasks[task_id]["progress"] = {"processed": processed, "total": total}

        def work():
            with self.lock:
                self.tasks[task_id]["status"] = "running"
            try:
                result = operation() if total is None else operation(report_progress)
                with self.lock:
                    self.tasks[task_id].update(status="complete", result=result)
            except Exception as error:
                with self.lock:
                    self.tasks[task_id].update(status="failed", error=public_error(error))

        self.pool.submit(work)
        return task_id

    def replay(self, raw=None, advance=False):
        with self.replay_lock:
            return self._replay(raw, advance)

    def _replay(self, raw, advance):
        with self.store.connect() as c:
            row = c.execute("SELECT payload FROM replay WHERE id=1").fetchone()
        state = json.loads(row[0]) if row else None
        if raw:
            spec = self.prepare(raw)
            if spec["split"] == "final_holdout":
                raise PublicError("Replay cannot access final holdout")
            dates = self.evaluation_dates(spec)
            if not dates:
                raise PublicError("No bars for the selected symbols and dates")
            state = {"spec": spec, "dates": dates, "index": -1, "result": None}
        if not state:
            return None
        if (advance or raw) and state["index"] < len(state["dates"]) - 1:
            state["index"] += 1
            spec = {**state["spec"], "end": state["dates"][state["index"]]}
            state["result"] = backtest(
                spec,
                self.store.dataset(spec["dataset"]),
                self.data(spec["dataset"]),
                self.store.events(),
                liquidate_end=False,
            )
            with self.store.connect() as c:
                c.execute(
                    "INSERT OR REPLACE INTO replay VALUES(1,?)",
                    (json.dumps(state, allow_nan=False),),
                )
        return state
