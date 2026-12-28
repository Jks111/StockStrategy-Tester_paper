"""Persist the weekly paper selection and evaluate completed-session group exits."""

import json
import re
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal
from time import monotonic

import pandas as pd

from . import worker_adaptive
from .calendars import sessions
from .domain import instant
from .strategies.weekly_peers import (
    ADAPTIVE,
    FOLLOW,
    JOINT,
    MIX,
    NAMES,
    broken,
    choose,
    independent,
)

ORIGINAL = {k: v for k, v in NAMES.items() if k != ADAPTIVE}

START = "2026-12-14"
ENTRY_MINUTES = 5
MAX_OPEN_MOVE = Decimal("0.01")


def weekly_members(path):
    """Keep the saved SEC membership intact. Alpaca uses dotted share classes."""
    members = json.loads(path.read_text(encoding="utf8"))
    for source, symbol in (("BF-B", "BF.B"), ("BRK-B", "BRK.B")):
        if source in members:
            if symbol in members and members[symbol] != members[source]:
                raise ValueError(f"Conflicting membership dates for {symbol}")
            members[symbol] = members.pop(source)
    return members


def weekly_limit(open_price):
    ceiling = open_price * (1 + MAX_OPEN_MOVE)
    tick = Decimal("0.01") if ceiling >= 1 else Decimal("0.0001")
    return ceiling.quantize(tick, rounding=ROUND_DOWN)


def within_open_band(open_price, ask):
    return open_price * (1 - MAX_OPEN_MOVE) <= ask <= weekly_limit(open_price)


# Frozen comparison size for the two shadow portfolios. Actual orders use strategy caps.
SLOT = Decimal("108.20")


def week_dates(day):
    d = date.fromisoformat(day)
    monday = d - timedelta(days=d.weekday())
    return sorted(sessions("XNYS", monday.isoformat(), (monday + timedelta(days=6)).isoformat()))


def lookback(first):
    d = date.fromisoformat(first)
    return sorted(
        sessions("XNYS", (d - timedelta(days=115)).isoformat(), (d - timedelta(days=1)).isoformat())
    )[-64:]


def make_plan(first, decision, source):
    pairs, leaders, followers, buckets = decision
    count = len(pairs) * 2
    picks = {}
    if count >= 4:
        picks = {
            FOLLOW: followers[:count],
            MIX: independent(leaders, followers, count),
            JOINT: [s for a, b, _ in pairs for s in (a, b)],
        }
        if any(len(set(names)) != count for names in picks.values()):
            raise ValueError("Incomplete weekly selection")
    return dict(
        entry=first,
        signal=lookback(first)[-1],
        source=source,
        eligible=len(buckets),
        picks=picks,
        groups=pairs,
    )


def prices(broker, names, days, now, adjustment):
    series = []
    for i in range(0, len(names), 100):
        batch = names[i : i + 100]
        series.extend(
            broker.history(
                batch, days[0], days[-1], "1Day", "sip", cutoff=now, adjustment=adjustment
            )
        )
    out = pd.DataFrame(index=pd.to_datetime(days), columns=names, dtype=float)
    for bar in series:
        if bar.session in days and bar.symbol in out:
            out.at[pd.Timestamp(bar.session), bar.symbol] = (
                bar.close if adjustment == "all" else bar.volume * bar.close
            )
    return out


