"""Study 035. Offline simulations only. Keep the primary account unchanged."""

import gzip
import hashlib
import itertools
import json
import math
import os
import platform
import sys
import time
from collections import Counter, defaultdict
from copy import copy
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import retry_inputs_035 as inputs
import weekly_execution_034 as prior

from quantlab.strategies.weekly_adaptive import voting

ex, ref, OUT = prior.ex, prior.ref, inputs.OUT
RETRIES = ("none", "tuesday", "below_close", "below_open", "red_monday", "next", "week", "rerank")
LATER = ("off", "tue", "rest")
GRID = list(itertools.product(RETRIES, ("off", "first"), LATER))
CONTROL = "/".join(GRID[0])
PRIMARY = "below_close/off/off"
CASES = prior.CASES
PERIODS = prior.PERIODS
BASE_SHA = "798d0a0b03362e1bc77223eb4d7be1506accad24d8291d3a535ac167cfa11725"
FROZEN = prior.OUT / "paths.csv"
LABELS = {
    "none": "No retry",
    "tuesday": "Tuesday",
    "below_close": "Tuesday below Mon close",
    "below_open": "Tuesday below Mon open",
    "red_monday": "Tuesday after red Mon",
    "next": "Next trading day",
    "week": "Rest of week",
    "rerank": "Still ranked each day",
}
REPLACE = {"off": "None", "first": "First morning", "tue": "Tuesday", "rest": "All later mornings"}


def retry_due(rule, gap, tuesday, qualified, red):
    if gap == 0:
        return True
    if rule == "none":
        return False
    if rule == "week":
        return True
    if rule == "rerank":
        return qualified
    if rule == "next":
        return gap == 1
    return tuesday and (rule != "red_monday" or red)


def strictly_below(value):
    return (math.ceil(value * 100 - 1e-8) - 1) / 100


def refresh(px, vol, members, k, vote):
    """Use completed days only. Never look up the current session close."""
    pairs, leaders, followers, _ = ref.weekly.choose(
        px.iloc[k - 64 : k], vol.iloc[k - 64 : k], members
    )
    joint = [s for a, b, _ in pairs for s in (a, b)] if len(pairs) >= 2 else []
    active = voting(px.iloc[k - 131 : k], vol.iloc[k - 131 : k], members) if vote else joint
    return dict(
        joint=joint,
        adaptive=active,
        followers=followers[: len(joint)],
        mix=ref.weekly.independent(leaders, followers, len(joint)),
    )


def prepare():
    ref.weekly.check(FROZEN, BASE_SHA)
    weeks = json.loads(ref.weekly.check(inputs.SPEC, inputs.SPEC_SHA).read_bytes())
    m = ref.Inputs()
    m.cache()
    m.weeks35 = weeks
    m.jobs = inputs.jobs(weeks)
    m.seed = {}
    m.live_rank = {}
    m.pair_exit = set()
    px, _, vol, members = ref.weekly.load(ref.END)
    m.px, m.vol, m.members = px, vol, members
    m.verified = hashlib.sha256()
    m.cover = []
    assert len(m.dates) == 488 and len(m.jobs) == 482
    # Verify the original 018 hash including quiet-session tapes, although
    # only first-session weekly tapes enter this comparison.
    h = hashlib.sha256()
    for day, feed, offset, _ in ex.source.jobs():
        if feed != "sip":
            continue
        h.update(gzip.decompress(ex.source.path(day, "sip").read_bytes()))
        if offset == 60:
            h.update(gzip.decompress(ex.source.path(day, "iex").read_bytes()))
            h.update((ex.OUT / f"opens/{day}.json").read_bytes())
    assert h.hexdigest() == ex.QUOTE_SHA
    for start, plans in m.weeks.items():
        w = weeks[m.dates[start]]
        end = m.ends[start]
        assert w["days"] == m.dates[start : end + 1]
        assert all(t.ticker in w["originals"][t.arm] for t in plans)
        for i in range(start, end + 1):
            m.seed[i] = start
            # 014's return-history bookkeeping does not feed this fixed-size test.
            m.regime.setdefault(i, (False, False))
    return m


