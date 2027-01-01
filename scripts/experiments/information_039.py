"""039. Replay earnings, linked names, index flows, options fear and disagreement."""

import hashlib
import json
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import cooperation_038 as study
import information_inputs_039 as inputs
import numpy as np
import pandas as pd

prior = study.prior
OUT = inputs.OUT / "verified"
DIAGNOSTICS = ("linked", "peers", "opposite")


def fear(row):
    return row is not None and row.puts > row.calls > 0 and row.short_iv > row.vix > 0


def disagreement(first, second):
    # First is the stronger normalized two-session pullback. Second must win on trend.
    return np.isfinite([first, second]).all() and second > first


def early_forecast(row):
    # A same-morning forecast can already reflect an early press release.
    clock = pd.Timestamp(row.forecast_time).tz_convert("America/New_York")
    cutoff = pd.Timestamp(row.date, tz="America/New_York") + pd.Timedelta(hours=4)
    return row.timing == "time-after-hours" or clock < cutoff


def prepare(m):
    frame = pd.read_csv(inputs.OUT / "picks.csv")
    if "--wait" in sys.argv:
        pending = [inputs.CACHE / f"{d}-{side}.json.gz" for d, side, _, _ in inputs.jobs(frame)]
        pending.append(inputs.OUT / "fear.csv")
        for _ in range(120):
            if all(p.exists() for p in pending):
                break
            time.sleep(5)
    digest, counts = prior.base.prior.load_books(m, frame, inputs.CACHE, inputs.jobs)
    assert digest == "0e5f48c89406994ee56fb24f0ce13f91c7075a6a143848707f08d2528d9eb652"
    hashes = json.loads((OUT / "inputs.json").read_text())
    hashes["quote_windows_039"] = digest
    hashes["updates_039"] = counts
    hashes["options_039"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((inputs.OUT / "options").glob("*"))
    }
    hashes["calendar_tip"] = inputs.cal.TIP
    expected = {
        "verification": "7158f3f2d467b17319c2fd6090a302149de0d58c9184f2c6bdb928081c1e3613",
        "earnings": "35b30a5bf35a33f1883892c6e8ec323f14d2add7639737472cb4c1c6cb2e2bd4",
        "picks": "e55a63bf65f12aae75ef2c8bd4c3f69fa580c5432a4426c782673e36fef1f5e3",
        "fear": "d1dbbf427145582c8dd65c2bb7da66c0520744fc51157214d305672d3f226f1c",
    }
    for name, value in expected.items():
        assert hashlib.sha256((inputs.OUT / f"{name}.csv").read_bytes()).hexdigest() == value
    hashes["sources_039"] = expected
    (OUT / "inputs.json").write_text(json.dumps(hashes, indent=2))
    index = {day: i for i, day in enumerate(m.dates)}
    m.signals39 = defaultdict(dict)
    late = {
        (r.day, r.symbol)
        for r in pd.read_csv(inputs.OUT / "earnings.csv").itertuples()
        if not early_forecast(r)
    }
    verified = {
        (r.day, r.rule, r.source)
        for r in pd.read_csv(inputs.OUT / "verification.csv").itertuples()
        if r.confirmed
    }
    for r in frame.itertuples():
        if r.rule in "AB" and (
            (r.day, r.source) in late or (r.day, r.rule, r.source) not in verified
        ):
            continue
        m.signals39[index[r.day]][r.rule] = (r, index[r.exit])
    px, _, _, _ = prior.base.ref.weekly.load(prior.base.ref.END)
    trend = px.pct_change(40, fill_method=None).shift(3)
    options = {r.date: r for r in pd.read_csv(inputs.OUT / "fear.csv").itertuples()}
    coverage = 0
    records = []
    for i, day in enumerate(m.dates):
        when = m.days[i]
        yesterday = str(px.index[px.index.get_loc(when) - 1].date())
        assert yesterday < day
        row = options.get(yesterday)
        coverage += int(
            row is not None and np.isfinite([row.puts, row.calls, row.vix, row.short_iv]).all()
        )
        choices = m.reserve30[i]
        signals = m.signals39[i]
        if choices and fear(row):
            r, j, _ = choices[0]
            signals["D"] = r._replace(rule="D"), j
        if len(choices) >= 2:
            (a, j, _), (b, k, _) = choices[:2]
            if disagreement(trend.at[when, a.symbol], trend.at[when, b.symbol]):
                assert j == k
                signals["E"] = b._replace(rule="E"), k
                signals["opposite"] = a._replace(rule="opposite"), j
        for flag, (r, j) in signals.items():
            records.append(
                dict(
                    day=day,
                    prior=yesterday,
                    rule=flag,
                    symbol=r.symbol,
                    exit=m.dates[j],
                    kind=getattr(r, "kind", "reserve"),
                    opening=(day, r.symbol) in m.raw_open,
                )
            )
    table = pd.DataFrame(records)
    table.to_csv(OUT / "decisions.csv", index=False)
    print(
        "option coverage",
        coverage,
        "nominations",
        table.groupby("rule").size().to_dict(),
        flush=True,
    )


