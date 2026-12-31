"""037. Offline five-way factorial on the frozen 032 portfolio."""

import hashlib
import itertools
import json
import platform
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import run_032 as study
import weekly_execution_034 as safety

sim, base = study.sim, study.base
OUT = sim.OUT.parent / "ql-cycle-037"
ARMS = ("adaptive", "mix", "followers", "joint")
LABELS = ["control"] + ["".join(c) for n in range(1, 6) for c in itertools.combinations("ABCDE", n)]
PATHS = "71e46f3091755eb9351fc1349898bb11f64b4f590fa01ed5dba6710bb298c0b6"


def reversal(x):
    """Previous 10 closes form the range. Require a break and a return inside."""
    if len(x) != 13 or not np.isfinite(x).all():
        return 0
    low, high = min(x[:10]), max(x[:10])
    if not low <= x[-1] <= high:
        return 0
    return int(bool(min(x[-3:-1]) < low)) - int(bool(max(x[-3:-1]) > high))


def votes(m):
    px, _, dollars, _ = base.ref.weekly.load(base.ref.END)
    ret = px.pct_change(fill_method=None)
    disclosures = base.ref.old.source("011/signals.csv", dtype={"accession": str})
    assert (disclosures.filed < disclosures.signal).all()
    for i, plans in m.weeks.items():
        day = m.dates[i]
        k = px.index.get_loc(pd.Timestamp(day))
        assert k >= 61 and px.index[k - 1] < pd.Timestamp(day)
        p = px.iloc[k - 61 : k]
        d = dollars.iloc[k - 21 : k]
        market = ret.SPY.iloc[k - 60 : k]
        risk = 1 if p.SPY.iloc[-1] > p.SPY.iloc[-20:].mean() else -1
        rel = p.iloc[-1] / p.iloc[-6] - p.SPY.iloc[-1] / p.SPY.iloc[-6]
        sec = m.sectors[m.days[i].year]
        buyers = set(
            disclosures.loc[
                disclosures.signal.between(
                    str(px.index[k - 20].date()), str(px.index[k - 1].date())
                ),
                "ticker",
            ]
        )
        supported = {sec[s] for s in buyers if s in sec}
        names = [t.ticker for t in plans if t.arm == "joint"]
        assert len(names) % 2 == 0
        partner = {s: names[j ^ 1] for j, s in enumerate(names)}
        for t in plans:
            s = t.ticker
            a = 0
            if t.arm != "joint" and s in partner and np.isfinite(rel[partner[s]]):
                a = int(np.sign(rel[partner[s]]))
            series = ret[s].iloc[k - 60 : k]
            beta = series.cov(market) / market.var() if series.count() == 60 else np.nan
            b = risk * int(np.sign(beta - 1)) if np.isfinite(beta) else 0
            c = reversal(p[s].iloc[-13:].to_numpy())
            high = d[s].iloc[-1] > d[s].iloc[:-1].mean()
            support = s in buyers or sec.get(s) in supported
            v = int(high and rel[s] > 0 and support) - int(high and rel[s] < 0)
            yield dict(
                i=i,
                day=day,
                asof=str(p.index[-1].date()),
                arm=t.arm,
                symbol=s,
                partner=partner.get(s, ""),
                beta=beta,
                insider=s in buyers,
                support=support,
                A=a,
                B=b,
                C=c,
                D=v,
            )


def rankings(trades, start, today):
    pnl, used, n = defaultdict(float), defaultdict(float), defaultdict(int)
    for t in reversed(trades):
        if t["exit"] < start:
            break
        arm = t["arm"]
        if t["exit"] < today and arm in ARMS:
            pnl[arm] += t["net"]
            used[arm] += t["amount"]
            n[arm] += 1
    if min(n[a] for a in ARMS) < 8:
        return {}
    rates = {a: pnl[a] / used[a] for a in ARMS}
    lo, hi = min(rates.values()), max(rates.values())
    return {a: int(x == hi) - int(x == lo) for a, x in rates.items()}


