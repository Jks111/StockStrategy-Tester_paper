"""Verify independent timing runs and build a local, self-contained comparison."""

import json
from pathlib import Path

import pandas as pd
import timing_027 as sim

OUT = sim.OUT


def validate(paths, jitter):
    for trial, sec in [(-2, 0), (-1, 10)]:
        repeat = jitter[jitter.trial == trial].drop(columns="trial")
        reference = paths[(paths.case == "base") & (paths.second == sec)].drop(
            columns=["case", "second"]
        )
        pd.testing.assert_frame_equal(
            repeat.reset_index(drop=True),
            reference.reset_index(drop=True),
            check_exact=True,
            check_dtype=False,
        )
    varied = jitter[jitter.trial >= 0]
    assert set(varied.trial) == set(range(10))
    assert set(varied.label) == set(sim.LABELS)
    assert set(varied.period) == {"all", "2025", "2026"}
    assert len(varied) == len(sim.LABELS) * 30
    assert not varied.duplicated(["label", "period", "trial"]).any()
    return varied


def run():
    paths = pd.read_csv(OUT / "paths.csv")
    jitter = validate(paths, pd.read_csv(OUT / "jitter.csv"))
    scores = pd.read_csv(OUT / "scores.csv")
    fields = ["label", "period", "net", "utilization", "drawdown"]
    table = []
    for period in ("2025", "2026", "all"):
        block = jitter[jitter.period == period]
        net = block.pivot(index="trial", columns="label", values="net")
        for label in sim.LABELS:
            group = block[block.label == label]
            delta = net[label] - net.control
            table.append(
                dict(
                    period=period,
                    label=label,
                    jitter_net=net[label].median(),
                    jitter_use=group.utilization.median(),
                    jitter_dd=group.drawdown.median(),
                    jitter_sd=net[label].std(ddof=0),
                    jitter_delta=delta.median(),
                    jitter_wins=int((delta > 1e-6).sum()),
                )
            )
    summary = scores.merge(pd.DataFrame(table), on=["period", "label"], validate="one_to_one")
    payload = dict(
        scores=summary.round(6).to_dict("records"),
        paths=paths[paths.case == "base"][fields + ["second"]].round(6).to_dict("records"),
        jitter=jitter[fields + ["trial"]].round(6).to_dict("records"),
    )
    # Missing stress checks in the yearly rows are JSON null.
    data = json.dumps(payload, separators=(",", ":")).replace("NaN", "null").replace("<", r"\u003c")
    html = Path(__file__).with_name("timing_027.html").read_text(encoding="utf-8")
    (OUT / "report.html").write_text(html.replace("/*DATA*/{}", data), encoding="utf-8")
    summary.to_csv(OUT / "summary.csv", index=False, lineterminator="\n", float_format="%.8f")
    print("70 repeats matched all metrics. Wrote", len(summary), "rows.")


if __name__ == "__main__":
    run()
