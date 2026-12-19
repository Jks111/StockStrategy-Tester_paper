"""Cycle 014. Read-only historical inputs; all outputs go to an isolated research directory."""

import argparse
import hashlib
import json
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urlencode

import numpy as np
import opportunity_013 as old
import pandas as pd
import weekly_peers_002 as weekly

from quantlab.calendars import schedule
from quantlab.domain import instant

OUT = old.ROOT / "ql-cycle-014"
TAPE = OUT / "iex"
END = "2026-12-11"
IEX_SHA = "5c942c1f805c606dc676e7c9c02d56b48495e31644aa81c82380317c174a0823"
SECTORS = {
    2025: "a4d79622abaec0ccae95fc078e30338ad0d7aa6e0a070c5fc94302301957635e",
    2026: "493d7648fb12515727942f66137d84f1e34e63e8043aa14e0d7c042a7a599873",
}


def rotation(px, volume, members, sectors):
    """Through prior close only. Strong sectors, lagging liquid members beginning to catch up."""
    valid = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    names = sorted((set(valid.ticker) & set(sectors) & set(px)) - {"FOX", "NWS", "GOOG", "SPY"})
    p = px[names]
    keep = (p > 0).all() & (volume[names].median() >= 50e6)
    p = p.loc[:, keep]
    group = pd.Series({s: sectors[s] for s in p})
    ten = p.iloc[-1] / p.iloc[-11] - 1
    sector = ten.groupby(group).transform("median")
    lag = sector - ten
    yesterday = p.iloc[-1] / p.iloc[-2] - 1
    edge = yesterday - yesterday.groupby(group).transform("median")
    eligible = (
        (sector > px.SPY.iloc[-1] / px.SPY.iloc[-11] - 1)
        & (sector > 0)
        & (lag > 0)
        & (lag <= 0.06)
        & (edge > 0)
        & (ten > -0.03)
    )
    rank = (sector + lag + edge)[eligible].sort_values(ascending=False, kind="stable")
    return list(rank.groupby(group, sort=False).head(2).index[:12])