def resize(amount, score):
    return base.ex.tick(min(1000, amount * max(0.5, min(1.5, 1 + 0.25 * score))))


class Trial(sim.Replay):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, "control", case, schedule)
        self.overlay = "" if label == "control" else label
        self.adjusted = 0

    def weekly(self):
        self.rank = (
            rankings(self.trades, self.m.dates[max(0, self.i - 40)], self.day)
            if "E" in self.overlay
            else {}
        )
        super().weekly()

    def goal(self, s, target, confirmed, arm, weekly):
        original = super().goal(s, target, confirmed, arm, weekly)
        if not weekly or not self.overlay:
            return original
        row = self.m.v37[self.i, arm, s]
        score = sum(row[flag] for flag in self.overlay if flag != "E") + self.rank.get(arm, 0)
        new = resize(original, score) if score else original
        self.adjusted += int(new != original)
        return new


def prepare():
    m, hashes = sim.old.load()
    m.days = list(m.days)
    sim.prev.prepare(m, hashes)
    sim.prepare(m)
    original = json.loads((sim.OUT / "manifest.json").read_text())
    for key in ["extra", "quotes030", "quotes031", "inputs"]:
        assert json.loads(json.dumps(hashes[key])) == original[key], key
    frame = pd.DataFrame(votes(m))
    assert (frame["asof"] < frame.day).all()
    m.v37 = frame.set_index(["i", "arm", "symbol"]).to_dict("index")
    frame.to_csv(OUT / "signals.csv", index=False)
    print(
        "verified", len(m.dates), len(frame), frame[list("ABCD")].abs().sum().to_dict(), flush=True
    )
    (OUT / "inputs.json").write_text(json.dumps(hashes, indent=2))
    return m


def collect(m):
    saved = pd.read_csv(sim.old.signals.check(sim.OUT / "paths.csv", PATHS))
    saved = saved[saved.label == "control"].set_index(["case", "second", "period"])
    rows, curves = [], {"day": m.dates}
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
        patch.object(base.weights, "signal", lru_cache(maxsize=20000)(base.weights.signal)),
    ):
        for label in LABELS:
            for case in ("base", "slow", "strict", "double"):
                for sec in (0, 5, 10, 15):
                    trial = Trial(m, label, case, [sec] * len(m.dates))
                    d, t, o = trial.run()
                    if case == "base":
                        curves[f"{label}/{sec}"] = d.equity.to_numpy()
                        if sec == 0:
                            t.to_csv(OUT / f"trades-{label}.csv", index=False)
                            o.to_csv(OUT / f"orders-{label}.csv", index=False)
                    for year in ["2025", "2026", "all"]:
                        metrics = base.metrics(d, t, o, year)
                        if label == "control":
                            expected = saved.loc[(case, sec, year)]
                            for k, v in metrics.items():
                                if k != "period":
                                    assert abs(expected[k] - v) < 1e-5, (
                                        case,
                                        sec,
                                        year,
                                        k,
                                        expected[k],
                                        v,
                                    )
                        rows.append(
                            dict(
                                label=label,
                                case=case,
                                second=sec,
                                resized=trial.adjusted,
                                **metrics,
                            )
                        )
            print("completed", label, flush=True)
            pd.DataFrame(rows).to_csv(OUT / "paths.csv", index=False)
            pd.DataFrame(curves).to_csv(OUT / "daily.csv", index=False)


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    OUT.mkdir(exist_ok=True)
    safety.OUT = OUT
    sys.addaudithook(safety.guard)
    if "--report" not in sys.argv:
        collect(prepare())
    summarize()


def choose(training):
    eligible = training[training.passes].sort_values("net", ascending=False, kind="stable")
    return eligible.index[0] if len(eligible) else "control"