def track_ranks(m, i):
    a = m.seed[i]
    w = m.weeks35[m.dates[a]]
    k = m.px.index.get_loc(m.days[i])
    if a == i:
        m.live_rank = {key: set(v) for key, v in w["originals"].items()}
        m.pair_exit = set()
        assert str(m.px.index[k - 1].date()) == w["signal"]
    else:
        today = refresh(m.px, m.vol, m.members, k, w["vote"])
        for arm in m.live_rank:
            m.live_rank[arm].intersection_update(today[arm])
        relative = m.px.iloc[k - 1] / m.px.loc[w["signal"]]
        relative -= relative.SPY
        for leader, peer, group in w["pairs"]:
            if ref.weekly.broken(relative, leader, group):
                m.pair_exit.update([leader, peer])
    for t in m.weeks[a]:
        if t.arm == "joint":
            assert (t.ticker in m.pair_exit) == (t.at_open and i >= t.j)


def load_day(m, i, wait):
    day = m.dates[i]
    path = inputs.CACHE / (day + ".json.gz")
    elapsed = 0
    while wait and not path.exists():
        if elapsed % 300 == 0:
            print("Waiting on historical coverage", day, elapsed, flush=True)
        if elapsed >= 1800:
            raise TimeoutError(day)
        time.sleep(10)
        elapsed += 10
    raw = gzip.decompress(path.read_bytes())
    m.verified.update(raw)
    d = json.loads(raw)
    assert d["names"] == m.jobs[day] and d["day"] == day
    opening = ex.schedule("XNYS", int(day[:4]))[day][0]
    units = 100 if day < "2025-11-03" else 1
    market = {}
    coverage = Counter()

    def add(name, op, ix, base, sip, frozen):
        symbol = name.replace(".", "-")
        assert symbol not in market
        ratio = m.opens[symbol][i] / base if base else None
        if ratio is not None and not np.isfinite(ratio):
            ratio = None
        coverage["names"] += 1
        coverage["original"] += int(frozen)
        coverage["iex_open"] += int(bool(op))
        coverage["iex_quotes"] += len(ix)
        coverage["sip_quotes"] += len(sip)
        if op and any(0.99 * op <= r[2] <= ex.tick(1.01 * op) for r in ix):
            coverage["possible"] += 1
            if not ratio or not sip:
                coverage["missing_execution_data"] += 1
        market[symbol] = ex.Market(
            m,
            i,
            symbol,
            True,
            op,
            ratio,
            {},
            ex.Series(ix, opening, units),
            ex.Series(sip, opening, units),
            0,
        )

    if i in m.weeks:

        def read(feed):
            return json.loads(gzip.decompress(ex.source.path(day, feed).read_bytes()))["quotes"]

        sx, ix = read("sip"), read("iex")
        starts = json.loads((ex.OUT / f"opens/{day}.json").read_bytes())
        for s in sorted({t.ticker for t in m.weeks[i]}):
            name = s.replace("-", ".")
            bars = starts.get(name, [])
            base = bars[0]["o"] if bars and ex.instant(bars[0]["t"]) == opening else None
            add(name, m.tape.get((i, s), {}).get(0, {}).get("o"), ix[name], base, sx[name], True)
    for name in d["names"]:
        op = d["opens"][name]
        base = d["sip_open"].get(name, [])
        ix = d["iex"].get(name, [])
        assert len(op) <= 1 and len(base) <= 1
        if op and any(0.99 * op[0] <= r[2] <= ex.tick(1.01 * op[0]) for r in ix):
            assert name in d["sip_open"] and (not base or name in d["sip"])
        add(
            name,
            op[0] if op else None,
            ix,
            base[0] if base else None,
            d["sip"].get(name, []),
            False,
        )
    m.cover.append(dict(day=day, **coverage))
    return market


