"""Dated SEC plans and the shared recovery allocation for the Alpaca paper worker."""

import json
import math
import re
import subprocess
import sys
import threading
from datetime import date, timedelta
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path
from time import monotonic

from .calendars import schedule, sessions
from .domain import instant
from .strategies.insiders import NAMES, POOL, PULLBACK, RECOVERY

ENTRY_MINUTES = 15
MAXIMUM = D("900")
MINIMUM = D("150")
SLOTS = {RECOVERY: D("450"), PULLBACK: D("300"), "mean_reversion": D("300")}
PREFIX = "Recovery replacement / "


@lru_cache(maxsize=256)
def horizon(day):
    start = date.fromisoformat(day)
    return sorted(sessions("XNYS", day, (start + timedelta(days=35)).isoformat()))[:10]


@lru_cache(maxsize=128)
def previous(day):
    end = date.fromisoformat(day) - timedelta(days=1)
    return max(sessions("XNYS", (end - timedelta(days=12)).isoformat(), end.isoformat()))


def valid(plan, day):
    if plan["entry"] != day or plan["signal"] != previous(day) or plan["coverage"] < 500:
        return False
    if not isinstance(plan["prices"], dict) or not isinstance(plan["picks"], list):
        return False
    if len(set(p["ticker"] for p in plan["picks"])) != len(plan["picks"]):
        return False
    opened = schedule("XNYS", int(day[:4]))[day][0]
    generated = instant(plan["generated"])
    signal = plan["signal"]
    if not schedule("XNYS", int(signal[:4]))[signal][1] < generated < opened:
        return False
    for p in plan["picks"]:
        if not (
            p["strategy"] in NAMES
            and re.fullmatch(r"[A-Z][A-Z0-9.-]{0,14}", p["ticker"])
            and previous(signal) <= p["filed"] < signal
            and p["value"] >= 100000
            and p["relative20"] <= -0.03
            and p["reason"] == "Eligible"
            and instant(p["accepted"]) <= instant(p["seen"]) <= generated
            and re.fullmatch(r"\d{10}-\d{2}-\d{6}", p["accession"])
        ):
            return False
        if p["strategy"] == RECOVERY and not (
            p["solvent"] and p["weak"] and p["available"] >= 4 and p["red"] >= 3
        ):
            return False
    return True


def limit(sizing, strategy, symbol, usage, occupied):
    room = max(D(0), MAXIMUM - sum((usage.get(s, D(0)) for s in POOL), D(0)))
    cap = min(sizing["cap"], room, SLOTS[strategy]).quantize(D(".01"), rounding="ROUND_DOWN")
    if len(occupied) >= 3 or symbol in occupied:
        cap = D(0)
    sizing.update(
        cap=cap,
        strategy_room=room,
        minimum=MINIMUM,
        slot=SLOTS[strategy],
        budget=cap if cap >= MINIMUM else D(0),
    )
    return sizing


def rank(strategy):
    return POOL.index(strategy) if strategy in POOL else 3


def weakest(prices, buys, quantities, day, blocked):
    choices = []
    for key, buy in buys.items():
        s, t = key
        if s != PULLBACK or quantities[key] <= 0 or t in blocked:
            continue
        days = horizon(buy["day"])
        momentum = prices.get(t, {}).get("excess3")
        if (
            days[5] <= day < days[-1]
            and isinstance(momentum, (int, float))
            and math.isfinite(momentum)
            and momentum < 0
        ):
            choices.append((momentum, t, key))
    return min(choices)[2] if choices else None


class InsiderPlans:
    def __init__(self, root):
        self.folder = Path(root) / "portfolio-insiders"
        self.enabled = (self.folder / "paper.enabled").is_file()
        self.plan = {}
        self.picks = {}
        self.issue = None
        self.job = None
        self.retry = 0
        self.shadow = {}
        self.state = {}
        self.switch = None

    def load(self, day):
        path = self.folder / (day + ".json")
        if not path.exists():
            return {}
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
            if valid(plan, day):
                return plan
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            pass
        self.issue = "Invalid dated filing plan. Insider entries disabled."
        return {}

    def prepare(self, day):
        root = Path(__file__).resolve().parents[2]
        try:
            for script, args in [
                ("collect_portfolio_insiders", ["--all", "--days", "7"]),
                ("prepare_insider_portfolio", ["--entry", day]),
                ("insider_shadows", ["--through", day]),
            ]:
                subprocess.run(
                    [sys.executable, "-B", str(root / "scripts" / (script + ".py")), *args],
                    cwd=root,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=1800,
                    check=True,
                )
            self.issue = None
        except (OSError, subprocess.SubprocessError):
            self.issue = f"{script} failed. Check coverage and dated files."
        finally:
            self.retry = monotonic() + 900

    def refresh(self, session, now, is_open, rows, quantities):
        if not self.enabled:
            return
        prev = previous(session)
        ready = schedule("XNYS", int(prev[:4]))[prev][1] + timedelta(minutes=16)
        if now < ready:
            return
        if self.plan.get("entry") != session:
            self.plan = self.load(session)
            self.picks = {}
            if self.plan:
                self.issue = None
            elif (
                not is_open
                and monotonic() >= self.retry
                and (not self.job or not self.job.is_alive())
                and self.folder.resolve()
                == Path(__file__).resolve().parents[2] / "var" / "portfolio-insiders"
            ):
                self.job = threading.Thread(target=self.prepare, args=(session,), daemon=True)
                self.job.start()
        self.switch = None
        if not self.plan:
            if is_open and not self.issue:
                self.issue = "Missing pre-open filing plan. Insider entries skipped today."
            return
        picks = list(self.plan["picks"])
        # A confirmed full sale is the durable ticket. Never infer released funds from an intent.
        for r in rows:
            if (
                r["day"] == prev
                and r["strategy"] == PULLBACK
                and r["side"] == "sell"
                and r["status"] == "filled"
                and D(r["qty"]) > 0
                and r["reason"].startswith(PREFIX)
                and quantities.get((PULLBACK, r["symbol"]), D(0)) == 0
            ):
                for p in self.load(prev).get("picks", []):
                    if p["strategy"] == RECOVERY and r["reason"] == PREFIX + p["accession"]:
                        picks.insert(0, dict(p, replaces=r["symbol"]))
        self.switch = next(
            (
                r
                for r in rows
                if r["day"] == session
                and r["strategy"] == PULLBACK
                and r["side"] == "sell"
                and r["status"] not in {"canceled", "expired", "rejected"}
                and r["reason"].startswith(PREFIX)
            ),
            None,
        )
        self.picks = {(r["strategy"], r["ticker"]): r for r in picks}

    def view(self):
        plan = self.plan
        try:
            path = self.folder / "shadows.json"
            if self.enabled and path.exists():
                self.shadow = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            self.shadow = {}
        return dict(
            enabled=self.enabled,
            names=NAMES,
            issue=self.issue,
            scanning=bool(self.job and self.job.is_alive()),
            pool=POOL,
            cap=float(MAXIMUM),
            slots={k: float(v) for k, v in SLOTS.items()},
            plan={
                k: plan.get(k) for k in ("entry", "signal", "coverage", "generated", "candidates")
            },
            picks=list(self.picks.values()),
            positions=self.state,
            shadow=self.shadow,
        )
