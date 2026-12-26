"""032. Evaluate absolute user targets, path dispersion and paired weekly drawdown risk."""

import hashlib
import json

import numpy as np
import pandas as pd
import risk_032 as sim
import score_030 as prev

OUT = sim.OUT
NAMES = {"control": "031 A(2.5×)C", "original": "029 D capped", "flexible": "031 A(2.5×)BC"}


def path_test(net, use, dd, period):
    return (net > np.where(period == "all", 3000, 0)) & use.between(50, 60) & (dd <= 1200)


def resample_drawdowns(weeks, labels):
    # For drawdown, preserve the order within each sampled block rather than using counts.
    table = weeks.drop(columns=["case", "second"]).groupby("label").mean()
    n = table.shape[1]
    starts = np.random.default_rng(27027).integers(n, size=(5000, (n + 3) // 4, 1))
    idx = ((starts + np.arange(4)) % n).reshape(5000, -1)[:, :n]

    def losses(label):
        values = table.loc[label].to_numpy()[idx].cumsum(axis=1)
        high = np.maximum.accumulate(np.maximum(values, 0), axis=1)
        return (high - values).max(axis=1)

    control = losses("control")
    rows = []
    for label in labels:
        change = control - losses(label)
        rows.append(
            dict(
                label=label,
                dd_lower=np.quantile(change, 0.05 / len(sim.VARIANTS)),
                probability=(change > 0).mean(),
            )
        )
    return pd.DataFrame(rows)


def decide(summary):
    summary["passes"] = path_test(summary.net, summary.use, summary.dd, summary.period)
    variants = summary[summary.label.isin(sim.VARIANTS)]
    first = variants[(variants.period == "2025") & variants.passes].sort_values(
        "net", ascending=False
    )
    choice = first.label.iloc[0] if len(first) else "control"
    checks = variants.groupby("label").passes.all()
    return dict(
        selected=choice,
        annual_and_pooled=checks[checks].index.tolist(),
        pooled=variants[(variants.period == "all") & variants.passes].label.tolist(),
        independent_validation=False,
    )


def rate(frame, name):
    passed = path_test(frame.net, frame.utilization, frame.drawdown, frame.period)
    return frame.assign(hit=passed).groupby(["period", "label"]).hit.sum().rename(name)


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    for name, digest in manifest["results"].items():
        sim.old.signals.check(OUT / (name + ".csv"), digest)
    paths, weeks, jitter, weighted = [
        pd.read_csv(OUT / (k + ".csv")) for k in ("paths", "weeks", "jitter", "weighted")
    ]
    summary, _ = prev.previous.score(paths, weeks, jitter, sim.LABELS)
    keys = ["period", "label"]
    fixed = paths[paths.case == "base"]
    assert len(weighted) == len(sim.LABELS) * 60
    summary = summary.join(weighted.groupby(keys).time_use.median(), on=keys)
    summary = summary.join(rate(fixed, "fixed_hits"), on=keys).join(
        rate(jitter, "random_hits"), on=keys
    )
    scenarios = (
        paths.groupby(["label", "case", "period"])[["net", "utilization", "drawdown"]]
        .median()
        .reset_index()
    )
    scenarios["passes"] = path_test(
        scenarios.net, scenarios.utilization, scenarios.drawdown, scenarios.period
    )
    dd = resample_drawdowns(weeks, sim.LABELS).assign(period="all")
    summary = summary.merge(dd, on=keys, how="left", validate="one_to_one")
    decision = decide(summary)
    decision.update(prev.previous.audit(OUT))
    decision["fallback_exits"] = int(max(paths.fallback.max(), jitter.fallback.max()))
    exposure = pd.read_csv(OUT / "events.csv")
    net = exposure[exposure.case == "base"].groupby(["label", "second"]).net.sum() - 2456
    comparison = fixed[fixed.period == "all"].set_index(["label", "second"]).net
    np.testing.assert_allclose(net.sort_index(), comparison.sort_index(), atol=1e-5, rtol=0)
    artifacts = dict(
        summary=summary, paired=prev.previous.comparisons(summary), scenarios=scenarios
    )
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
