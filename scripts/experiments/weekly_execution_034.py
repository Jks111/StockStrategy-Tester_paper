"""Study 034. Only archived research inputs. Run from a development clone with -B."""

import hashlib
import itertools
import json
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
import retries_019 as sim

ex = sim.ex
ref = ex.ref
OUT = ex.OUT.parent / "ql-cycle-034"
FEEDS = ("iex", "open", "quote", "both", "sip")
BANDS = {
    "1-1": (100, 100),
    "0.75-0.75": (75, 75),
    "1.5-1.5": (150, 150),
    "2-2": (200, 200),
    "2-1": (200, 100),
    "1-2": (100, 200),
}
ORDERS = ("cap", "extra", "retry", "patient")
CASES = ("base", "double", "strict", "route16", "late")
GRID = list(itertools.product(FEEDS, BANDS, ORDERS))
PERIODS = ("2025", "2026", "all")
LIMITS = {"adaptive": 3000, "followers": 1500, "joint": 1200, "mix": 1800}
CONTROL = "iex/1-1/cap"
CUTOFF = 300
# 033 BC. Net, drawdown, utilization, fills by phase.
PIN = [
    (2789.180678614, 1341.738215599, 42.898419262, 1308),
    (2442.047349820, 1340.548902052, 42.746633402, 1302),
    (2963.611183568, 1319.358427815, 42.462762500, 1295),
    (3109.011412484, 1342.265702562, 42.293004303, 1290),
    (2776.626126030, 1350.972576992, 42.412881352, 1293),
]


def guard(event, args):
    if event in (
        "socket.connect",
        "socket.getaddrinfo",
        "subprocess.Popen",
        "os.system",
        "os.remove",
        "os.rename",
        "sqlite3.connect",
    ):
        raise RuntimeError(event)
    if event == "open" and isinstance(args[0], (bytes, str)):
        p = Path(os.fsdecode(args[0]))
        if (
            p.name == ".env"
            or args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
            and not p.resolve().is_relative_to(OUT)
        ):
            raise RuntimeError("Outside study scope")


def reference(iex, sip, feed):
    if feed == "sip" or (feed in ("open", "both") and not iex.reference):
        return sip.reference
    return iex.reference


def offer(iex, sip, feed, second):
    if feed == "sip":
        return sip.signal.at(second, 5)
    q = iex.signal.at(second, 60)
    if q is None and feed in ("quote", "both"):
        return sip.signal.at(second, 5)
    return q


@lru_cache(maxsize=410000)
def decision(iex, sip, feed, band, start):
    refpx = reference(iex, sip, feed)
    if not refpx:
        return "missing_open", None, None
    if not iex.ratio:
        return "no_adjustment", None, None
    low, high = BANDS[band]
    floor = refpx * (1 - low / 10000)
    cap = ex.tick(refpx * (1 + high / 10000))
    state = "no_quote"
    for sec in range(start, CUTOFF, 5):
        quote = offer(iex, sip, feed, sec)
        if not quote:
            continue
        if floor <= quote[1] <= cap:
            return "eligible", sec, quote[1]
        state = "outside"
    return state, None, None


def execute(iex, sip, feed, band, rule, sec, ask, dollars, route, strict):
    """Return fill, number of routed retries, and breach of the normal cap."""
    refpx = reference(iex, sip, feed)
    high = BANDS[band][1]
    cap = ex.tick(refpx * (1 + high / 10000))
    extra = ex.tick(refpx * (1 + (high + 25) / 10000))
    price = {"patient": min(cap, ex.tick(ask * 0.9985)), "extra": extra}.get(rule, cap)
    retry = rule in ("retry", "patient") and sec + 35 + route < CUTOFF
    expiry = sec + 35 if retry else CUTOFF
    hit = iex.book.execute(sec + route, expiry, price, dollars, strict)
    count = 0
    if retry and not hit:
        _, later, _ = decision(iex, sip, feed, band, expiry)
        if later is not None and later + route < CUTOFF:
            count = 1
            price = extra if rule == "retry" else cap
            hit = iex.book.execute(later + route, CUTOFF, price, dollars, strict)
            if hit:
                assert hit.second >= later + route
    if hit:
        assert sec + route <= hit.second < CUTOFF and hit.price <= price + 1e-8
    return hit, count, int(bool(hit and hit.price > cap + 1e-8))