@lru_cache(maxsize=None)
def offer(book, start, anchor=None):
    if not book.reference or not book.ratio:
        return None
    cap = ex.tick(book.reference * 1.01)
    low = book.reference * 0.99
    if anchor is not None:
        cap = min(cap, strictly_below(anchor / book.ratio))
    if cap < low:
        return None
    for sec in range(start, 300, 5):
        quote = book.signal.at(sec, 60)
        if quote and low <= quote[1] <= cap:
            return sec, cap
    return None


@lru_cache(maxsize=None)
def execution(book, sec, limit, dollars, route, strict):
    return book.book.execute(sec + route, 300, limit, dollars, strict)


def proposals(m, i, policy, phase, late):
    """Build timestamped opportunities without looking at execution outcomes."""
    rule, first, later = policy
    start = m.seed[i]
    gap = i - start
    tuesday = gap == 1 and m.days[start].weekday() == 0 and m.days[i].weekday() == 1
    substitutes = (
        first == "first" if gap == 0 else (later == "rest" or (later == "tue" and tuesday))
    )
    plan = m.weeks35[m.dates[start]]
    candidates = []
    for index, t in enumerate(m.weeks[start]):
        s = t.ticker
        if t.arm == "joint" and s in m.pair_exit:
            continue
        red = gap > 0 and m.closes[s][start] < m.opens[s][start]
        due = retry_due(rule, gap, tuesday, s in m.live_rank[t.arm], red)
        if due:
            anchor = None
            if gap and rule in ("below_open", "below_close"):
                anchor = (m.opens if rule == "below_open" else m.closes)[s][start]
            attempt = offer(m.market35[s], 60 + phase + 15 * late, anchor)
            if attempt:
                sec, cap = attempt
                candidates.append((sec, 0, index, 0, s, cap, "retry" if gap else "original"))
        if substitutes:
            for rank, u in enumerate(plan["backups"][t.arm + "/" + s], 1):
                if t.arm == "joint" and u in m.pair_exit:
                    continue
                attempt = offer(m.market35[u], (240 if due else 60 + 15 * late) + phase)
                if attempt:
                    sec, cap = attempt
                    candidates.append((sec, 1, index, rank, u, cap, "replacement"))
    return sorted(candidates)


def select(plans, events, filled, consumed):
    """Reserve each plan slot and each strategy/name at most once per morning."""
    claimed = set(filled)
    assigned = set(consumed)
    groups = {}
    for sec, _, idx, rank, s, cap, kind in events:
        key = plans[idx].arm, s
        if idx in claimed or key in assigned:
            continue
        if s in groups and groups[s][0] != sec:
            continue
        groups.setdefault(s, (sec, []))[1].append((idx, rank, cap, kind))
        claimed.add(idx)
        assigned.add(key)
    return groups


