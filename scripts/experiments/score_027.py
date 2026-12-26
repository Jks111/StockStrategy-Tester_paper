"""027 paired timing, execution stress and family-wise weekly uncertainty checks."""

import json

import numpy as np
import pandas as pd
import timing_027 as sim

OUT = sim.OUT


def resampling_weights(n):
    rng = np.random.default_rng(27027)
    start = rng.integers(n, size=(5000, (n + 3) // 4, 1))
    indexes = ((start + np.arange(4)) % n).reshape(5000, -1)[:, :n]
    return np.array([np.bincount(row, minlength=n) for row in indexes])


def qualifies(row, control):
    return bool(
        row["net"] > control["net"]
        and row["use"] > control["use"]
        and row["sd"] <= 0.8 * control["sd"]
        and row["dd"] <= 1.1 * control["dd"]
        and row["wins"] >= 15
    )


def score(paths, weeks, labels=sim.LABELS, variants=sim.VARIANTS):
    assert not paths.duplicated(["label", "case", "period", "second"]).any()
    assert len(paths) == len(labels) * sum(map(len, sim.CASES.values())) * 3
    normal = paths[paths.case == "base"].set_index(["label", "period"]).sort_index()
    weekly = weeks.drop(columns="case").set_index(["label", "second"]).sort_index()
    weights = resampling_weights(weekly.shape[1])
    rows = []
    for period in ["2025", "2026", "all"]:
        ref = normal.loc["control", period].set_index("second").sort_index().net
        assert list(ref.index) == list(range(20))
        for label in labels:
            frame = normal.loc[label, period].set_index("second").sort_index()
            assert frame.index.equals(ref.index)
            diff = frame.net - ref
            row = dict(
                period=period,
                label=label,
                net=frame.net.median(),
                use=frame.utilization.median(),
                dd=frame.drawdown.median(),
                sd=frame.net.std(ddof=0),
                wins=int((diff > 1e-6).sum()),
                median_delta=diff.median(),
                worst_delta=diff.min(),
                low=frame.net.min(),
                high=frame.net.max(),
                at_open=frame.net.iloc[0],
                overnight=frame.overnight.median(),
                buys=frame.buys.median(),
                active=frame.active.median(),
                buy_days=frame.buy_days.median(),
                costs=frame.costs.median(),
                fallback=frame.fallback.max(),
            )
            if label == "control":
                control = row
            row["passes"] = qualifies(row, control)
            if period == "all":
                matrix = weekly.loc[label] - weekly.loc["control"]
                np.testing.assert_allclose(matrix.sum(axis=1), diff, atol=2e-6, rtol=0)
                mean = matrix.mean().to_numpy()
                row["lower"] = np.quantile(weights @ mean, 0.05 / len(variants))
                row["without_best"] = (diff - matrix.max(axis=1)).median()
                row["without_common_best"] = (diff - matrix.iloc[:, mean.argmax()]).median()
                for case, starts in sim.CASES.items():
                    if case == "base":
                        continue
                    table = paths[(paths.case == case) & (paths.period == period)].pivot(
                        index="second", columns="label", values="net"
                    )
                    assert list(table.index) == list(starts)
                    row[case] = (table[label] - table.control).median()
            rows.append(row)
    result = pd.DataFrame(rows)
    chosen = result[(result.period == "2025") & result.passes & result.label.isin(variants)]
    choice = chosen.sort_values("net", ascending=False).label.iloc[0] if len(chosen) else "control"
    checks = result.groupby("label").passes.all()
    pooled = result[result.period == "all"].set_index("label")
    robust = (pooled[["lower", "without_best", "slow", "strict", "double"]] > 0).all(axis=1)
    return result, choice, [k for k in variants if checks[k] and robust[k]]


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    for name, digest in manifest["results"].items():
        sim.signals.check(OUT / (name + ".csv"), digest)
    result, choice, passed = score(pd.read_csv(OUT / "paths.csv"), pd.read_csv(OUT / "weeks.csv"))
    raw = result.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
    sim.signals.events.store(OUT / "scores.csv", raw)
    print("Selected from 2025", choice, "Passed all", passed)
    print(result.loc[result.passes, ["period", "label", "net"]])
    print(
        result[result.period == "all"]
        .sort_values("net", ascending=False)
        .round(2)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run()