@lru_cache(maxsize=180000)
def schedule_for(iex, sip, feed, band, phase, late):
    return decision(iex, sip, feed, band, 60 + phase + 15 * late)


class Trial(ex.Portfolio):
    def __init__(self, m, policy, phase, case):
        super().__init__(m, case="double" if case == "double" else "base")
        self.feed, self.band, self.order_rule = policy
        self.phase = phase
        self.late = case == "late"
        self.route = {"route16": 16, "late": 6}.get(case, 1)
        self.strict = case == "strict"
        self.counts = {"2025": Counter(), "2026": Counter()}

    def primary(self):
        m, i = self.m, self.i
        plans = m.weeks[i]
        counts = self.counts[m.dates[i][:4]]
        sizes = [t.amount for t in plans]
        counts["planned"] += len(plans)
        shadow = copy(self)
        shadow.live, shadow.stats = self.live.copy(), self.stats.copy()
        ready = []
        for symbol, indices in m.groups34[i].items():
            iex, sip = m.market18[i, symbol], m.feed_checks["sip_all"][i, symbol]
            why, sec, ask = schedule_for(iex, sip, self.feed, self.band, self.phase, self.late)
            if sec is None:
                counts[why] += len(indices)
            else:
                ready.append((sec, indices, iex, sip, ask))
        filled = []
        for sec, indices, iex, sip, ask in sorted(ready, key=lambda v: v[0]):
            slots = sim.reserve(shadow, plans, indices, sizes)
            counts["budget"] += len(indices) - len(slots)
            if not slots:
                continue
            dollars = round(sum(x for k, x in slots), 2)
            hit, retry, breach = execute(
                iex,
                sip,
                self.feed,
                self.band,
                self.order_rule,
                sec,
                ask,
                dollars,
                self.route,
                self.strict,
            )
            counts["retries"] += retry * len(slots)
            counts["above_cap"] += breach * len(slots)
            counts["retry_fills"] += int(bool(retry and hit)) * len(slots)
            counts["filled" if hit else "expired"] += len(slots)
            if hit:
                for k, amount in slots:
                    filled.append((hit.second, k, amount, hit.price * iex.ratio))
        for arm, limit in LIMITS.items():
            assert shadow.used({arm}) <= limit + 1e-6
        for second, k, amount, raw in sorted(filled):
            t = plans[k]
            assert self.book(
                t.arm, t.ticker, raw * (1 + self.bp), amount, t.j, int(second // 60), t.at_open
            )
            assert self.live[-1].amount == amount
        assert self.cash >= shadow.cash - 1e-6


def score(m, policy, phase, case):
    simrun = Trial(m, policy, phase, case)
    daily, trades = simrun.run()
    trades["matched"] = 0
    by_year = simrun.counts
    by_year["all"] = by_year["2025"] + by_year["2026"]
    records = []
    for period in PERIODS:
        c = by_year[period]
        assert c["planned"] == sum(
            c[k]
            for k in (
                "filled",
                "expired",
                "budget",
                "missing_open",
                "no_adjustment",
                "no_quote",
                "outside",
            )
        )
        r = ref.metrics(daily, trades, *ref.PERIODS[period])
        fields = (
            "planned filled expired budget missing_open no_adjustment no_quote outside "
            "retries above_cap retry_fills"
        ).split()
        records.append(
            dict(
                policy="/".join(policy),
                feed=policy[0],
                band=policy[1],
                order=policy[2],
                phase=phase,
                case=case,
                period=period,
                net=r["net"],
                dd=r["drawdown"],
                use=r["utilization"],
                cost=r["exit_costs_both_sides"],
                **{k: c[k] for k in fields},
            )
        )
    assert sum(trades.arm.isin(ref.WEEKLY)) == c["filled"]
    if case == "base" and policy == GRID[0]:
        assert np.allclose(
            [records[-1][k] for k in ("net", "dd", "use", "filled")], PIN[phase], rtol=0, atol=1e-6
        ), records[-1]
    return records, daily.equity.to_numpy()


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    assert len(GRID) == len(set(GRID)) == 120
    OUT.mkdir(exist_ok=True)
    sys.addaudithook(guard)
    started = time.monotonic()
    m = ex.prev.load()
    coverage = ex.histories(m)
    coverage.to_csv(OUT / "coverage.csv", index=False)
    m.groups34 = {}
    for i, plans in m.weeks.items():
        m.groups34[i] = defaultdict(list)
        for k, t in enumerate(plans):
            m.groups34[i][t.ticker].append(k)
    print("Verified", len(m.dates), len(m.weeks), sum(map(len, m.weeks.values())), flush=True)
    paths = []
    curves = {"date": m.dates}

    def progress(case, n):
        print(case, n, "elapsed", round(time.monotonic() - started, 1), flush=True)

    for case in CASES:
        for index, policy in enumerate(GRID):
            for phase in range(5):
                rows, equity = score(m, policy, phase, case)
                paths.extend(rows)
                if case == "base":
                    curves["/".join(policy) + "/" + str(phase)] = equity
            if index == 0 or (index + 1) % 30 == 0:
                progress(case, index + 1)
        pd.DataFrame(paths).to_csv(OUT / "paths.csv", index=False, float_format="%.9f")
        if case == "base":
            pd.DataFrame(curves).to_csv(OUT / "daily.csv", index=False, float_format="%.9f")
    summarize(pd.DataFrame(paths), pd.DataFrame(curves))
    manifest = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in [Path(__file__), *OUT.glob("*.csv")]
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2))
    progress("complete", len(paths))


