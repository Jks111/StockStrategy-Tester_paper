"""029. Same pass criteria as 028. Compare directly against its CD portfolio."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import run_029 as run29
import score_028 as previous

sim, OUT = run29.sim, run29.OUT
NAMES = {
    "control": "028 CD",
    "original": "Original",
    "older": "Older only",
    "ac": "028 AC",
    "acd": "028 ACD",
    "bcd": "028 BCD",
    "equal": "Equal size",
    "raise": "Raise older",
    "trim": "Trim scheduled",
    "both": "Both sizes",
    "limits": "Caps only",
}


def audit_events(events):
    # Attribute trade-level net after direct costs, separate from fixed data and FX.
    keys = ["label", "case", "second"]
    index = events.groupby(keys).size().index
    assert len(index) == (len(sim.LABELS) - len(sim.PRIOR)) * 30
    assert not events.duplicated(keys + ["day", "symbol"]).any()
    assert events.amount.between(149.999, 1000.00001).all()
    assert events.loc[events.retry, "label"].str.contains("B").all()
    assert events.loc[events.boost, "label"].str.contains("D").all()
    columns = {}
    for name, mask in [
        ("older", ~events.scheduled),
        ("scheduled", events.scheduled),
        ("retry", events.retry),
        ("boost", events.boost),
    ]:
        g = events[mask].groupby(keys)
        columns[name + "_net"] = g.net.sum()
        columns[name + "_buys"] = g.size()
        columns[name + "_turnover"] = g.amount.sum()
    return pd.DataFrame(columns, index=index).fillna(0).reset_index()


def forecasts(models, training):
    # Independent weighted refit from raw rows. Prove that same-day and future
    # responses have zero influence on today's coefficients and budget history.
    fields = sim.quality.COLS
    out = []
    for group in (0, 1):
        block = training[training.scheduled == group].copy()
        n = block.groupby(["day", "symbol"]).response.transform("size")
        x = block[fields].to_numpy()
        y = block.response.to_numpy()
        w = 1 / n.to_numpy()
        panel = block.groupby(["exit", "day", "symbol"]).response.mean().sort_index()
        seen = panel.index.get_level_values("exit")
        available = block.exit.to_numpy()
        for row in models[models.group == group].itertuples():
            earlier = panel[seen < row.day]
            assert len(earlier) == row.count
            # The replay appends in entry-date and symbol order within an exit.
            recent = earlier.iloc[-20:].mean() if len(earlier) >= 10 else 0
            assert abs(recent - row.recent) < 1e-9
            mask = available < row.day
            a = x[mask]
            matrix = (a.T * w[mask]) @ a + np.diag([0] + [20] * 6)
            beta = (
                np.linalg.solve(matrix, a.T @ (w[mask] * y[mask]))
                if row.count >= 40
                else np.zeros(len(fields))
            )
            np.testing.assert_allclose(beta, [getattr(row, c) for c in fields], atol=1e-9, rtol=0)
            today = block.day.to_numpy() == row.day
            for r, pred in zip(block[today].itertuples(), x[today] @ beta):
                out.append(
                    dict(
                        day=r.day,
                        symbol=r.symbol,
                        second=r.second,
                        group=group,
                        active=row.count >= 40,
                        response=r.response,
                        forecast=pred,
                    )
                )
    assert len(out) == len(training)
    return pd.DataFrame(out)


def report(summary, paths, jitter, decision):
    data = dict(decision=decision, names=NAMES)
    for name, df in (
        ("stats", summary),
        ("fixed", paths[paths.case == "base"]),
        ("random", jitter),
    ):
        if name != "stats":
            df = df[
                [
                    "label",
                    "period",
                    "second" if name == "fixed" else "trial",
                    "net",
                    "utilization",
                    "drawdown",
                ]
            ]
        data[name] = json.loads(df.to_json(orient="records", double_precision=6))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/{}", payload), encoding="utf-8")


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    for name, digest in manifest["results"].items():
        sim.old.signals.check(OUT / (name + ".csv"), digest)
    paths, weeks, jitter = [pd.read_csv(OUT / (k + ".csv")) for k in ("paths", "weeks", "jitter")]
    summary, decision = previous.score(paths, weeks, jitter, sim.LABELS)
    decision.update(previous.audit(OUT))
    decision["fallback_exits"] = int(max(paths.fallback.max(), jitter.fallback.max()))
    artifacts = dict(
        summary=summary,
        paired=previous.comparisons(summary),
        contributions=audit_events(pd.read_csv(OUT / "events.csv")),
        predictions=forecasts(
            pd.read_csv(OUT / "models.csv"),
            pd.read_csv(sim.old.signals.check(sim.previous.OUT / "training.csv", sim.TRAIN)),
        ),
    )
    for name, frame in artifacts.items():
        raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
        sim.old.signals.events.store(OUT / (name + ".csv"), raw)
        decision[name] = hashlib.sha256(raw).hexdigest()
    sim.old.signals.events.store(OUT / "decision.json", json.dumps(decision, indent=2).encode())
    report(summary, paths, jitter, decision)
    print(decision)
    print(summary.loc[summary.passes, ["period", "label", "net"]])
    print(artifacts["paired"].round(3).to_string(index=False))


if __name__ == "__main__":
    run()
