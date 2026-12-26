"""030. Validate executions and compare capital use with the capped 029 portfolio."""

import hashlib
import json
from pathlib import Path

import pandas as pd
import run_030 as run30
import score_028 as previous

sim, OUT = run30.sim, run30.OUT
NAMES = {"control": "029 D capped", "cd": "028 CD", "uncapped": "029 D"}


def decide(summary, variants=sim.old.VARIANTS):
    ref = summary[summary.label == "control"].set_index("period")
    summary["passes"] = (
        (summary.net > summary.period.map(ref.net))
        & summary.use.between(50, 60)
        & (summary.dd <= 1.1 * summary.period.map(ref.dd))
        & (summary.wins >= 15)
        & (summary.random_wins >= 7)
    )
    candidates = summary[summary.label.isin(variants)]
    winners = candidates[(candidates.period == "2025") & candidates.passes].sort_values(
        "net", ascending=False
    )
    choice = winners.label.iloc[0] if len(winners) else "control"
    checks = candidates.groupby("label").passes.all()
    pooled = candidates[candidates.period == "all"].set_index("label")
    robust = (pooled[["lower", "without_best", "slow", "strict", "double"]] > 0).all(axis=1)
    eligible = [k for k in checks.index if checks[k] and robust[k]]
    return dict(
        selected=choice, eligible=eligible, promote=choice if choice in eligible else "control"
    )


def audit_events(events):
    keys = ["label", "case", "second"]
    events = events[~events.label.isin(["cd", "uncapped"])]
    index = events.groupby(keys).size().index
    assert len(index) == 32 * 30
    assert not events.duplicated(keys + ["day", "symbol"]).any()
    assert events.amount.between(149.999, 1000.00001).all()
    columns = {}
    for mode, flag in zip(["retry", "alternate", "refresh", "boost", "reserve"], "ABCDE"):
        sample = events[events.boost if mode == "boost" else events["mode"] == mode]
        assert sample.label.str.contains(flag).all()
        group = sample.groupby(keys)
        columns[mode + "_net"] = group.net.sum()
        columns[mode + "_buys"] = group.size()
        columns[mode + "_turnover"] = group.amount.sum()
    return pd.DataFrame(columns, index=index).fillna(0).reset_index()


def reserve_effect(paths, contributions):
    """Compare every pair with and without E on the same entry schedule."""
    data = paths[(paths.case == "base") & (paths.period == "all")]
    results = data.set_index(["label", "second"])
    direct = contributions[contributions.case == "base"].set_index(["label", "second"])
    rows = []
    for label in sim.old.VARIANTS:
        if "E" not in label:
            continue
        other = label.replace("E", "") or "control"
        for sec in range(20):
            r = direct.loc[(label, sec)]
            with_e, without = results.loc[(label, sec)], results.loc[(other, sec)]
            gain = with_e.net - without.net
            rows.append(
                dict(
                    label=label,
                    other=other,
                    second=sec,
                    net=gain,
                    direct=r.reserve_net,
                    remainder=gain - r.reserve_net,
                    reserve_buys=r.reserve_buys,
                    other_buys=with_e.buys - without.buys - r.reserve_buys,
                    use=with_e.utilization - without.utilization,
                    dd=with_e.drawdown - without.drawdown,
                    costs=with_e.costs - without.costs,
                )
            )
    return pd.DataFrame(rows)


def report(summary, paths, jitter, decision, *, names=NAMES, folder=OUT, source=__file__):
    data = dict(decision=decision, names=names)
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
    template = Path(source).with_suffix(".html").read_text(encoding="utf-8")
    payload = json.dumps(data, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    (folder / "report.html").write_text(template.replace("/*DATA*/{}", payload), encoding="utf-8")


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    assert manifest["screened"] == 2664
    assert (
        manifest["quotes030"] == "b6a654cc653bb392561b50d00e9d264a5665cd4e512e0d09f0a43da52aad9af1"
    )
    for name, digest in manifest["results"].items():
        sim.old.signals.check(OUT / (name + ".csv"), digest)
    paths, weeks, jitter = [pd.read_csv(OUT / (k + ".csv")) for k in ("paths", "weeks", "jitter")]
    summary, _ = previous.score(paths, weeks, jitter, sim.LABELS)
    weighted = pd.read_csv(OUT / "weighted.csv")
    assert len(weighted) == len(sim.LABELS) * 60
    summary = summary.join(
        weighted.groupby(["period", "label"]).time_use.median(), on=["period", "label"]
    )
    decision = decide(summary)
    decision.update(previous.audit(OUT))
    decision["fallback_exits"] = int(max(paths.fallback.max(), jitter.fallback.max()))
    artifacts = dict(
        summary=summary,
        paired=previous.comparisons(summary),
        contributions=audit_events(pd.read_csv(OUT / "events.csv")),
    )
    artifacts["reserve_effect"] = reserve_effect(paths, artifacts["contributions"])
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
