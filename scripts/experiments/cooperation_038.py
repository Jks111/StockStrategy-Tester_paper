"""038. Offline cooperation and spare-capital reversal, on the frozen 032 account."""

import hashlib
import json
import platform
import sys
from collections import defaultdict
from copy import copy
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple
from unittest.mock import patch

import capital_030 as reserve
import intelligence_037 as prior
import numpy as np
import pandas as pd

OUT = prior.OUT.parent / "ql-cycle-038"
REFERENCE = prior.OUT / "trades-control.csv"
SHA = "d27f7cc7672865bdb7fb0983cf844983cb9048334a90a89dab1ca2fb1a4dc35a"


class Evidence(NamedTuple):
    exit: str
    amount: float
    net: float
    senders: set
    regime: str


def settled(trades, day):
    start = str((pd.Timestamp(day) - pd.Timedelta(weeks=52)).date())
    return [t for t in trades if start <= t.exit < day]


def rate(rows):
    return sum(t.net for t in rows) / sum(t.amount for t in rows)


def learn(rows, senders, regime):
    signs = set()
    for sender in senders:
        matched = [t for t in rows if sender in t.senders]
        rest = [t for t in rows if sender not in t.senders]
        if min(len(matched), len(rest)) >= 6:
            result = rate(matched)
            lift = result - rate(rest)
            if result > 0 and lift > 0.0025:
                signs.add(1)
            if result < 0 and lift < -0.0025:
                signs.add(-1)
    similar = [t for t in rows if t.regime == regime]
    specialized = int(np.sign(rate(similar))) if len(similar) >= 8 else 0
    return int(1 in signs), -int(-1 in signs), specialized


def swap(plans, scores):
    """One replacement. Preserve the recipient's exit rule and all original evidence."""
    names = {t.ticker for t in plans if t.arm != "joint"}
    held = {(t.arm, t.ticker) for t in plans}
    changes = []
    for k, t in enumerate(plans):
        if t.arm == "joint":
            continue
        old = scores[t.arm, t.ticker]
        for s in sorted(names):
            if (t.arm, s) not in held and old < 0 < scores[t.arm, s]:
                changes.append((old - scores[t.arm, s], k, s))
    result = list(plans)
    if changes:
        _, k, s = min(changes)
        result[k] = replace(plans[k], ticker=s)
    return result


def features(m):
    px, _, _, members = prior.base.ref.weekly.load(prior.base.ref.END)
    ret = px.pct_change(fill_method=None)
    m.reversal38 = defaultdict(list)
    m.ranked38, m.v38 = {}, {}
    nominees = defaultdict(set)
    for i, plans in m.weeks.items():
        for t in plans:
            nominees[m.dates[i], t.ticker].add(t.arm)
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == SHA
    ref = pd.read_csv(REFERENCE)
    reference = defaultdict(list)
    for t in ref[ref.arm.isin(prior.ARMS)].itertuples():
        assert t.arm in nominees[t.entry, t.symbol]
        reference[t.entry].append(t)
    records, history, reserve_rows = [], defaultdict(list), []
    for i, day in enumerate(m.dates):
        k = px.index.get_loc(m.days[i])
        assert k >= 21 and px.index[k - 1] < m.days[i]
        last = px.index[k - 1]
        for r, j, g in m.reserve30[i]:
            signal = prior.reversal(px[r.symbol].iloc[k - 13 : k].to_numpy())
            reserve_rows.append((day, str(last.date()), r.symbol, signal))
            if signal == 1:
                m.reversal38[i].append((r, j, g))
        if i not in m.weeks:
            continue
        plans = m.weeks[i]
        active = members[(members.start <= last) & (members.end.isna() | (members.end > last))]
        names = sorted((set(active.ticker) & set(px)) - {"SPY", "GOOG", "FOX", "NWS"})
        market = ret.SPY.iloc[k - 20 : k]
        universe = ret[names].iloc[k - 20 : k].dropna(axis=1)
        flags = (
            market.std() * np.sqrt(252) > 0.20,
            ((1 + universe).prod() > 1).mean() > 0.50,
            universe.corrwith(market).median() > 0.50,
        )
        ranks, regimes = {}, {}
        candidates = sorted({t.ticker for t in plans})
        for arm in prior.ARMS:
            rows = settled(history[arm], day)
            for s in candidates:
                regime = "".join(str(int(x)) for x in (*flags, m.sector32[i, s] > 2000))
                regimes[s] = regime
                senders = nominees[day, s] - {arm}
                a, c, d = learn(rows, senders, regime)
                rev = prior.reversal(px[s].iloc[k - 13 : k].to_numpy())
                ranks[arm, s] = a + c + rev
                m.v38[i, arm, s] = dict(A=a, C=c, D=d)
                records.append(
                    dict(
                        day=day,
                        asof=str(last.date()),
                        arm=arm,
                        symbol=s,
                        original=arm in nominees[day, s],
                        last_exit=max((t.exit for t in rows), default=""),
                        regime=regime,
                        A=a,
                        C=c,
                        D=d,
                        reversal=rev,
                        rank_score=a + c + rev,
                    )
                )
        m.ranked38[i] = swap(plans, ranks)
        for t in reference[day]:
            history[t.arm].append(
                Evidence(
                    t.exit, t.amount, t.net, nominees[day, t.symbol] - {t.arm}, regimes[t.symbol]
                )
            )
    frame = pd.DataFrame(records)
    assert (frame.last_exit < frame.day).all()
    frame.to_csv(OUT / "features.csv", index=False)
    pd.DataFrame(reserve_rows, columns=["day", "asof", "symbol", "signal"]).to_csv(
        OUT / "reserve.csv", index=False
    )
    print(
        "votes",
        frame[frame.original][list("ACD")].abs().sum().to_dict(),
        "swaps",
        sum(m.ranked38[i] != list(v) for i, v in m.weeks.items()),
        "reversals",
        sum(map(len, m.reversal38.values())),
        flush=True,
    )


