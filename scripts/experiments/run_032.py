"""032. Matched historical schedules and frozen controls. No broker connections."""

import pandas as pd
import risk_032 as sim
import run_031 as study

prior, base, OUT = study.prior, study.base, sim.OUT
PATHS = "21ca881310b3d7787f46e8a5ff740457c1c8e29729a21e79c43da6852a5619c0"
JITTER = "e73a9cd7311019184404616b725171a8ac7acee2345b45b3425a3ab776aece96"


def verify(paths, jitter):
    aliases = {"GC": "control", "control": "original", "GBC": "flexible"}
    for rows, name, digest, keys in [
        (paths, "paths", PATHS, ["case", "second", "label", "period"]),
        (jitter, "jitter", JITTER, ["trial", "label", "period"]),
    ]:
        ref = pd.read_csv(sim.old.signals.check(sim.prev.OUT / (name + ".csv"), digest))
        ref = ref[ref.label.isin(aliases)].copy()
        ref["label"] = ref.label.map(aliases)
        data = rows[rows.label.isin(aliases.values())]
        pd.testing.assert_frame_equal(
            data.set_index(keys).sort_index(),
            ref.set_index(keys).sort_index(),
            check_like=True,
            check_dtype=False,
            rtol=0,
            atol=1e-6,
        )


def evaluate(m, label, case, schedule):
    if label in ("original", "flexible"):
        replay = sim.prev.Replay(m, "GBC" if label == "flexible" else "control", case, schedule)
    else:
        replay = sim.Replay(m, label, case, schedule)
    d, t, o = replay.run()
    records = [base.metrics(d, t, o, y) for y in ("2025", "2026", "all")]
    ledger = []
    for arm, group in t.groupby("arm"):
        ledger.append(
            dict(
                arm=arm,
                net=group.net.sum(),
                buys=len(group),
                cost=group.cost.sum(),
                amount=group.amount.sum(),
            )
        )
    return records, d, t, o, ledger


def run():
    OUT.mkdir(exist_ok=True)
    m, hashes = sim.old.load()
    m.days = list(m.days)
    hashes.update(
        results={},
        features=sim.old.FEATURES,
        training=sim.prev.prev.prev.TRAIN,
        control_paths=PATHS,
        control_random=JITTER,
        seed=27028,
    )
    scores = sim.prev.prepare(m, hashes)
    prior.save("confidence", scores, hashes, OUT)
    assert (
        hashes["results"]["confidence"]
        == "fd1de5ebaed16016176adb14a4af5fd7879545e943bc82903303781a5170ca7e"
    )
    prior.save("risk", sim.prepare(m), hashes, OUT)
    prior.collect(m, hashes, sim.LABELS, OUT, evaluate, verify)


if __name__ == "__main__":
    run()
