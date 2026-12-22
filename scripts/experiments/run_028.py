"""Run study 028 offline. All portfolios use the same 027 schedules and inputs."""

import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from unittest.mock import patch

import fallback_028 as sim
import numpy as np
import pandas as pd
import quality_028 as quality

base, old, OUT = sim.base, sim.old, quality.OUT
PATHS = "dbbf1eed76cd520f74a09cff54bfe8e30ad1ccdd3b712d29c41edb938069a3f8"
JITTER = "d0939ced9b5f14ea05446bcd42547af6420fdec69519d658b15e2b463fd0119a"


def schedules(n):
    for case, starts in old.CASES.items():
        for sec in starts:
            yield case, sec, [sec] * n
    rng = np.random.default_rng(27028)
    for k in range(10):
        yield "random", k, rng.integers(20, size=n).tolist()


def canonical(flags, case, sec):
    # B does nothing on early fixed starts. When late, B takes precedence over A.
    if case == "random" or "B" not in flags:
        return flags
    return flags.replace("B" if sec < 10 else "A", "")


class Comparison(old.Replay):
    def allocate(self):
        self.start = self.schedule[self.i]
        super().allocate()


def evaluate(m, label, case, schedule):
    if label in ("legacy", "calendar", "flat"):
        replay = Comparison(m, label, case, 0)
        replay.schedule = schedule
    else:
        replay = sim.Replay(m, label, case, schedule)
    d, t, o = replay.run()
    metrics = [base.metrics(d, t, o, y) for y in ("2025", "2026", "all")]
    ledger = []
    if isinstance(replay, sim.Replay):
        events = {(r.entry, r.symbol): r for r in t.itertuples() if r.arm == "rotation"}
        assert len(events) == len(replay.events_log)
        for day, s, scheduled, mode in replay.events_log:
            r = events[day, s]
            ledger.append(
                dict(day=day, symbol=s, scheduled=scheduled, mode=mode, amount=r.amount, net=r.net)
            )
    return metrics, d, t, o, ledger


def verify(paths, jitter):
    for data, name, digest, keys in [
        (paths, "paths", PATHS, ["case", "second", "label", "period"]),
        (jitter, "jitter", JITTER, ["trial", "label", "period"]),
    ]:
        ref = pd.read_csv(old.signals.check(old.OUT / (name + ".csv"), digest))
        if name == "jitter":
            ref = ref[ref.trial >= 0]

        def controls(rows):
            return rows[rows.label.isin(old.CONTROLS)].set_index(keys).sort_index()

        pd.testing.assert_frame_equal(
            controls(data), controls(ref), check_dtype=False, check_like=True, rtol=0, atol=1e-6
        )


def save(name, frame, hashes):
    raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode()
    old.signals.events.store(OUT / (name + ".csv"), raw)
    hashes["results"][name] = hashlib.sha256(raw).hexdigest()


def run():
    OUT.mkdir(exist_ok=True)
    m, hashes = old.load()
    hashes["results"] = {}
    hashes["features"] = old.FEATURES
    hashes["control_paths"] = PATHS
    hashes["control_random"] = JITTER
    for name, frame in quality.prepare(m).items():
        save(name, frame, hashes)
    m.lookup28 = sim.finder(m)
    periods = pd.to_datetime(m.dates).to_period("W-FRI").end_time.strftime("%Y-%m-%d")
    paths, jitter, weeks, events = [], [], [], []
    logs = defaultdict(list)
    runs = 0
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
        patch.object(base.weights, "signal", lru_cache(maxsize=20000)(base.weights.signal)),
    ):
        for case, sec, schedule in schedules(len(m.dates)):
            cache = {}
            for label in old.LABELS:
                flags = canonical("" if label == "control" else label, case, sec)
                if flags not in cache:
                    cache[flags] = evaluate(
                        m, flags, "base" if case == "random" else case, schedule
                    )
                    runs += 1
                rows, d, t, o, ledger = cache[flags]
                key = dict(label=label, case=case, second=sec)
                if case == "random":
                    jitter.extend(dict(label=label, trial=sec, **r) for r in rows)
                else:
                    paths.extend(dict(**key, **r) for r in rows)
                if case in ("random", "base"):
                    events.extend(dict(**key, **r) for r in ledger)
                if case == "base":
                    steps = d.equity - d.equity.shift(fill_value=10000)
                    weeks.append(dict(**key, **steps.groupby(periods).sum().to_dict()))
                    if sec == 0:
                        for name, f in [("daily", d.reset_index()), ("trades", t), ("orders", o)]:
                            logs[name].append(f.assign(label=label))
            print(case, sec, runs, flush=True)
    paths, jitter = pd.DataFrame(paths), pd.DataFrame(jitter)
    verify(paths, jitter)
    # Repeat the complete fixed second 10 without quote-fill or decision caches.
    m.lookup28 = sim.finder(m).__wrapped__
    repeats = []
    for label in old.LABELS:
        rows, *_ = evaluate(m, "" if label == "control" else label, "base", [10] * len(m.dates))
        repeats.extend(dict(label=label, trial=-1, **row) for row in rows)
    expected = paths[(paths.case == "base") & (paths.second == 10)].drop(columns=["case", "second"])
    pd.testing.assert_frame_equal(
        pd.DataFrame(repeats).drop(columns="trial"),
        expected.reset_index(drop=True),
        check_exact=True,
    )
    for name, frames in logs.items():
        save(name, pd.concat(frames), hashes)
    for name, frame in dict(
        paths=paths,
        weeks=pd.DataFrame(weeks),
        jitter=jitter,
        events=pd.DataFrame(events),
        repeats=pd.DataFrame(repeats),
    ).items():
        save(name, frame, hashes)
    hashes.update(runs=runs, replications=len(old.LABELS), seed=27028)
    old.signals.events.store(OUT / "manifest.json", json.dumps(hashes, indent=2).encode())
    print("All controls and second 10 verified", hashes["results"], flush=True)


if __name__ == "__main__":
    run()