class Inputs:
    def __init__(self):
        px, op, dollars, membership = weekly.load(END)
        self.days = px.loc["2025-01-01":END].index
        self.dates = [str(x.date()) for x in self.days]
        self.minutes = []
        for day in self.dates:
            opening, closing = schedule("XNYS", int(day[:4]))[day]
            self.minutes.append(int((closing - opening).total_seconds() // 60))
        self.weeks = old.plan_weekly(px, dollars, membership, self.days)
        self.sectors = {}
        for year, digest in SECTORS.items():
            src = weekly.check(old.ROOT / f"ql-cycle-009/{year}-sectors.csv", digest)
            frame = pd.read_csv(src)
            self.sectors[year] = dict(
                zip(frame.Symbol.str.replace(".", "-", regex=False), frame["GICS Sector"])
            )
        self.requests = defaultdict(set)
        self.rotate, self.second, self.ends = {}, {}, {}
        self.regime, self.features = {}, {}
        self.closes = {s: px.loc[self.days, s].to_numpy() for s in px}
        self.opens = {s: op.loc[self.days, s].to_numpy() for s in op}
        self.events = defaultdict(list)
        self.legacy = defaultdict(list)
        self.friday = defaultdict(list)
        for t in old.source("011/signals.csv", dtype={"accession": str}).itertuples():
            i = self.days.get_loc(pd.Timestamp(t.signal)) + 1
            assert t.filed < t.signal
            self.events[i].append(("recovery" if t.recovery else "pullback", t.ticker, t.value))
            for k in (i, i + 1):
                self.requests[k].add(t.ticker)
        for t in (
            old.source("006/trades.csv")
            .query("case=='base' and strategy in ['mean_reversion','overnight_weekend']")
            .itertuples()
        ):
            i = self.days.get_loc(pd.Timestamp(t.entry))
            (self.legacy if t.strategy == "mean_reversion" else self.friday)[i].append(t)
        for start, picks in self.weeks.items():
            last = max(t.j for t in picks)
            self.ends[start] = last
            names = {t.ticker for t in picks}
            for i in range(start, min(start + 3, last)):
                self.requests[i].update(names)
                if i > start:
                    self.second[i] = start
                    k = px.index.get_loc(self.days[i])
                    self.rotate[i] = rotation(
                        px.iloc[k - 21 : k],
                        dollars.iloc[k - 21 : k],
                        membership,
                        self.sectors[self.days[i].year],
                    )
                    self.requests[i].update(self.rotate[i])
        for i in self.requests:
            k = px.index.get_loc(self.days[i])
            h = px.iloc[k - 61 : k]
            r = h.SPY.pct_change().dropna()
            self.regime[i] = (
                h.SPY.iloc[-1] > h.SPY.iloc[-20:].mean(),
                r.iloc[-10:].std() <= 1.25 * r.std(),
            )
            move = h.iloc[-1] / h.iloc[-4] - 1
            liquid = dollars.iloc[k - 20 : k].median()
            for s in self.requests[i]:
                self.features[i, s] = (float(move[s] - move.SPY), float(liquid[s]))
        self.tape = {}
        self.raw = {}
        self.spy = {}
        for year in ("25", "26"):
            df = old.source(
                "006/sip" + year + ".csv.gz", usecols=["symbol", "time", "session", "open", "close"]
            )
            spy = df.loc[df.symbol == "SPY"]
            stamp = pd.to_datetime(spy.time, utc=True).dt.tz_convert("America/New_York")
            minute = stamp.dt.hour * 60 + stamp.dt.minute - 570
            self.spy.update(
                {(day, k): o for day, k, o in zip(spy.session, minute, spy.open) if 0 <= k < 15}
            )
            self.raw.update(
                df.sort_values("time").groupby(["session", "symbol"]).close.last().to_dict()
            )

    def cache(self, fetch=False):
        if fetch:
            from quantlab.data.providers import Alpaca, request_json

            client = Alpaca()
            TAPE.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        for n, i in enumerate(sorted(self.requests)):
            day = self.dates[i]
            path = TAPE / f"{day}.json"
            opening = schedule("XNYS", int(day[:4]))[day][0]
            symbols = sorted(s.replace("-", ".") for s in self.requests[i])
            if not path.exists() and fetch:
                params = dict(
                    symbols=",".join(symbols),
                    start=opening.isoformat(),
                    end=(opening + timedelta(minutes=20, seconds=-1)).isoformat(),
                    timeframe="1Min",
                    feed="iex",
                    adjustment="raw",
                    limit=10000,
                )
                response = request_json(
                    "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params),
                    client.headers,
                )
                if response.get("next_page_token") or not isinstance(response.get("bars"), dict):
                    raise ValueError(day)
                data = {"symbols": symbols, "bars": response["bars"]}
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(data, sort_keys=True), encoding="utf8")
                tmp.replace(path)
                time.sleep(0.34)
                if n % 50 == 0:
                    print(n + 1, "of", len(self.requests), day, flush=True)
            blob = path.read_bytes()
            digest.update(blob)
            data = json.loads(blob)
            assert data["symbols"] == symbols
            for name, bars in data["bars"].items():
                symbol = name.replace(".", "-")
                self.tape[i, symbol] = {
                    int((instant(b["t"]) - opening).total_seconds() // 60): b for b in bars
                }
        self.digest = digest.hexdigest()
        if self.digest != IEX_SHA:
            raise ValueError(f"Opening history changed ({self.digest}). Review before scoring.")
        print(len(self.requests), "sessions", len(self.tape), "series", self.digest, flush=True)


WEEKLY = {"adaptive", "followers", "mix", "joint"}
EXTRA = {"top", "retry", "rotation"}
POOL = {"mean", "pullback", "recovery"}
SCENARIOS = ("base", "double", "late8", "miss4", "partial", "slower")
CONFIGS = "ABCDEF"


def limit_fill(bars, cutoff, bp, earliest=1, slower=False, ceiling=np.inf):
    """Previous completed close proxies the ask. No using a future print to select a stock."""
    if 0 not in bars:
        return None
    ref = bars[0]["o"]
    cap = np.floor(min(ref * 1.01, ceiling) * 100 + 1e-8) / 100
    for m in range(earliest, cutoff):
        if m - 1 not in bars:
            continue
        ask = bars[m - 1]["c"] * (1 + bp)
        if not ref * 0.99 <= ask <= cap:
            continue
        # A submitted limit can wait for a later opening print until cancellation.
        for minute in range(m + int(slower), cutoff):
            if minute in bars:
                gross = bars[minute]["o"] * (1 + bp)
                if gross <= cap:
                    return minute, gross / ref
        return None
    return None


@dataclass
class Lot:
    arm: str
    ticker: str
    start: int
    end: int
    amount: float
    buy: float
    early: bool = False
    legacy_sell: float = 0.0
    cost: float = 0.0
    minute: int = 0
    source: str = ""


def weight(history, state, move, liquid, agreement, sector_load):
    """Score only previously closed trades under comparable conditions, shrink small samples."""
    recent = history[-16:]
    similar = [ret for regime, ret in history if regime == state][-24:]

    def quality(values):
        return np.clip(0.5 + sum(values) / (0.08 * (len(values) + 5)), 0, 1)

    return float(
        0.25 * quality(similar)
        + 0.20 * np.clip(0.5 + move / 0.12, 0, 1)
        + 0.20 * min(1, agreement / 2)
        + 0.15 * quality([r for _, r in recent])
        + 0.10 * max(0, 1 - sector_load / 2500)
        + 0.10 * np.clip(np.log10(max(liquid, 1) / 2e7) / 2, 0, 1)
    )


def proposed_multipliers(state):
    return (0.0, 0.5, 1.0)[sum(map(int, state))]


class Replay:
    def __init__(self, data, config, window, case):
        self.m = data
        self.config, self.window, self.case = config, window, case
        self.bp, self.fee = (0.0016, 0.02) if case == "double" else (0.0008, 0.01)
        self.cash = 10000.0
        self.live, self.trades, self.daily = [], [], []
        self.pending = None
        self.hist = defaultdict(list)
        self.stats = Counter()
        self.closed = set()
        self.attempted = set()
        self.week_no = 0
        self.start = -1
        self.entry_cost = 0.0

    def used(self, arms):
        return sum(t.amount for t in self.live if t.arm in arms)

    def sector(self, s):
        return self.m.sectors[self.m.days[self.i].year].get(s, "other")

    def book(self, arm, s, buy, amount, end, minute=1, early=False, legacy_sell=0.0, source=""):
        # All sleeves share one cash ledger. Hold the manual $300 and reserve $1,000 in cash.
        assert np.isfinite(buy) and buy > 0 and end >= self.i
        held = sum(t.amount for t in self.live if t.ticker == s)
        all_used = sum(t.amount for t in self.live)
        cap = min(amount, 1000, 2000 - held, 8700 - all_used, self.cash - 1300 - self.fee)
        if arm in WEEKLY | EXTRA:
            cap = min(
                cap,
                7500 - self.used(WEEKLY | EXTRA),
                self.cash
                - 1300
                - self.fee
                - max(0, 900 - self.used(POOL))
                - max(0, 300 - self.used({"friday"})),
            )
        if arm in EXTRA:
            sector_used = sum(
                t.amount for t in self.live if self.sector(t.ticker) == self.sector(s)
            )
            cap = min(cap, 4500 - self.used(EXTRA), 2500 - sector_used)
        if arm in POOL:
            cap = min(cap, 900 - self.used(POOL))
        if arm == "friday":
            cap = min(cap, 300 - self.used({"friday"}))
        cap = np.floor(cap * 100 + 1e-8) / 100
        if cap < (150 if arm in POOL | EXTRA else 1):
            self.stats["budget_skip"] += 1
            return False
        self.cash -= cap + self.fee
        self.entry_cost += cap
        self.live.append(
            Lot(
                arm,
                s,
                self.i,
                end,
                cap,
                buy,
                early,
                legacy_sell,
                cap * self.bp / (1 + self.bp) + self.fee,
                minute,
                source,
            )
        )
        assert self.cash >= 1299.9999
        return True

    def sell(self, t, price, why):
        assert np.isfinite(price) and price > 0, (self.i, t, price)
        proceeds = t.amount * price * (1 - self.bp) / t.buy
        net = proceeds - t.amount - 2 * self.fee
        self.cash += proceeds - self.fee
        self.live.remove(t)
        self.closed.add(t.ticker)
        self.trades.append(
            dict(
                arm=t.arm,
                ticker=t.ticker,
                entry=self.m.dates[t.start],
                exit=self.m.dates[self.i],
                amount=t.amount,
                minute=t.minute,
                net=net,
                cost=t.cost + t.amount * price / t.buy * self.bp + self.fee,
                reason=why,
                source=t.source,
            )
        )
        if t.arm in WEEKLY | EXTRA:
            self.completed.append((t.arm, self.m.regime[t.start], net / t.amount))

    def quote(self, s, window, delay=1, anchor=None):
        bars = self.m.tape.get((self.i, s), {})
        ceiling = np.inf
        if anchor is not None and 0 in bars:
            ceiling = 1.01 * anchor * bars[0]["o"] / self.m.opens[s][self.i]
        hit = limit_fill(bars, window, self.bp, delay, self.case == "slower", ceiling)
        if hit is None:
            return None
        minute, ratio = hit
        # Same normalized IEX-to-open slippage proxy as 007 on the adjusted daily scale.
        return minute, ratio * self.m.opens[s][self.i]

    def shared(self):
        m, i = self.m, self.i
        requests = []
        if self.pending:
            requests.append(self.pending)
            self.pending = None
        current = sorted(m.events[i], key=lambda v: (v[0] != "recovery", -v[2], v[1]))
        requests.extend((a, s) for a, s, _ in current if a == "recovery")
        requests.extend(("mean", r.symbol) for r in m.legacy[i])
        requests.extend((a, s) for a, s, _ in current if a == "pullback")
        # Process simulated executions by time. Equal-minute ties follow the plan priority.
        fills = []
        for rank, (arm, s) in enumerate(requests):
            hit = (1, None) if arm == "mean" else self.quote(s, 15)
            if hit is not None:
                fills.append((hit[0], rank, arm, s, hit[1]))
        for minute, _, arm, s, price in sorted(fills):
            held = [t for t in self.live if t.arm in POOL]
            if any(t.ticker == s for t in held):
                continue
            if len(held) >= 3 or 900 - self.used(POOL) < 150:
                if arm != "recovery" or self.pending:
                    continue
                choices = []
                for t in held:
                    if t.arm != "pullback" or i - t.start < 5 or t.end == i:
                        continue
                    a = m.closes[t.ticker]
                    spy = m.closes["SPY"]
                    gap = a[i - 1] / a[i - 4] - spy[i - 1] / spy[i - 4]
                    if gap < 0:
                        choices.append((gap, t.ticker, t))
                if choices:
                    victim = min(choices)[2]
                    # The target is observed during this session. Use today's close, never an earlier open.
                    victim.end = i
                    victim.source = "switch"
                    self.pending = (arm, s)
                    break
                continue
            if arm == "mean":
                r = next(r for r in m.legacy[i] if r.symbol == s)
                self.book(
                    arm,
                    s,
                    r.buy * (1 + self.bp),
                    min(300, r.budget / 10),
                    m.days.get_loc(pd.Timestamp(r.exit)),
                    legacy_sell=r.sell,
                )
            else:
                self.book(arm, s, price, 450 if arm == "recovery" else 300, i + 9, minute)

    def primary(self):
        self.week_no += 1
        self.start = self.i
        self.attempted = set()
        self.bought = set()
        self.names = defaultdict(list)
        for t in self.m.weeks[self.i]:
            self.names[t.ticker].append(t.arm)
        self.stats["planned"] += len(self.m.weeks[self.i])
        if self.case == "miss4" and self.week_no % 4 == 0:
            return
        delay = 8 if self.case == "late8" else 1
        fills = []
        for n, t in enumerate(self.m.weeks[self.i]):
            s = t.ticker
            fill = self.quote(s, self.window, delay)
            if not fill:
                bars = self.m.tape.get((self.i, s), {})
                self.stats["no_open" if 0 not in bars else "no_fill"] += 1
                continue
            budget = t.amount
            if self.case == "partial":
                if (n + self.week_no) % 5 == 0:
                    continue
                if (n + self.week_no) % 5 == 1:
                    budget *= 0.5
            fills.append((fill[0], n, t, fill[1], budget))
        for minute, _, t, price, budget in sorted(fills):
            if self.book(t.arm, t.ticker, price, budget, t.j, minute, t.at_open):
                self.bought.add(t.ticker)
                self.stats["filled"] += 1

    def supplemental(self):
        m, i = self.m, self.i
        start = m.second[i]
        assert start == self.start
        stop = m.ends[start]
        state = m.regime[i]
        scale = proposed_multipliers(state) if self.config == "F" else 1.0
        room = min(7500 - self.used(WEEKLY | EXTRA), 4500 * scale - self.used(EXTRA))
        if room < 150:
            return
        # Select and size before looking at any of today's minute bars or later fills.
        groups = defaultdict(list)
        held = {t.ticker for t in self.live}
        # Keep room for known shared signals without peeking at their later fills.
        protected = {s for _, s, _ in m.events[i]} | {r.symbol for r in m.legacy[i]}
        if self.pending:
            protected.add(self.pending[1])
        rotations = set(m.rotate[i])
        for s in sorted(set(self.names) | rotations):
            if s in self.closed or s in self.attempted or s in protected:
                continue
            p = m.closes[s]
            previous = p[i - 1]
            existing = [t for t in self.live if t.arm in WEEKLY and t.ticker == s]
            if existing and i == start + 1 and previous > max(t.buy for t in existing):
                arm = "top"
            elif s in self.names and s not in self.bought and s not in held and self.config in "DF":
                # A separate, fresh catch-up signal. Do not retry if the stock ran away.
                anchor = m.opens[s][start]
                if not (
                    0.97 <= previous / anchor <= 1.01
                    and previous / p[i - 2] >= m.closes["SPY"][i - 1] / m.closes["SPY"][i - 2]
                ):
                    continue
                arm = "retry"
            elif s in rotations and s not in held and s not in self.names and self.config in "EF":
                arm = "rotation"
            else:
                continue
            move, liquid = m.features[i, s]
            if not np.isfinite([move, liquid]).all():
                continue
            sector_used = sum(
                t.amount for t in self.live if self.sector(t.ticker) == self.sector(s)
            )
            if sector_used > 2350:
                continue
            # Related weekly votes count once. A distinct rotation or insider signal adds confirmation.
            agreement = (
                int(s in self.names)
                + int(s in rotations)
                + int(any(t.ticker == s and t.arm in {"pullback", "recovery"} for t in self.live))
            )
            parent = self.names[s][0] if s in self.names else "rotation"
            score = weight(self.hist[parent], state, move, liquid, agreement, sector_used)
            priority = (
                score
                if self.config in "CF"
                else (-m.rotate[i].index(s) if arm == "rotation" else move)
            )
            groups[arm].append((priority, s, score, parent))
        candidates = []
        for arm, rows in groups.items():
            for priority, s, score, parent in sorted(rows, reverse=True)[:6]:
                candidates.append((arm, s, score if self.config in "CF" else 1.0, parent))
        # Equal group budgets, then equal or score-weighted names. Unfilled allocations stay cash.
        allocation = {}
        for arm in groups:
            rows = [c for c in candidates if c[0] == arm]
            denom = sum(c[2] for c in rows)
            for _, s, w, parent in rows:
                allocation[s] = min(1000, room / len(groups) * w / denom)
        sector_room = defaultdict(lambda: 2500.0)
        for t in self.live:
            sector_room[self.sector(t.ticker)] -= t.amount
        for arm, s, _, parent in candidates:
            sector = self.sector(s)
            held = sum(t.amount for t in self.live if t.ticker == s)
            allocation[s] = min(allocation[s], sector_room[sector], 2000 - held)
            if allocation[s] < 150:
                continue
            sector_room[sector] -= allocation[s]
            hit = self.quote(s, self.window, anchor=m.opens[s][start] if arm == "retry" else None)
            if not hit:
                continue
            minute, buy = hit
            if self.book(
                arm,
                s,
                buy,
                allocation[s],
                min(stop, i + 1) if arm == "rotation" else stop,
                minute,
                source=parent,
            ):
                self.attempted.add(s)

    def run(self):
        m = self.m
        for i, day in enumerate(m.dates):
            self.i = i
            self.closed = set()
            self.completed = []
            self.entry_cost = 0.0
            active = bool(self.live)
            for t in self.live.copy():
                if t.end == i and (t.early or t.arm == "friday"):
                    self.sell(t, t.legacy_sell or m.opens[t.ticker][i], "open")
            if i in m.weeks:
                self.primary()
            if self.config != "A" and i in m.second:
                self.supplemental()
            self.shared()
            invested = self.used(WEEKLY | EXTRA | POOL | {"friday"})
            assert invested <= 8700.00001
            assert self.used(WEEKLY | EXTRA) <= 7500.00001 and self.used(POOL) <= 900.00001
            assert all(t.end >= i for t in self.live)
            # Capital at cost after morning trading, before close sales. Do not overstate
            # Friday overnight exposure by counting it as a full regular session.
            for t in self.live.copy():
                if t.end == i:
                    self.sell(t, t.legacy_sell or m.closes[t.ticker][i], "close")
            for r in m.friday[i]:
                self.book(
                    "friday",
                    r.symbol,
                    r.buy * (1 + self.bp),
                    100,
                    m.days.get_loc(pd.Timestamp(r.exit)),
                    minute=m.minutes[i] - 4,
                    early=True,
                    legacy_sell=r.sell,
                )
            equity = self.cash
            for t in self.live:
                price = m.raw[day, t.ticker] if t.legacy_sell else m.closes[t.ticker][i]
                equity += price * t.amount / t.buy
            assert np.isfinite(equity)
            self.daily.append(
                dict(
                    day=day,
                    equity=equity,
                    invested=invested,
                    overnight=sum(t.amount for t in self.live),
                    entries=self.entry_cost,
                    active=int(active or self.entry_cost > 0),
                    cash=self.cash,
                )
            )
            for arm, state, ret in self.completed:
                self.hist[arm].append((state, ret))
        assert not self.live
        assert abs(self.cash - 10000 - sum(t["net"] for t in self.trades)) < 1e-5
        return pd.DataFrame(self.daily).set_index("day"), pd.DataFrame(self.trades)


PERIODS = {
    "all": ("2025", END),
    "2025": ("2025", "2025-12-31"),
    "2026": ("2026", END),
    "2025_Q1Q3": ("2025", "2025-09-30"),
    "2026_Q1Q3": ("2026", "2026-09-30"),
    "tail": ("2026-10", END),
}


def metrics(daily, trades, start, end):
    segment = daily.loc[start:end]
    base = daily.equity.shift(fill_value=10000.0).loc[segment.index[0]]
    equity = np.r_[base, segment.equity.to_numpy()]
    exits = trades[trades.exit.between(start, end)]
    return dict(
        net=equity[-1] - base,
        drawdown=max(np.maximum.accumulate(equity) - equity),
        utilization=segment.invested.mean() / 100,
        overnight=segment.overnight.mean() / 100,
        active=segment.active.sum(),
        days=len(segment),
        low=(segment.invested < 3000).sum(),
        entries=trades.entry.between(start, end).sum(),
        buy_days=(segment.entries > 0).sum(),
        purchases=segment.entries.sum(),
        exit_costs_both_sides=exits.cost.sum(),
        extra=exits.loc[exits.arm.isin(EXTRA), "net"].sum(),
        matched=exits.matched.sum(),
    )


def control(m, r, trades):
    # SPY with the same dollars, entry minute and holding dates as supplemental trades.
    lookup = dict(zip(m.dates, range(len(m.days))))
    for t in trades.itertuples():
        if t.arm not in EXTRA:
            yield 0.0
            continue
        spy = m.spy[t.entry, t.minute] / m.spy[t.entry, 0] * m.opens["SPY"][lookup[t.entry]]
        sale = m.closes["SPY"][lookup[t.exit]]
        yield t.amount * (sale * (1 - r.bp) / (spy * (1 + r.bp)) - 1) - 2 * r.fee


def passive(m):
    cost = 8699.99
    qty = cost / (m.opens["SPY"][0] * 1.0008)
    equity = 1300 + qty * m.closes["SPY"]
    equity[-1] -= qty * m.closes["SPY"][-1] * 0.0008 + 0.01
    data = pd.DataFrame(
        dict(equity=equity, invested=cost, overnight=cost, active=1, entries=0.0), index=m.dates
    )
    data.loc[m.dates[-1], "overnight"] = 0.0
    data.loc[m.dates[0], "entries"] = cost
    trades = pd.DataFrame(
        [
            dict(
                arm="spy",
                entry=m.dates[0],
                exit=m.dates[-1],
                net=equity[-1] - 10000,
                cost=0.02 + qty * (m.opens["SPY"][0] + m.closes["SPY"][-1]) * 0.0008,
                matched=0.0,
            )
        ]
    )
    return data, trades


def robustness(summary, replays):
    rows = []
    for window in (5, 15):
        base = summary.query("window==@window and case=='base'").set_index(["config", "period"])
        stress = summary.query("window==@window and case=='double' and period=='all'").set_index(
            "config"
        )
        pnl = replays[window].diff().fillna(replays[window] - 10000.0)
        monthly = pnl.groupby(pnl.index.str[:7]).sum()
        # Paired circular three-month blocks. Exploratory intervals, no multiple-testing correction.
        rng = np.random.default_rng(1400)
        idx = (rng.integers(0, len(monthly), size=(5000, 8, 1)) + np.arange(3)) % len(monthly)
        for config in CONFIGS[1:]:
            delta = monthly[config] - monthly.A
            interval = np.quantile(delta.to_numpy()[idx].sum(axis=(1, 2)), [0.025, 0.975])
            ok = all(
                base.loc[config, p]["net"] > base.loc["A", p]["net"]
                and base.loc[config, p]["utilization"] > base.loc["A", p]["utilization"]
                for p in ("2025", "2026")
            )
            risk = all(
                base.loc[config, p]["drawdown"] <= 1.1 * base.loc["A", p]["drawdown"]
                for p in ("2025", "2026", "all")
            )
            double = stress.loc[config, "net"] - stress.loc["A", "net"]
            trimmed = delta.sum() - delta.max()
            rows.append(
                dict(
                    window=window,
                    config=config,
                    gain=delta.sum(),
                    wins=(delta > 0).sum(),
                    months=len(delta),
                    no_best=trimmed,
                    double_delta=double,
                    low95=interval[0],
                    high95=interval[1],
                    annual=ok,
                    risk=risk,
                    passed=ok and risk and double > 0 and trimmed > 0,
                )
            )
    return pd.DataFrame(rows)


def evaluate(m):
    results = []
    saved = {}
    for window in (5, 15):
        saved[window] = pd.DataFrame(index=m.dates)
        for case in SCENARIOS:
            for config in CONFIGS:
                r = Replay(m, config, window, case)
                daily, trades = r.run()
                trades["matched"] = list(control(m, r, trades))
                tag = dict(window=window, case=case, config=config)
                for period, span in PERIODS.items():
                    results.append(dict(**tag, period=period, **metrics(daily, trades, *span)))
                if case == "base":
                    saved[window][config] = daily.equity
                for name, table in (("daily", daily.reset_index()), ("trades", trades)):
                    first = window == 5 and case == "base" and config == "A"
                    table.assign(**tag).to_csv(
                        OUT / (name + ".csv"),
                        mode="w" if first else "a",
                        header=first,
                        index=False,
                        float_format="%.8f",
                        lineterminator="\n",
                    )
                if config == "A":
                    print(window, case, dict(r.stats), flush=True)
    daily, trades = passive(m)
    for period, span in PERIODS.items():
        results.append(
            dict(
                window=0, case="base", config="SPY", period=period, **metrics(daily, trades, *span)
            )
        )
    frame = pd.DataFrame(results)
    gates = robustness(frame, saved)
    for name, df in (("summary", frame), ("screen", gates)):
        df.to_csv(OUT / (name + ".csv"), index=False, float_format="%.8f", lineterminator="\n")
    print(gates.round(2).to_string(index=False))
    manifest = {
        f: hashlib.sha256((OUT / f).read_bytes()).hexdigest()
        for f in ("summary.csv", "screen.csv", "daily.csv", "trades.csv")
    }
    manifest.update(iex=m.digest, sources=old.SOURCES, sectors=SECTORS)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    inputs = Inputs()
    inputs.cache(args.fetch)
    if not args.fetch:
        evaluate(inputs)