def selected(label, signals):
    if label in ("linked", "peers"):
        if "B" in signals and (signals["B"][0].kind == "peer") == (label == "peers"):
            return [signals["B"]]
        return []
    if label == "opposite":
        return [signals[label]] if label in signals else []
    return [signals[f] for f in "ABCDE" if f in label and f in signals]


class Trial(prior.Trial):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, "control", case, schedule)
        self.variant = label

    def event_goal(self, s, g, initial):
        return 600 if g == 2 else super().event_goal(s, g, initial)

    def allocate(self):
        super().allocate()
        proposals = selected(self.variant, self.m.signals39[self.i])
        if not proposals:
            return
        self.context()
        extra = 6500 - sum(t.amount for t in self.shadow)
        if extra < 150:
            return
        self.start = self.schedule[self.i]
        self.event_cap = 7500
        self.caps = [0, 0, self.used[2] + extra]
        for r, j in proposals:
            if self.caps[2] - self.used[2] < 150:
                break
            s = r.symbol
            if (
                s in self.blocked
                or self.sector(s) == "other"
                or not np.isfinite(self.m.opens[s][self.i])
            ):
                self.log("rotation", s, "blocked", rule=r.rule, mode30="reserve")
                continue
            self.later(r, j, 2, "reserve")
            self.orders[-1].update(rule=r.rule, kind=getattr(r, "kind", "reserve"))


def diagnostic(m):
    records = []
    for label in DIAGNOSTICS:
        for second in (0, 5, 10, 15):
            trial = Trial(m, label, "base", [second] * len(m.days))
            d, t, o = trial.run()
            for year in ("2025", "2026", "all"):
                records.append(
                    dict(label=label, second=second, **prior.base.metrics(d, t, o, year))
                )
            if second == 0:
                o.to_csv(OUT / f"orders-{label}.csv", index=False)
                t.to_csv(OUT / f"trades-{label}.csv", index=False)
    tab = pd.DataFrame(records)
    tab.to_csv(OUT / "diagnostics.csv", index=False)
    assert tab.fallback.max() == 0


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    OUT.mkdir(exist_ok=True)
    prior.safety.OUT = OUT
    sys.addaudithook(prior.safety.guard)
    with (
        patch.object(prior, "OUT", OUT),
        patch.object(prior, "Trial", Trial),
        patch.object(study, "OUT", OUT),
    ):
        if "--report" not in sys.argv:
            m = prior.prepare()
            prepare(m)
            prior.collect(m)
            diagnostic(m)
        study.summarize()
        # The shared scorer writes its own script and training reference to the manifest.
        # This study uses its scoring logic only, with no reference-fill training.
        path = OUT / "manifest.json"
        hashes = json.loads(path.read_text())
        hashes.pop("037/trades-control.csv", None)
        for script in (Path(__file__), Path(inputs.__file__)):
            hashes[script.name] = hashlib.sha256(script.read_bytes()).hexdigest()
        path.write_text(json.dumps(hashes, indent=2))


if __name__ == "__main__":
    main()
