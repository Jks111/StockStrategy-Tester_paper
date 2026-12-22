"""028. Apply the 027 screen plus matched random starts, and audit event P&L."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import run_028 as study
import score_027 as prior

old, OUT = study.old, study.OUT


def paired_random(jitter, labels=old.LABELS):
    assert set(jitter.trial) == set(range(10))
    assert set(jitter.label) == set(labels)
    assert len(jitter) == len(labels) * 30
    rows = []
    for period in ("2025", "2026", "all"):
        block = jitter[jitter.period == period]
        table = block.pivot(index="trial", columns="label", values="net")
        assert table.notna().all().all()
        for label in labels:
            group = block[block.label == label]
            delta = table[label] - table.control
            rows.append(
                dict(
                    period=period,
                    label=label,
                    random_net=table[label].median(),
                    random_sd=table[label].std(ddof=0),
                    random_use=group.utilization.median(),
                    random_dd=group.drawdown.median(),
                    random_delta=delta.median(),
                    random_wins=int((delta > 1e-6).sum()),
                )
            )
    return pd.DataFrame(rows)


def score(paths, weeks, jitter, labels=old.LABELS):
    fixed, choice, passed = prior.score(paths, weeks, labels)
    summary = fixed.merge(
        paired_random(jitter, labels), on=["period", "label"], validate="one_to_one"
    )
    pooled = summary[summary.period == "all"].set_index("label")
    eligible = [
        k for k in passed if pooled.at[k, "random_wins"] >= 7 and pooled.at[k, "random_delta"] > 0
    ]
    return summary, dict(
        selected=choice, eligible=eligible, promote=choice if choice in eligible else "control"
    )


def contributions(events):
    # Aggregate by entry cohort. Missing subsets on a timing path contribute zero.
    keys = ["label", "case", "second"]
    index = events.groupby(keys).size().index
    assert len(index) == 32 * 30
    columns = {}
    for name, group in [
        ("scheduled", events[events.scheduled]),
        ("older", events[~events.scheduled]),
        *events.groupby("mode", sort=True),
    ]:
        by = group.groupby(keys)
        columns[name + "_net"] = by.net.sum()
        columns[name + "_buys"] = by.size()
    return pd.DataFrame(columns, index=index).fillna(0).reset_index()


def comparisons(summary):
    pooled = summary[summary.period == "all"].set_index("label")
    metrics = ["net", "use", "dd", "sd", "random_net"]
    rows = []
    for flag in "ABCDE":
        pairs = []
        for key in old.VARIANTS:
            if flag not in key:
                continue
            other = key.replace(flag, "") or "control"
            diff = pooled.loc[key, metrics] - pooled.loc[other, metrics]
            pairs.append(diff.astype(float))
        deltas = pd.DataFrame(pairs)
        assert len(deltas) == 16
        rows.append(
            dict(
                flag=flag,
                **{
                    k: int((deltas[k] * (1 if k not in ("dd", "sd") else -1) > 1e-6).sum())
                    for k in metrics
                },
                **{"delta_" + k: deltas[k].median() for k in metrics},
            )
        )
    return pd.DataFrame(rows)


def audit(folder=None):
    d, t, o = [
        pd.read_csv((folder or OUT) / (name + ".csv"), low_memory=False)
        for name in ("daily", "trades", "orders")
    ]
    fills = o[o.status == "filled"]
    assert len(fills) == len(t) and (fills.price <= fills.limit + 1e-8).all()
    assert (d.cash >= 0).all() and (d.invested <= 8700.00001).all()
    assert d.groupby("label").day.nunique().eq(488).all()
    final = d.groupby("label").equity.last() - 10000
    np.testing.assert_allclose(final, t.groupby("label").net.sum() - 2456, atol=0.00001, rtol=0)
    event = fills[fills.arm == "rotation"]
    assert not event.duplicated(["label", "day", "symbol"]).any()
    assert (event.send >= event.deadline - 60).all()
    assert (event.fill >= event.send - (event.deadline - 60) + 1).all() and (event.fill < 60).all()
    return dict(days=len(d), trades=len(t), orders=len(o))


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    for name, digest in manifest["results"].items():
        old.signals.check(OUT / (name + ".csv"), digest)
    paths, weeks, jitter = [pd.read_csv(OUT / (k + ".csv")) for k in ("paths", "weeks", "jitter")]
    summary, decision = score(paths, weeks, jitter)
    decision.update(audit())
    decision["fallback_exits"] = int(max(paths.fallback.max(), jitter.fallback.max()))
    artifacts = dict(
        summary=summary,
        paired=comparisons(summary),
        contributions=contributions(pd.read_csv(OUT / "events.csv")),
    )
    for name, frame in artifacts.items():
        raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
        old.signals.events.store(OUT / (name + ".csv"), raw)
        decision[name] = hashlib.sha256(raw).hexdigest()
    old.signals.events.store(OUT / "decision.json", json.dumps(decision, indent=2).encode())
    data = {"decision": decision}
    for key, frame in [
        ("stats", summary),
        ("fixed", paths[paths.case == "base"]),
        ("random", jitter),
    ]:
        if key != "stats":
            frame = frame[
                [
                    "label",
                    "period",
                    "second" if key == "fixed" else "trial",
                    "net",
                    "utilization",
                    "drawdown",
                ]
            ]
        data[key] = json.loads(frame.to_json(orient="records", double_precision=6))
    template = Path(__file__).with_name("score_028.html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/{}", payload), encoding="utf-8")
    print(decision)
    print(summary.loc[summary.passes, ["period", "label", "net"]])
    print(artifacts["paired"].round(3).to_string(index=False))


if __name__ == "__main__":
    run()