class Trial(ref.Replay):
    """Advance 014 one day at a time so the full grid shares one daily quote tape."""

    def __init__(self, m, policy, phase, case):
        super().__init__(m, "A", 5, "double" if case == "double" else "base")
        self.policy, self.phase, self.mode = policy, phase, case
        self.route = {"route16": 16, "late": 6}.get(case, 1)
        self.totals = defaultdict(Counter)
        self.net_trades = 0
        self.year_equity = [10000.0]
        self.filled = set()
        self.consumed = set()
        self.key = "/".join(policy)
        self.aligned = phase == 0 and case == "base"

    def purchase(self, i, events, c):
        m = self.m
        start = m.seed[i]
        plans = m.weeks[start]
        groups = select(plans, events, self.filled, self.consumed)
        if not groups:
            return
        # Reserve even when the quote model ultimately reports no fill.
        shadow = copy(self)
        shadow.live, shadow.stats = self.live.copy(), self.stats.copy()
        hits = []
        for symbol, (sec, slots) in groups.items():
            batch = []
            for idx, rank, cap, kind in slots:
                t = plans[idx]
                if shadow.book(t.arm, symbol, 1.0, t.amount, m.ends[start]):
                    batch.append((idx, rank, cap, kind, shadow.live[-1].amount))
                else:
                    c["budget"] += 1
            if not batch:
                continue
            dollars = round(sum(x[-1] for x in batch), 2)
            limit = min(x[2] for x in batch)
            book = m.market35[symbol]
            hit = execution(book, sec, limit, dollars, self.route, self.mode == "strict")
            if hit is None:
                c["expired"] += len(batch)
                continue
            assert sec + self.route <= hit.second < 300 and hit.price <= limit + 1e-8
            for idx, rank, cap, kind, paid in batch:
                hits.append((hit.second, idx, symbol, paid, kind, rank, hit.price * book.ratio))
        for arm, limit in prior.LIMITS.items():
            assert shadow.used({arm}) <= limit + 1e-6
        for second, idx, symbol, amount, kind, rank, price in sorted(hits):
            t = plans[idx]
            assert idx not in self.filled and (t.arm, symbol) not in self.consumed
            assert (symbol != t.ticker) == (kind == "replacement")
            if kind == "retry" and self.policy[0] in ("below_close", "below_open"):
                anchor = (m.opens if self.policy[0] == "below_open" else m.closes)[symbol][start]
                assert price < anchor and m.days[i].weekday() == 1
            assert self.book(
                t.arm,
                symbol,
                price * (1 + self.bp),
                amount,
                m.ends[start],
                int(second // 60),
                source=kind,
            )
            assert self.live[-1].amount == amount
            self.filled.add(idx)
            self.consumed.add((t.arm, symbol))
            c[kind] += 1
            c["weekly_spend"] += amount
            if kind != "original":
                c["added_spend"] += amount
            if self.aligned:
                m.audit.append(
                    (
                        self.key,
                        m.dates[start],
                        idx,
                        t.arm,
                        t.ticker,
                        kind,
                        m.dates[i],
                        symbol,
                        rank,
                        round(second, 5),
                        amount,
                        price,
                    )
                )
        assert self.cash >= shadow.cash - 1e-6

    def advance(self, i, events):
        m = self.m
        day = m.dates[i]
        self.i = i
        self.closed = set()
        self.completed = []
        self.entry_cost = 0.0
        c = self.totals[day[:4]]
        if i in m.weeks:
            assert not any(t.arm in ref.WEEKLY for t in self.live)
            self.filled.clear()
            self.consumed.clear()
            c["planned"] += len(m.weeks[i])
        for t in self.live.copy():
            if (t.arm == "joint" and t.ticker in m.pair_exit) or (
                t.end == i and (t.early or t.arm == "friday")
            ):
                self.sell(t, t.legacy_sell or m.opens[t.ticker][i], "open")
        if events:
            self.purchase(i, events, c)
        self.shared()
        invested = sum(t.amount for t in self.live)
        assert (
            invested <= 8700.00001
            and self.used(ref.WEEKLY) <= 7500.00001
            and self.used(ref.POOL) <= 900.00001
        )
        for t in self.live.copy():
            assert t.end >= i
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
        for t in self.trades:
            c["cost"] += t["cost"]
            self.net_trades += t["net"]
            if t["arm"] in ref.WEEKLY:
                c[t["source"] + "_net"] += t["net"]
                c["weekly_sales"] += 1
        self.trades.clear()
        c["use_total"] += invested / 100
        c["days"] += 1
        self.year_equity.append(equity)

    def finish(self):
        assert not self.live and abs(self.cash - 10000 - self.net_trades) < 1e-5
        counts = self.totals
        counts["all"] = counts["2025"].copy()
        # Counter addition discards negative sleeve returns.
        counts["all"].update(counts["2026"])
        for period in PERIODS:
            c = counts[period]
            lo = 0 if period != "2026" else counts["2025"]["days"]
            eq = np.asarray(self.year_equity[lo : lo + c["days"] + 1])
            r, f, s = self.policy
            filled = sum(c[x] for x in ["original", "retry", "replacement"])
            assert c["planned"] >= filled == c["weekly_sales"]
            yield dict(
                policy=self.key,
                rule=r,
                first=f,
                later=s,
                period=period,
                phase=self.phase,
                case=self.mode,
                net=eq[-1] - eq[0],
                dd=max(np.maximum.accumulate(eq) - eq),
                use=c["use_total"] / c["days"],
                filled=filled,
                missed=c["planned"] - filled,
                **{
                    k: c[k]
                    for k in "cost planned original retry replacement weekly_spend added_spend original_net retry_net replacement_net expired budget".split()
                },
            )


def simulate(m, wait=False, limit=None):
    runs = [Trial(m, p, h, c) for p, h, c in itertools.product(GRID, range(5), CASES)]
    m.audit = []
    started = time.monotonic()
    equity = pd.read_csv(prior.OUT / "daily.csv")
    assert list(equity.date) == m.dates
    for i, day in enumerate(m.dates):
        if i in m.seed:
            track_ranks(m, i)
            m.market35 = load_day(m, i, wait)
        schedules = {}
        for run in runs:
            key = run.policy, run.phase, run.mode == "late"
            if key not in schedules:
                schedules[key] = proposals(m, i, *key) if i in m.seed else []
            run.advance(i, schedules[key])
            if run.key == CONTROL and run.mode == "base":
                expected = equity.at[i, prior.CONTROL + "/" + str(run.phase)]
                assert abs(run.year_equity[-1] - expected) < 1e-6, (
                    day,
                    run.phase,
                    run.year_equity[-1],
                    expected,
                )
        offer.cache_clear()
        execution.cache_clear()
        m.market35 = {}
        if i % 20 == 0 or i + 1 == len(m.dates):
            print(
                "Validated through", day, "elapsed", round(time.monotonic() - started), flush=True
            )
        if limit and i >= limit:
            return
    paths = pd.DataFrame(row for run in runs for row in run.finish())
    curves = pd.DataFrame(
        {
            "date": m.dates,
            **{r.key + "/" + str(r.phase): r.year_equity[1:] for r in runs if r.mode == "base"},
        }
    )
    validate(paths)
    paths.to_csv(OUT / "paths.csv", index=False, float_format="%.9f")
    curves.to_csv(OUT / "daily.csv", index=False, float_format="%.9f")
    pd.DataFrame(m.cover).fillna(0).to_csv(OUT / "coverage.csv", index=False)
    pd.DataFrame(
        m.audit,
        columns="policy week slot strategy planned kind day bought rank seconds amount adjusted_price".split(),
    ).to_csv(OUT / "aligned_fills.csv", index=False)
    (OUT / "market.sha256").write_text(m.verified.hexdigest())
    print("Validated", len(paths), "records", m.verified.hexdigest(), flush=True)


def validate(paths):
    assert (
        len(paths) == len(GRID) * 5 * 5 * 3
        and not paths.duplicated(["policy", "phase", "case", "period"]).any()
    )
    old = pd.read_csv(FROZEN)
    keys = ["period", "phase", "case"]
    matched = paths[paths.policy == CONTROL].merge(
        old[old.policy == prior.CONTROL], on=keys, validate="one_to_one"
    )
    assert len(matched) == 75
    for k in "filled net dd use cost planned expired budget".split():
        assert np.allclose(matched[k + "_x"], matched[k + "_y"], rtol=0, atol=1e-6), k
    assert (paths.filled == paths.original + paths.retry + paths.replacement).all()
    assert paths[paths.rule.eq("none")].retry.eq(0).all()
    assert paths[paths["first"].eq("off") & paths.later.eq("off")].replacement.eq(0).all()
    for k in [
        "filled",
        "net",
        "cost",
        "planned",
        "weekly_spend",
        "retry_net",
        "replacement_net",
        "original_net",
    ]:
        t = paths.pivot(index=["policy", "phase", "case"], columns="period", values=k)
        assert np.allclose(t["all"], t["2025"] + t["2026"], rtol=0, atol=1e-6)


def summarize(paths, daily):
    validate(paths)
    keys = ["case", "period", "phase"]
    ctr = paths[paths.policy == CONTROL].set_index(keys)
    df = paths.join(ctr[["net", "dd", "use", "filled"]], on=keys, rsuffix="_base")
    for k in ("net", "dd", "use", "filled"):
        df["delta_" + k] = df[k] - df[k + "_base"]
    df["win"] = (df.delta_net > 1e-6).astype(int)
    by = df.groupby(["case", "period", "policy", "rule", "first", "later"])
    tab = by.median(numeric_only=True).drop(columns=["phase", "win"])
    tab["wins"] = by.win.sum()
    tab["worst_delta"] = by.delta_net.min()
    tab["best_delta"] = by.delta_net.max()
    tab = tab.reset_index()
    tab["pass_screen"] = (
        (tab.net > tab.net_base + 1e-6)
        & (tab.use > tab.use_base + 1e-6)
        & (tab.filled > tab.filled_base)
        & (tab.dd <= 1.1 * tab.dd_base)
    )
    tab.to_csv(OUT / "summary.csv", index=False, float_format="%.8f")
    eq = daily.set_index("date")
    diff = eq.diff()
    diff.iloc[0] = eq.iloc[0] - 10000
    weeks = diff.groupby(pd.to_datetime(eq.index).to_period("W-FRI")).sum()
    rng = np.random.default_rng(3501)
    n = len(weeks)
    starts = rng.integers(n, size=(5000, (n + 3) // 4))
    blocks = ((starts[:, :, None] + np.arange(4)) % n).reshape(len(starts), -1)[:, :n]
    weights = np.array([np.bincount(b, minlength=n) for b in blocks])
    checks = []
    timeline = []
    for policy in map("/".join, GRID):
        gap = np.column_stack([weeks[f"{policy}/{i}"] - weeks[f"{CONTROL}/{i}"] for i in range(5)])
        lo, hi = np.quantile(np.median(weights @ gap, axis=1), [0.025, 0.975])
        gains = np.median(gap, axis=1)
        checks.append(
            dict(
                policy=policy,
                lo=lo,
                hi=hi,
                trimmed=np.median(gap.sum(axis=0) - gap.max(axis=0)),
                winning_weeks=sum(gains > 1e-6),
                losing_weeks=sum(gains < -1e-6),
            )
        )
        for week, values in zip(weeks.index, gap, strict=True):
            timeline.append([policy, str(week.end_time.date()), np.median(values), *values])
    pd.DataFrame(
        timeline, columns=["policy", "week", "median_delta", *[f"offset_{i}" for i in range(5)]]
    ).to_csv(OUT / "weeks.csv", index=False, float_format="%.8f")
    result = pd.DataFrame(checks).set_index("policy")
    for case in CASES:
        frame = tab[(tab["case"] == case) & (tab.period == "all")].set_index("policy")
        result[case] = frame.delta_net
    for period in PERIODS:
        frame = tab[(tab["case"] == "base") & (tab.period == period)].set_index("policy")
        result["screen_" + period] = frame.pass_screen
    result["passes"] = result[["screen_" + p for p in PERIODS]].all(axis=1) & (
        result[[*CASES, "trimmed"]].min(axis=1) > 1e-6
    )
    result.to_csv(OUT / "screen.csv", float_format="%.8f")
    return tab, result


def verify_fills(tab):
    f = pd.read_csv(OUT / "aligned_fills.csv", keep_default_na=False)
    assert not f.duplicated(["policy", "week", "slot"]).any()
    assert not f.duplicated(["policy", "week", "strategy", "bought"]).any()
    assert (f.amount <= 1000).all() and (f.seconds < 300).all()
    assert f.groupby(["policy", "week"]).amount.sum().max() <= 7500.00001
    assert (f["kind"].eq("replacement") == f.bought.ne(f.planned)).all()
    assert (f["kind"].eq("retry") == ((f.day > f.week) & f.bought.eq(f.planned))).all()
    aligned = tab[(tab["case"] == "base") & (tab.period == "all") & (tab.phase == 0)].set_index(
        "policy"
    )
    assert f.groupby("policy").size().eq(aligned.sort_index().filled).all()
    assert np.allclose(f.groupby("policy").amount.sum(), aligned.sort_index().weekly_spend)
    px, op, _, _ = ref.weekly.load(ref.END)
    picks = json.loads(inputs.SPEC.read_bytes())
    for r in f.itertuples(index=False):
        rule, first, later = r.policy.split("/")
        week = picks[r.week]
        assert r.day in week["days"]
        if r.kind == "replacement":
            assert r.bought == week["backups"][r.strategy + "/" + r.planned][r.rank - 1]
            if r.day == r.week:
                assert first == "first" and r.seconds >= 240
            else:
                assert later == "rest" or (later == "tue" and pd.Timestamp(r.day).weekday() == 1)
        if r.kind != "retry":
            continue
        if rule in ("tuesday", "below_open", "below_close", "red_monday"):
            assert pd.Timestamp(r.week).weekday() == 0 and pd.Timestamp(r.day).weekday() == 1
        if rule == "next":
            assert r.day == week["days"][1]
        if rule == "below_close":
            assert r.adjusted_price < px.at[pd.Timestamp(r.week), r.bought]
        if rule == "below_open":
            assert r.adjusted_price < op.at[pd.Timestamp(r.week), r.bought]
        if rule == "red_monday":
            assert px.at[pd.Timestamp(r.week), r.bought] < op.at[pd.Timestamp(r.week), r.bought]


def report():
    paths = pd.read_csv(OUT / "paths.csv")
    daily = pd.read_csv(OUT / "daily.csv")
    verify_fills(paths)
    tab, result = summarize(paths, daily)
    assert len(tab) == 720 and len(result) == 48 and len(daily) == 488
    main = tab[(tab.period == "all") & (tab["case"] == "base")]
    focus = main.loc[main.net.idxmax(), "policy"]
    data = dict(
        focus=focus,
        primary=PRIMARY,
        base=CONTROL,
        checks=json.loads(result.to_json(orient="index", double_precision=6)),
        rows=json.loads(tab.to_json(orient="records", double_precision=6)),
        days=daily.date.tolist(),
        equity={k: daily[k + "/0"].round(2).tolist() for k in result.index},
        labels=LABELS,
        replacements=REPLACE,
    )
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    assert template.count("/*DATA*/null") == 1
    body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (OUT / "report.html").write_text(
        template.replace("/*DATA*/null", body.replace("<", r"\u003c")), encoding="utf-8"
    )
    names = [
        Path(__file__),
        Path(__file__).with_suffix(".html"),
        Path(inputs.__file__),
        inputs.SPEC,
        *OUT.glob("*.csv"),
        OUT / "report.html",
    ]
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in names}
    hashes.update(
        market=(OUT / "market.sha256").read_text(), control=BASE_SHA, prior_quotes=ex.QUOTE_SHA
    )
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2))
    print("Screen passes", result.passes.sum(), "combined leader", focus)


def guard(event, args):
    if event == "open" and isinstance(args[0], (bytes, str)):
        p = Path(os.fsdecode(args[0]))
        if (
            p.name == ".env"
            or args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            and not p.resolve().is_relative_to(OUT)
        ):
            raise RuntimeError("Outside study scope")
    elif event in (
        "socket.connect",
        "socket.getaddrinfo",
        "subprocess.Popen",
        "os.system",
        "os.remove",
        "os.rename",
        "sqlite3.connect",
    ):
        raise RuntimeError(event)


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert Path(".quantlab-mode").read_text().strip() == "development"
    assert len(set(GRID)) == 48
    sys.addaudithook(guard)
    if "--report" not in sys.argv:
        simulate(prepare(), wait="--wait" in sys.argv, limit=12 if "--test" in sys.argv else None)
        if "--test" in sys.argv:
            return
    report()


if __name__ == "__main__":
    main()
