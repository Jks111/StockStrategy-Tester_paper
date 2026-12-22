"""029. Post-score attribution for D, excluded from model selection."""

from functools import lru_cache
from unittest.mock import patch

import pandas as pd
import run_029 as run

sim, base, OUT = run.sim, run.base, run.OUT
MODES = ("control", "D", "boost_only", "limits_only", "old_ceiling")
budget, target, maximum = sim.budget, sim.target, base.maximum


def fixed_groups(flags, environment, recent, weekly):
    caps, winner = budget(flags, environment, recent, weekly)
    if winner is not None:
        caps[winner] -= 1000
    return caps, winner


def fixed_size(label, group, env, multiplier, winner):
    return target(label, group, env, multiplier, None)


def fixed_ceiling(arm, symbol, sector, goal, lots, cash, event_cap=3000):
    return maximum(arm, symbol, sector, goal, lots, cash, 3000)


def replay(m, mode, case, schedule):
    with (
        patch.object(sim, "budget", fixed_groups if mode == "boost_only" else budget),
        patch.object(sim, "target", fixed_size if mode == "limits_only" else target),
        patch.object(base, "maximum", fixed_ceiling if mode == "old_ceiling" else maximum),
    ):
        label = "control" if mode == "control" else "D"
        return run.evaluate(m, label, case, schedule)[0]


def verify(rows):
    for name, key in [("paths", "second"), ("jitter", "trial")]:
        ref = pd.read_csv(OUT / (name + ".csv"))
        if name == "jitter":
            ref["case"] = "random"
            ref = ref.rename(columns={key: "second"})
        block = rows[rows.case.isin(ref.case.unique())]
        keys = ["label", "case", "second", "period"]

        def controls(df):
            return df[df.label.isin(["control", "D"])].set_index(keys).sort_index()

        pd.testing.assert_frame_equal(
            controls(block), controls(ref), check_like=True, check_dtype=False, rtol=0, atol=1e-6
        )


def main():
    m, _ = run.old.load()
    m.days = list(m.days)
    sim.prepare(m)
    rows = []
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
        patch.object(base.weights, "signal", lru_cache(maxsize=20000)(base.weights.signal)),
    ):
        for case, sec, schedule in run.prior.schedules(len(m.dates)):
            for mode in MODES:
                metrics = replay(m, mode, "base" if case == "random" else case, schedule)
                rows.extend(dict(label=mode, case=case, second=sec, **r) for r in metrics)
    paths = pd.DataFrame(rows)
    verify(paths)
    hashes = {"results": {}}
    run.save("diagnostic", paths, hashes)
    print(hashes)
    print(
        paths[paths.case == "base"]
        .groupby(["label", "period"])[["net", "drawdown", "utilization"]]
        .median()
        .round(3)
        .to_string()
    )


if __name__ == "__main__":
    main()