def summarize(paths, daily):
    assert len(paths) == 120 * 5 * 5 * 3
    keys = ["case", "period", "phase"]
    ctr = paths[paths.policy == CONTROL].set_index(keys)
    df = paths.join(ctr[["net", "dd", "use", "filled"]], on=keys, rsuffix="_base")
    for k in ("net", "dd", "use", "filled"):
        df["delta_" + k] = df[k] - df[k + "_base"]
    df["win"] = (df.delta_net > 1e-6).astype(int)
    by = df.groupby(["case", "period", "policy", "feed", "band", "order"])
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
    # Keep weeks paired across strategies and timing phases. Four-week moving blocks.
    eq = daily.set_index("date")
    weeks = eq.diff()
    weeks.iloc[0] = eq.iloc[0] - 10000
    weeks = weeks.groupby(pd.to_datetime(eq.index).to_period("W-FRI")).sum()
    rng = np.random.default_rng(3401)
    n = len(weeks)
    starts = rng.integers(n, size=(5000, (n + 3) // 4))
    blocks = ((starts[:, :, None] + np.arange(4)) % n).reshape(len(starts), -1)[:, :n]
    weights = np.array([np.bincount(b, minlength=n) for b in blocks])
    checks = []
    for policy in map("/".join, GRID):
        gap = np.column_stack([weeks[f"{policy}/{i}"] - weeks[f"{CONTROL}/{i}"] for i in range(5)])
        lo, hi = np.quantile(np.median(weights @ gap, axis=1), [0.025, 0.975])
        checks.append(
            dict(policy=policy, lo=lo, hi=hi, trimmed=np.median(gap.sum(axis=0) - gap.max(axis=0)))
        )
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


def render_report():
    """Regenerate the offline viewer from completed, aggregate study files."""
    rows = pd.read_csv(OUT / "summary.csv")
    checks = pd.read_csv(OUT / "screen.csv").set_index("policy")
    curves = pd.read_csv(OUT / "daily.csv")
    assert len(rows) == 1800 and len(checks) == 120 and len(curves) == 488
    main = rows[(rows.period == "all") & (rows["case"] == "base")]
    focus = main.loc[main.net.idxmax(), "policy"]
    best = main.loc[main.policy == focus].iloc[0]
    split = rows[rows.policy.eq(focus) & rows["case"].eq("base")].set_index("period")
    data = {
        "focus": focus,
        "verdict": f"{int(checks.passes.sum())} of 120 policies passed every screen.",
        "intro": (
            f"The highest combined median profit was ${best.net:,.0f} before market data fees. "
            f"Its paired difference from the current rules was {split.loc['2025', 'delta_net']:+,.0f} USD "
            f"in 2025 and {split.loc['2026', 'delta_net']:+,.0f} USD in 2026. "
            "These periods were used in previous research. No trading rules have changed."
        ),
        "rows": json.loads(rows.to_json(orient="records", double_precision=6)),
        "screen": json.loads(checks.to_json(orient="index", double_precision=6)),
        "days": curves.date.tolist(),
        "equity": {k: curves[k + "/0"].round(2).tolist() for k in checks.index},
    }
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    assert template.count("/*DATA*/null") == 1
    body = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    page = template.replace("/*DATA*/null", body.replace("<", r"\u003c"))
    (OUT / "report.html").write_text(page, encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] != ["--report"]:
        main()
    render_report()