class Weekly:
    def __init__(self, root):
        self.folder = root / "weekly-paper"
        self.config = self.folder / "members.json"
        self.enabled = self.config.is_file()
        self.adaptive_folder = self.folder / "adaptive"
        self.adaptive = self.enabled and (self.adaptive_folder / f"{START}.json").is_file()
        self.names = NAMES if self.adaptive else ORIGINAL
        self.adaptive_issue = None
        self.adaptive_retry = 0
        self.plan = {}
        self.failed = set()
        self.checked = None
        self.retry = 0
        self.issue = None
        self.assets = {}
        self.trading_session = None
        self.previously_restricted = set()
        self.opening_attempts = set()
        self.open_day = None
        self.opens = {}
        self.open_retry = 0
        if self.enabled:
            try:
                self.plan = self.read(START)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                self.issue = str(exc)
            if self.adaptive and self.plan:
                self.attach_adaptive(START)

    def attach_adaptive(self, first, broker=None, now=None):
        if not self.adaptive or "adaptive" in self.plan or monotonic() < self.adaptive_retry:
            return
        if self.plan.get("entry") != first or first[:4] != week_dates(first)[-1][:4]:
            return
        try:
            folder = self.adaptive_folder
            if (folder / f"{first}.json").exists():
                extra = worker_adaptive.read_plan(folder, first)
            else:
                if broker is None:
                    return
                extra = worker_adaptive.prepare(
                    folder,
                    first,
                    broker,
                    now,
                    weekly_members(self.config),
                    worker_adaptive.read_plan(folder, START),
                    float(SLOT),
                )
            chosen = extra["books"][extra["choice"]]
            picks = {**self.plan["picks"], ADAPTIVE: chosen}
            self.plan = {**self.plan, "picks": picks, "adaptive": extra}
            self.adaptive_issue = None
        except (
            ValueError,
            KeyError,
            TypeError,
            ArithmeticError,
            OSError,
            StopIteration,
            IndexError,
        ) as exc:
            self.adaptive_issue = f"Adaptive selection unavailable: {exc}"
            self.adaptive_retry = monotonic() + 60

    def read(self, first):
        plan = json.loads((self.folder / f"{first}.json").read_text(encoding="utf8"))
        if plan["entry"] != first or plan["signal"] != lookback(first)[-1]:
            raise ValueError("Wrong weekly plan date")
        expected = [s for a, b, _ in plan["groups"] for s in (a, b)]
        if plan["picks"]:
            if set(plan["picks"]) != set(ORIGINAL) or plan["picks"][JOINT] != expected:
                raise ValueError("Invalid paper groups")
            for names in plan["picks"].values():
                if (
                    len(names) not in (4, 6)
                    or len(names) != len(expected)
                    or len(set(names)) != len(names)
                ):
                    raise ValueError("Invalid weekly slot count")
                if any(not re.fullmatch(r"[A-Z][A-Z.\-]{0,13}", s) for s in names):
                    raise ValueError("Invalid weekly symbol")
        return plan

    def prepare(self, broker, first, now):
        if first == self.plan.get("entry"):
            return
        path = self.folder / f"{first}.json"
        if not path.exists():
            members = weekly_members(self.config)
            days = lookback(first)
            names = sorted([s for s, start in members.items() if start <= days[0]] + ["SPY"])
            px = prices(broker, names, days, now, "all")
            dollars = prices(broker, names, days, now, "split")
            if px.SPY.isna().any() or px.iloc[-1].count() < 0.95 * len(names):
                raise ValueError("Incomplete weekly SIP coverage")
            cohort = pd.DataFrame(dict(ticker=names, start=px.index[0], end=pd.NaT))
            decision = choose(px, dollars, cohort)
            if len(decision[-1]) < 0.9 * len(names):
                raise ValueError("Too many missing weekly histories")
            plan = make_plan(first, decision, "Alpaca SIP")
            temp = path.with_suffix(".tmp")
            temp.write_text(json.dumps(plan, indent=2), encoding="utf8")
            temp.replace(path)
        self.plan = self.read(first)
        self.checked = None
        self.failed = set()
        self.assets = {}

    def refresh(self, broker, now, session, allow_entries, holding_joint):
        if session < START or not (allow_entries or holding_joint) or monotonic() < self.retry:
            return
        dates = week_dates(session)
        if not dates or session not in dates:
            return
        first = dates[0]
        try:
            if (session == first and allow_entries) or holding_joint:
                self.prepare(broker, first, now)
                if session == first and allow_entries:
                    self.attach_adaptive(first, broker, now)
            if holding_joint and first < session and self.checked != session:
                groups = self.plan["groups"]
                days = [self.plan["signal"], *dates[: dates.index(session)]]
                names = sorted({"SPY", *(s for a, _, peers in groups for s in [a, *peers])})
                px = prices(broker, names, days, now, "all")
                if px.isna().any().any():
                    raise ValueError("Incomplete prior closes for coordinated exits")
                relative = (px / px.iloc[0]).sub(px.SPY / px.SPY.iloc[0], axis=0)
                failed = set()
                for leader, follower, peers in groups:
                    if any(broken(row, leader, peers) for _, row in relative.iloc[1:].iterrows()):
                        failed.update([leader, follower])
                self.failed = failed
                self.checked = session
            self.issue = None
        except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
            self.issue = f"Weekly data unavailable: {exc}"
            self.retry = monotonic() + 60

    def opening_prices(self, broker, day, opening, now, symbols):
        """Only accept the raw first regular minute. Never substitute a later bar."""
        if self.open_day != day:
            self.open_day, self.opens, self.open_retry = day, {}, 0
        end = opening + timedelta(minutes=1)
        missing = sorted(set(symbols) - self.opens.keys())
        if missing and now >= end and monotonic() >= self.open_retry:
            self.open_retry = monotonic() + (5 if self.plan.get("entry") == day else 30)
            bars = broker.history(missing, day, day, "1Min", "iex", cutoff=end, adjustment="raw")
            for bar in bars:
                if bar.symbol in missing and bar.session == day and instant(bar.time) == opening:
                    price = Decimal(str(bar.open))
                    if price.is_finite() and price > 0:
                        self.opens[bar.symbol] = price
        return self.opens

    def begin_session(self, day):
        if self.trading_session != day:
            # Premarket answers are provisional in both directions.
            self.previously_restricted = {s for s, ok in self.assets.items() if not ok}
            self.opening_attempts.clear()
            self.assets.clear()
            self.trading_session = day
        else:
            # A temporary restriction should not block the rest of the window.
            self.assets = {s: ok for s, ok in self.assets.items() if ok}

    def opening_checks(self, symbols):
        # Give premarket restrictions an early recheck. Keep advancing through
        # the list even when the first few stocks remain unavailable.
        missing = symbols - self.assets.keys() - self.opening_attempts
        names = sorted(missing, key=lambda s: (s not in self.previously_restricted, s))[:4]
        self.opening_attempts.update(names)
        return names

    def cache_asset(self, symbol, info):
        self.assets[symbol] = (
            isinstance(info, dict) and info.get("status") == "active"
            and info.get("tradable") is True and info.get("fractionable") is True
        )

    def tradable(self, broker, symbol):
        if symbol not in self.assets:
            self.cache_asset(symbol, broker.get("/assets/" + symbol))
        return self.assets[symbol]

    def exit(self, strategy, symbol, entry, day, remaining):
        final = week_dates(entry)[-1]
        if day > final or (day == final and remaining <= 5):
            return "Scheduled weekly exit"
        if (
            strategy == JOINT
            and entry == self.plan.get("entry")
            and day > entry
            and symbol in self.failed
        ):
            return "Leader and peer group trailed SPY"
        return None

    def view(self, only):
        return dict(
            enabled=self.enabled and not only,
            names=self.names,
            shadow_slot=str(SLOT),
            entry_minutes=ENTRY_MINUTES,
            max_open_move=float(MAX_OPEN_MOVE),
            issue=self.issue or self.adaptive_issue,
            plan=self.plan,
        )
