"""031. Offline paths on the same historical market, schedules and accounts as 030."""

import pandas as pd
import scaling_031 as sim

prior, base, OUT = sim.prior, sim.base, sim.OUT
PATHS = "be2c4aa343347d9e2c83099ed92674e9591ac42a25b3a977fb9f5533421c84ec"
JITTER = "18bda0c45d6c378f3eeb4fcf8871a250fd220365cb62c6b76b0d9773f9e31006"


def verify(paths, jitter):
    aliases = {"control": "control", "D": "previous"}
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
    if label == "previous":
        replay = sim.prev.Replay(m, "D", case, schedule)
    else:
        replay = sim.Replay(m, label, case, schedule)
    d, t, o = replay.run()
    records = [base.metrics(d, t, o, y) for y in ("2025", "2026", "all")]
    adds = {
        (r["day"], r["symbol"], r["arm"], r["quantity"])
        for r in replay.orders
        if r.get("mode30") == "progressive" and r["status"] == "filled"
    }
    reserve = {(day, s) for day, s, g, *_ in replay.events_log if g == 2}
    ledger = []
    for r in replay.trades:
        key = r["entry"], r["symbol"], r["arm"], r["quantity"]
        if key in adds:
            mode = "progressive"
            adds.remove(key)
        elif r["arm"] == "rotation" and (r["entry"], r["symbol"]) in reserve:
            mode = "reserve"
        else:
            continue
        ledger.append(
            dict(
                day=r["entry"],
                symbol=r["symbol"],
                mode=mode,
                net=r["net"],
                amount=r["amount"],
                cost=r["cost"],
            )
        )
    assert not adds
    return records, d, t, o, ledger


def run():
    m, hashes = sim.old.load()
    m.days = list(m.days)
    hashes.update(
        results={},
        features=sim.old.FEATURES,
        training=sim.prev.prev.TRAIN,
        control_paths=PATHS,
        control_random=JITTER,
        seed=27028,
    )
    scores = sim.prepare(m, hashes)
    prior.save("confidence", scores, hashes, OUT)
    prior.collect(m, hashes, sim.LABELS, OUT, evaluate, verify)


if __name__ == "__main__":
    run()