def paired(weekly, weights, label):
    gap = np.column_stack([weekly[f"{label}/{i}"] - weekly[f"control/{i}"] for i in (0, 5, 10, 15)])
    samples = np.median(weights @ gap, axis=1)
    low, high, adjusted = np.quantile(samples, [0.025, 0.975, 0.05 / 31])
    return dict(
        label=label,
        low=low,
        high=high,
        adjusted=adjusted,
        trimmed=np.median(gap.sum(axis=0) - gap.max(axis=0)),
        wins=int((gap.sum(axis=0) > 0).sum()),
    )


def diagnostics(summary, screen):
    """Keep the original grid intact when checking each idea's incremental contribution."""
    data = summary.loc["all"]
    lines = [
        "## Full grid",
        "",
        "Phase medians in USD, rounded to dollars. DD is maximum closing drawdown. "
        "Entries count filled purchases. Active counts sessions with exposure or new entries. "
        "Use is the mean daily snapshot. Annual medians need not sum to the pooled median.",
        "",
        "| Rules | 2025 net | DD | 2026 net | DD | Pooled net | DD | Use | Entries | Active | Costs | Screen |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for label in LABELS:
        r, t = screen.loc[label], data.loc[label]
        verdict = "Reference" if label == "control" else "Pass" if r.passes else "Fail"
        lines.append(
            f"| {label} | {r.net_2025:.0f} | {r.dd_2025:.0f} | {r.net_2026:.0f} | {r.dd_2026:.0f} "
            f"| {r.net_all:.0f} | {r.dd_all:.0f} | {t.utilization:.1f}% | {t.buys:g} | {t.active:g} | {t.costs:.0f} | {verdict} |"
        )
    lines.extend(
        [
            "",
            "## Contribution across combinations",
            "",
            "For each letter, compare all 16 matched pairs with and without that rule. "
            "Show the median change in net, the number of positive comparisons and the median change in drawdown. "
            "These overlapping comparisons are descriptive.",
            "",
            "| Rule | 2025 gain | Wins | 2026 gain | Wins | Pooled gain | Wins | Pooled DD change |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for flag in "ABCDE":
        changes = pd.DataFrame(
            [
                screen.loc[label, ["net_2025", "net_2026", "net_all", "dd_all"]].astype(float)
                - screen.loc[
                    label.replace(flag, "") or "control",
                    ["net_2025", "net_2026", "net_all", "dd_all"],
                ].astype(float)
                for label in LABELS
                if flag in label
            ]
        )
        assert len(changes) == 16
        row = f"| {flag} |"
        for col in ("net_2025", "net_2026", "net_all"):
            row += f" {changes[col].median():+.2f} | {(changes[col] > 0).sum()} |"
        lines.append(row + f" {changes.dd_all.median():+.2f} |")
    (OUT / "tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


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
        tab["passes"] = (tab.net > tab.loc["control", "net"] + 1e-6) & (
            tab.drawdown <= 1.10 * tab.loc["control", "drawdown"]
        )
        if period == "2025":
            pick = choose(tab)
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
    rng = np.random.default_rng(3701)
    start = rng.integers(n, size=(10000, (n + 3) // 4))
    idx = ((start[:, :, None] + np.arange(4)) % n).reshape(len(start), -1)[:, :n]
    weights = np.array([np.bincount(b, minlength=n) for b in idx])
    screen = pd.DataFrame([paired(weekly, weights, label) for label in LABELS]).set_index("label")
    for period, tab in blocks.items():
        screen["net_" + period] = tab.net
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
    diagnostics(summary, screen)
    quarters = delta.groupby(eq.index.to_period("Q")).sum()
    gains = {}
    for label in LABELS:
        gains[label] = np.median(
            [quarters[f"{label}/{i}"] - quarters[f"control/{i}"] for i in (0, 5, 10, 15)], axis=0
        )
    pd.DataFrame(gains, index=quarters.index).to_csv(OUT / "quarters.csv")
    hashes = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in [Path(__file__), OUT / "inputs.json", *sorted(OUT.glob("*.csv"))]
    }
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2))
    print("screen", hashes["screen.csv"], "passes", list(screen.index[screen.passes]))


if __name__ == "__main__":
    main()