class Trial(prior.Trial):
    def __init__(self, m, label, case, schedule):
        if "B" in label:
            m = copy(m)
            m.weeks = m.ranked38
        super().__init__(m, "control", case, schedule)
        self.changes = "" if label == "control" else label

    def goal(self, s, target, confirmed, arm, weekly):
        original = super().goal(s, target, confirmed, arm, weekly)
        if not weekly:
            return original
        row = self.m.v38[self.i, arm, s]
        score = sum(row[key] for key in self.changes if key in row)
        new = prior.resize(original, score) if score else original
        self.adjusted += int(new != original)
        return new

    def event_goal(self, s, g, initial):
        return initial if g == 2 else super().event_goal(s, g, initial)

    def allocate(self):
        super().allocate()
        if "E" not in self.changes or not self.m.reversal38[self.i]:
            return
        self.context()
        extra = reserve.room(sum(t.amount for t in self.shadow))
        if extra <= 0:
            return
        self.start = self.schedule[self.i]
        self.event_cap = 7500
        self.caps = [0, 0, self.used[2] + extra]
        for r, j, g in self.m.reversal38[self.i]:
            if self.r_count >= 4 or self.caps[2] - self.used[2] < 150:
                break
            self.later(r, j, g, "reserve")


def qualify(tab):
    baseline = tab.loc["control"]
    return (
        (tab.net > baseline.net + 1e-6)
        & (tab.utilization > baseline.utilization + 1e-6)
        & (tab.drawdown <= baseline.drawdown * 1.10)
    )


def summarize():
    raw = pd.read_csv(OUT / "paths.csv", dtype={"period": str})
    assert len(raw) == 32 * 4 * 4 * 3 and raw.fallback.max() == 0
    keys = ["case", "second", "period"]
    assert not raw.duplicated(keys + ["label"]).any()
    ctr = raw[raw.label == "control"].set_index(keys)
    raw = raw.join(ctr[["net"]], on=keys, rsuffix="_base")
    raw["gain"] = raw.net - raw.net_base
    blocks = {}
    for period in ("2025", "2026", "all"):
        tab = (
            raw[(raw.case == "base") & (raw.period == period)]
            .groupby("label")
            .median(numeric_only=True)
        )
        tab["passes"] = qualify(tab)
        if period == "2025":
            pick = prior.choose(tab)
            print("2025 selection", pick, flush=True)
        blocks[period] = tab
    summary = pd.concat(blocks, names=["period", "label"])
    summary.to_csv(OUT / "summary.csv", float_format="%.8f")
    eq = pd.read_csv(OUT / "daily.csv", index_col="day", parse_dates=True)
    assert len(eq) == 488 and eq.shape[1] == 128
    delta = eq.diff()
    delta.iloc[0] = eq.iloc[0] - 10000
    weekly = delta.groupby(eq.index.to_period("W-FRI")).sum()
    n = len(weekly)
    rng = np.random.default_rng(3801)
    start = rng.integers(n, size=(10000, (n + 3) // 4))
    idx = ((start[:, :, None] + np.arange(4)) % n).reshape(len(start), -1)[:, :n]
    weights = np.array([np.bincount(b, minlength=n) for b in idx])
    screen = pd.DataFrame(
        [prior.paired(weekly, weights, label) for label in prior.LABELS]
    ).set_index("label")
    for period, tab in blocks.items():
        screen["net_" + period] = tab.net
        screen["use_" + period] = tab.utilization
        screen["dd_" + period] = tab.drawdown
        screen["pass_" + period] = tab.passes
    stresses = ["base", "slow", "strict", "double"]
    for case in stresses:
        screen[case] = (
            raw[(raw.period == "all") & (raw.case == case)].groupby("label").gain.median()
        )
    screen["passes"] = screen[["pass_" + p for p in blocks]].all(axis=1) & (
        screen[stresses + ["trimmed"]].min(axis=1) > 1e-6
    )
    screen["selection"] = screen.index == pick
    screen.to_csv(OUT / "screen.csv", float_format="%.8f")
    prior.diagnostics(summary, screen)
    quarters = delta.groupby(eq.index.to_period("Q")).sum()
    gains = {}
    for label in prior.LABELS:
        gains[label] = np.median(
            [quarters[f"{label}/{i}"] - quarters[f"control/{i}"] for i in (0, 5, 10, 15)], axis=0
        )
    pd.DataFrame(gains, index=quarters.index).to_csv(OUT / "quarters.csv")
    hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [Path(__file__), OUT / "inputs.json", *sorted(OUT.glob("*.csv"))]
    }
    hashes["037/trades-control.csv"] = SHA
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2))
    print("screen", hashes["screen.csv"], "passes", list(screen.index[screen.passes]))


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    OUT.mkdir(exist_ok=True)
    prior.safety.OUT = OUT
    sys.addaudithook(prior.safety.guard)
    with patch.object(prior, "OUT", OUT), patch.object(prior, "Trial", Trial):
        if "--report" not in sys.argv:
            m = prior.prepare()
            features(m)
            prior.collect(m)
        summarize()


if __name__ == "__main__":
    main()
