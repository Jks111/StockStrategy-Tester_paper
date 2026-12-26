"""030. Offline portfolio paths, timing schedules, trading records and controls."""

import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from unittest.mock import patch

import capital_030 as sim
import numpy as np
import pandas as pd

base, old, prior, OUT = sim.base, sim.old, sim.prev.previous, sim.OUT
REFERENCE = "9dfb4fea343d6d75a4b4d1f99c2f2a2d413a9374d7100c13aed4d0801b17d4e9"


def verify(paths, jitter):
    aliases = {"old_ceiling": "control", "control": "cd", "D": "uncapped"}
    rows = pd.concat([paths, jitter.rename(columns={"trial": "second"}).assign(case="random")])
    ref = pd.read_csv(old.signals.check(sim.prev.OUT / "diagnostic.csv", REFERENCE))
    ref = ref[ref.label.isin(aliases)].copy()
    ref["label"] = ref.label.map(aliases)
    data = rows[rows.label.isin(aliases.values())]
    keys = ["label", "case", "second", "period"]
    pd.testing.assert_frame_equal(
        data.set_index(keys).sort_index(),
        ref.set_index(keys).sort_index(),
        check_like=True,
        check_dtype=False,
        rtol=0,
        atol=1e-6,
    )


def exposure(m, d, t, o):
    # Start with previous close holdings. Integrate changes to cost basis over each session.
    # Weekly entries are timed from the open. Other fills refer to their one-minute window.
    filled = o[o.status == "filled"]
    seconds = (
        np.where(filled.arm.isin(base.WEEK) & filled.deadline.eq(300), 0, filled.deadline - 60)
        + filled.fill
    )
    entries = (filled.amount * seconds).groupby(filled.day).sum()
    exits = (t.amount * (60 * t.exit_min + t.second.fillna(60))).groupby(t.exit).sum()
    elapsed = exits.reindex(d.index, fill_value=0) - entries.reindex(d.index, fill_value=0)
    length = np.asarray(m.minutes) * 60
    dollars = d.overnight + elapsed / length
    assert dollars.between(-1e-5, 8700.00001).all()
    return {
        period: float(np.average(dollars[mask], weights=length[mask]) / 100)
        for period in ("2025", "2026", "all")
        for mask in [d.index.str.startswith("" if period == "all" else period)]
    }


def evaluate(m, label, case, schedule):
    if label in ("cd", "uncapped"):
        replay = sim.prev.Replay(m, "control" if label == "cd" else "D", case, schedule)
    else:
        replay = sim.Replay(m, label, case, schedule)
    d, t, o = replay.run()
    records = [base.metrics(d, t, o, y) for y in ("2025", "2026", "all")]
    ledger = []
    events = {(r.entry, r.symbol): r for r in t.itertuples() if r.arm == "rotation"}
    assert len(events) == len(replay.events_log)
    for day, s, group, rule, mode, boost in replay.events_log:
        r = events[day, s]
        ledger.append(
            dict(
                day=day,
                symbol=s,
                group=group,
                rule=rule,
                mode=mode,
                boost=boost,
                amount=r.amount,
                net=r.net,
            )
        )
    return records, d, t, o, ledger


def save(name, frame, hashes, folder=OUT):
    raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode()
    old.signals.events.store(folder / (name + ".csv"), raw)
    hashes["results"][name] = hashlib.sha256(raw).hexdigest()


def run():
    OUT.mkdir(exist_ok=True)
    m, hashes = old.load()
    # The replay uses integer date access for sector years.
    m.days = list(m.days)
    hashes.update(
        results={}, features=old.FEATURES, training=sim.prev.TRAIN, control=REFERENCE, seed=27028
    )
    sim.prev.prepare(m)
    scores = sim.prepare(m, hashes)
    save("history", scores, hashes)
    collect(m, hashes, sim.LABELS, OUT, evaluate, verify)


def collect(m, hashes, labels, folder, evaluate, verify):
    """Run the same paired schedules and replay checks for related offline studies."""
    periods = pd.to_datetime(m.dates).to_period("W-FRI").end_time.strftime("%Y-%m-%d")
    paths, jitter, weeks, events = [], [], [], []
    weighted = []
    logs = defaultdict(list)
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
        patch.object(base.weights, "signal", lru_cache(maxsize=20000)(base.weights.signal)),
    ):
        for case, sec, schedule in prior.schedules(len(m.dates)):
            for label in labels:
                rows, d, t, o, ledger = evaluate(
                    m, label, "base" if case == "random" else case, schedule
                )
                key = dict(label=label, case=case, second=sec)
                if case == "base":
                    weighted.extend(
                        dict(**key, period=p, time_use=v) for p, v in exposure(m, d, t, o).items()
                    )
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
        save(name, pd.concat(frames), hashes, folder)
    for name, frame in dict(
        paths=paths,
        weeks=pd.DataFrame(weeks),
        jitter=jitter,
        weighted=pd.DataFrame(weighted),
        events=pd.DataFrame(events),
    ).items():
        save(name, frame, hashes, folder)
    verify(paths, jitter)
    m.lookup29 = sim.prev.finder(m).__wrapped__
    repeats = []
    for label in labels:
        rows, *_ = evaluate(m, label, "base", [10] * len(m.dates))
        repeats.extend(dict(label=label, **row) for row in rows)
    expected = paths[(paths.case == "base") & (paths.second == 10)].drop(columns=["case", "second"])
    pd.testing.assert_frame_equal(
        pd.DataFrame(repeats), expected.reset_index(drop=True), check_exact=True
    )
    save("repeats", pd.DataFrame(repeats), hashes, folder)
    old.signals.events.store(folder / "manifest.json", json.dumps(hashes, indent=2).encode())
    print("All controls and second 10 verified", hashes["results"], flush=True)


if __name__ == "__main__":
    run()
