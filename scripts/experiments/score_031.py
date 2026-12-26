"""031. Paired comparisons, timing uncertainty, adoption criteria and execution audit."""

import hashlib
import json

import pandas as pd
import scaling_031 as sim
import score_030 as prev

OUT = sim.OUT
NAMES = {"control": "029 D capped", "previous": "030 D"}
for key in sim.VARIANTS:
    if key[0] in sim.MULT:
        NAMES[key] = f"A({sim.MULT[key[0]]:g}×)" + key[1:]


def comparisons(summary):
    pooled = summary[summary.period == "all"].set_index("label")
    rows = []
    for flag in "AFGBCDE":
        pairs = []
        for key in sim.VARIANTS:
            if flag not in key:
                continue
            other = key.replace(flag, "") or "control"
            metrics = ["net", "use", "dd", "sd", "random_net"]
            diff = pooled.loc[key, metrics] - pooled.loc[other, metrics]
            pairs.append(diff.astype(float))
        deltas = pd.DataFrame(pairs)
        assert len(deltas) == (16 if flag in sim.MULT else 32)
        rows.append(
            dict(
                flag=flag,
                pairs=len(pairs),
                **{
                    k: int((deltas[k] * (1 if k not in ("dd", "sd") else -1) > 1e-6).sum())
                    for k in metrics
                },
                **{"delta_" + k: deltas[k].median() for k in metrics},
            )
        )
    return pd.DataFrame(rows)


def audit():
    orders = pd.read_csv(OUT / "orders.csv", low_memory=False)
    fills = orders[orders.status == "filled"]
    extended = fills[fills.amount > 1000.00001]
    assert extended.label.str.contains("B").all() and extended.amount.max() <= 1500.00001
    adds = fills[fills.mode30 == "progressive"]
    assert (adds.send >= 1800).all() and (adds.fill >= adds.send - 1800 + 1).all()
    assert (adds.fill < 60).all() and (adds.deadline == 1860).all()
    assert adds.label.str.contains("D").all() and adds.amount.max() <= 1000.00001
    assert not adds.duplicated(["day", "symbol", "label"]).any()
    assert (adds.limit >= adds.basis * 1.0025 - 0.011).all()
    events = pd.read_csv(OUT / "events.csv")
    # Weekly add-ons request at least $150, but shared capacity can trim
    # their final notional to the weekly minimum. Event orders keep the $150 floor.
    assert (adds.target >= 150).all() and (adds.amount <= adds.budget + 1e-6).all()
    assert events.amount.between(0.99999, 1000.00001).all()
    assert (events.loc[events["mode"] == "reserve", "amount"] >= 149.999).all()
    assert not events.duplicated(["label", "case", "second", "day", "symbol"]).any()
    for mode, flag in [("progressive", "D"), ("reserve", "E")]:
        assert events.loc[events["mode"] == mode, "label"].str.contains(flag).all()
    return (
        events.groupby(["case", "label", "second", "mode"])
        .agg(
            buys=("net", "size"), net=("net", "sum"), amount=("amount", "sum"), cost=("cost", "sum")
        )
        .reset_index()
    )


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    assert (
        manifest["quotes031"] == "69455eb4022bd9ec31b219ff4f7eb1a3c707f291760bdc2fad20dd6e483289be"
    )
    for name, digest in manifest["results"].items():
        sim.old.signals.check(OUT / (name + ".csv"), digest)
    paths, weeks, jitter, weighted = [
        pd.read_csv(OUT / (k + ".csv")) for k in ("paths", "weeks", "jitter", "weighted")
    ]
    fixed, _, _ = prev.previous.prior.score(paths, weeks, sim.LABELS, sim.VARIANTS)
    summary = fixed.merge(
        prev.previous.paired_random(jitter, sim.LABELS),
        on=["period", "label"],
        validate="one_to_one",
    )
    assert len(weighted) == len(sim.LABELS) * 60
    summary = summary.join(
        weighted.groupby(["period", "label"]).time_use.median(), on=["period", "label"]
    )
    decision = prev.decide(summary, sim.VARIANTS)
    decision.update(prev.previous.audit(OUT))
    decision["fallback_exits"] = int(max(paths.fallback.max(), jitter.fallback.max()))
    artifacts = dict(summary=summary, paired=comparisons(summary), contributions=audit())
    for name, frame in artifacts.items():
        raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
        sim.old.signals.events.store(OUT / (name + ".csv"), raw)
        decision[name] = hashlib.sha256(raw).hexdigest()
    sim.old.signals.events.store(OUT / "decision.json", json.dumps(decision, indent=2).encode())
    prev.report(summary, paths, jitter, decision, names=NAMES, folder=OUT, source=__file__)
    print(decision)
    print(summary.loc[summary.passes, ["period", "label", "net"]])
    print(artifacts["paired"].round(3).to_string(index=False))


if __name__ == "__main__":
    run()
