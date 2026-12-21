"""025. Scheduled earnings signal combinations in the unchanged shared portfolio."""

import hashlib
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import portfolio_024 as prior
import quotes_025 as tape
import signals_025 as signals

OUT = tape.OUT
BASE = "reference"
CONTROL = "9e615c8feb69ac998ef0eb7912c75a6735441a4f72a06e244993bcf4c4b93711"
VINTAGES = "506a432a3ed64b91ea442722b4a486619a334c84d7f60300af477251c8795e6f"
LABELS = [BASE, *prior.prior.VARIANTS, "P"]


def inputs(m):
    check = prior.ref.weekly.check
    old = prior.inputs(m)
    assert old["raw"] == "952a5275a118fd16c91b6b406314a32a56dd8abbeadda92030ce686b52d182df"
    frame = pd.read_csv(check(OUT / "signals.csv", tape.SIGNALS))
    calendar = pd.read_csv(check(OUT / "calendar.csv", signals.CALENDAR))
    vintages = pd.read_csv(check(OUT / "vintages.csv", VINTAGES))
    for day, stamp in vintages[["day", "asof"]].drop_duplicates().itertuples(index=False):
        age = signals.events.session(day)[0] - pd.Timestamp(stamp)
        assert pd.Timedelta(minutes=15) <= age <= pd.Timedelta(hours=96, minutes=15)
    assert not frame.duplicated(["day", "symbol", "rule"]).any()
    assert len(frame.merge(calendar, on=list(calendar.columns))) == len(frame)
    idx = {day: i for i, day in enumerate(m.dates)}
    m.due = calendar.groupby("day").symbol.agg(set).to_dict()
    m.events25 = defaultdict(list)
    for row in frame.itertuples():
        i = idx[row.day]
        assert idx[row.exit] == i + 1
        m.events24.setdefault(i, [])
        m.events25[i].append((row, i + 1))
    digest, counts = prior.load_books(m, frame, tape.CACHE)
    return dict(
        raw=digest,
        updates=counts,
        control=CONTROL,
        baseline=old,
        signals=tape.SIGNALS,
        calendar=signals.CALENDAR,
        vintages=VINTAGES,
        archive=(OUT / "archive.sha256").read_text(),
        calendar_tip=signals.cal.TIP,
        links=signals.links.PANELS,
    )


def rank_plans(existing, scheduled, flags, due):
    # First nomination fixes the exit. A stock gets only one simultaneous order.
    grouped = defaultdict(list)
    for row, j in existing:
        if row.rule in "BCD":
            grouped[row.symbol].append((row, j))
    for row, j in scheduled:
        if row.rule in flags:
            grouped[row.symbol].append((row._replace(rule="new_" + row.rule), j))
    ranked = []
    for symbol, group in grouped.items():
        row, j = group[0]
        size = 750
        key = (0, 0, 0)
        if "E" in flags:
            independent = len({t.rule for t, _ in group})
            # A scheduled release raises urgency but is not a second vote from
            # scheduled rules, all of which require it by construction.
            near = int(symbol in due)
            confirmed = independent >= 2 or (near and not row.rule.startswith("new_"))
            key = (-independent, -near, min(t.rank for t, _ in group))
            size = 1000 if confirmed else 750
        ranked.append((key, row, j, size))
    return [(row, j, size) for _, row, j, size in sorted(ranked, key=lambda a: a[0])]


class Replay(prior.Replay):
    def __init__(self, m, label, case):
        super().__init__(m, "BCD", case)
        self.additions = "" if label == BASE else label

    def candidates(self):
        return rank_plans(
            self.m.events24[self.i],
            self.m.events25.get(self.i, []),
            self.additions,
            self.m.due.get(self.m.dates[self.i], set()),
        )


def verify(summary):
    data = pd.read_csv(prior.ref.weekly.check(prior.OUT / "summary.csv", CONTROL))
    old = data[data.label == "BCD"].set_index(["case", "period"])
    new = summary[summary.label == BASE].set_index(["case", "period"])
    fields = [
        "net",
        "drawdown",
        "utilization",
        "entries",
        "active",
        "overnight",
        "w_filled",
        "event_trades",
        "event_cost",
    ]
    assert np.allclose(old.loc[new.index, fields], new[fields], rtol=0, atol=1e-6)


def evaluate(m):
    results = prior.evaluate(m, labels=LABELS, replay=Replay, verify_control=verify, comparison="P")
    orders = results["orders"]
    buys = orders[(orders.side == "buy") & (orders.status == "filled")]
    assert not buys.duplicated(["day", "symbol", "label"]).any()
    assert (
        buys.amount.le(1000).all()
        and buys.groupby(["label", "day"]).amount.sum().le(3000.00001).all()
    )
    assert (buys.price <= buys.limit + 1e-8).all()
    return results


def report(summary):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    assert template.count("/*DATA*/[]") == 1
    data = summary.to_json(orient="records", double_precision=8).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/[]", data), encoding="utf8")


def run():
    m = prior.ex.prev.load()
    prior.ex.histories(m)
    hashes = inputs(m)
    path = OUT / "manifest.json"
    if path.exists() and json.loads(path.read_text())["raw"] != hashes["raw"]:
        raise ValueError("Check scheduled quote digest")
    frames = evaluate(m)
    for name, frame in frames.items():
        target = OUT / (name + ".csv")
        frame.to_csv(target, index=False, lineterminator="\n", float_format="%.8f")
        hashes[target.name] = hashlib.sha256(target.read_bytes()).hexdigest()
    path.write_text(json.dumps(hashes, indent=2))
    report(frames["summary"])
    print(hashes["summary.csv"], flush=True)


if __name__ == "__main__":
    run()
