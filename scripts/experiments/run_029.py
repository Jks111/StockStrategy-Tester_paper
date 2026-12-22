"""029. Offline portfolio paths, timing schedules, trading records and controls."""

import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from unittest.mock import patch

import allocation_029 as sim
import pandas as pd

base, old, prior, OUT = sim.base, sim.old, sim.previous, sim.OUT
PATHS = "72f4a3ee2d32a3f4db7c86ef0eba9d47eac9bf5317d1016f7b326d853a19e30f"
JITTER = "1ba47803ecc439298dd5878e2a942520c90ab9bbdf8b5119c5d1408a6d441b2c"


def verify(paths, jitter):
    aliases = {
        "CD": "control",
        "control": "original",
        "C": "equal",
        "legacy": "older",
        "AC": "ac",
        "ACD": "acd",
        "BCD": "bcd",
    }
    for data, name, digest, keys in [
        (paths, "paths", PATHS, ["case", "second", "label", "period"]),
        (jitter, "jitter", JITTER, ["trial", "label", "period"]),
    ]:
        ref = pd.read_csv(old.signals.check(prior.OUT / (name + ".csv"), digest))
        ref = ref[ref.label.isin(aliases)].copy()
        ref["label"] = ref.label.map(aliases)
        subset = data[data.label.isin(aliases.values())]
        pd.testing.assert_frame_equal(
            subset.set_index(keys).sort_index(),
            ref.set_index(keys).sort_index(),
            check_like=True,
            check_dtype=False,
            rtol=0,
            atol=1e-6,
        )


def evaluate(m, label, case, schedule):
    if label in sim.PRIOR:
        records, d, t, o, _ = prior.evaluate(m, sim.PRIOR[label], case, schedule)
        return records, d, t, o, []
    replay = sim.Replay(m, label, case, schedule)
    d, t, o = replay.run()
    records = [base.metrics(d, t, o, y) for y in ("2025", "2026", "all")]
    ledger = []
    events = {(r.entry, r.symbol): r for r in t.itertuples() if r.arm == "rotation"}
    assert len(events) == len(replay.events_log)
    for day, s, group, rule, retry, boost in replay.events_log:
        r = events[day, s]
        ledger.append(
            dict(
                day=day,
                symbol=s,
                scheduled=bool(group),
                rule=rule,
                retry=retry,
                boost=boost,
                amount=r.amount,
                net=r.net,
            )
        )
    return records, d, t, o, ledger


def save(name, frame, hashes):
    raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode()
    old.signals.events.store(OUT / (name + ".csv"), raw)
    hashes["results"][name] = hashlib.sha256(raw).hexdigest()


def run():
    OUT.mkdir(exist_ok=True)
    m, hashes = old.load()
    # The replay uses integer date access for sector years.
    m.days = list(m.days)
    hashes.update(
        results={},
        features=old.FEATURES,
        training=sim.TRAIN,
        control_paths=PATHS,
        control_random=JITTER,
        seed=27028,
    )
    m.predictions = {}
    m.lookup28 = prior.sim.finder(m)
    models = sim.prepare(m)
    save("models", models, hashes)
    periods = pd.to_datetime(m.dates).to_period("W-FRI").end_time.strftime("%Y-%m-%d")
    paths, jitter, weeks, events = [], [], [], []
    logs = defaultdict(list)
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
        patch.object(base.weights, "signal", lru_cache(maxsize=20000)(base.weights.signal)),
    ):
        for case, sec, schedule in prior.schedules(len(m.dates)):
            for label in sim.LABELS:
                rows, d, t, o, ledger = evaluate(
                    m, label, "base" if case == "random" else case, schedule
                )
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
            print(case, sec, (len(paths) + len(jitter)) // 3, flush=True)
    paths, jitter = pd.DataFrame(paths), pd.DataFrame(jitter)
    for name, frames in logs.items():
        save(name, pd.concat(frames), hashes)
    for name, frame in dict(
        paths=paths, weeks=pd.DataFrame(weeks), jitter=jitter, events=pd.DataFrame(events)
    ).items():
        save(name, frame, hashes)
    verify(paths, jitter)
    m.lookup28 = prior.sim.finder(m).__wrapped__
    m.lookup29 = sim.finder(m).__wrapped__
    repeats = []
    for label in sim.LABELS:
        rows, *_ = evaluate(m, label, "base", [10] * len(m.dates))
        repeats.extend(dict(label=label, **row) for row in rows)
    expected = paths[(paths.case == "base") & (paths.second == 10)].drop(columns=["case", "second"])
    pd.testing.assert_frame_equal(
        pd.DataFrame(repeats), expected.reset_index(drop=True), check_exact=True
    )
    save("repeats", pd.DataFrame(repeats), hashes)
    old.signals.events.store(OUT / "manifest.json", json.dumps(hashes, indent=2).encode())
    print("All controls and second 10 verified", hashes["results"], flush=True)


if __name__ == "__main__":
    run()
