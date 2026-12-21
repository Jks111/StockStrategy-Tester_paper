"""Post-selection sensitivity only. Shift event entries while keeping common exits and weekly orders."""

import hashlib
import json

import pandas as pd
import portfolio_025 as study


class Delayed:
    def __init__(self, book, delay):
        self.book, self.delay = book, delay

    def at(self, second, age):
        return self.book.at(second + self.delay, age)

    def execute(self, start, end, limit, dollars, strict):
        # The absolute 09:47 expiration stays fixed.
        return self.book.execute(start + self.delay, end, limit, dollars, strict)


def run():
    manifest = json.loads((study.OUT / "manifest.json").read_text())
    summary = pd.read_csv(
        study.prior.ref.weekly.check(study.OUT / "summary.csv", manifest["summary.csv"])
    )
    m = study.prior.ex.prev.load()
    study.prior.ex.histories(m)
    if study.inputs(m)["raw"] != manifest["raw"]:
        raise ValueError("Check quote cache")
    books = m.bidask
    results = []
    for delay in range(20):
        m.bidask = {k: Delayed(book, delay) if k[1] == "buy" else book for k, book in books.items()}
        for label in [study.BASE, "B", "D", "BD", "P"]:
            r = study.Replay(m, label, "base")
            daily, trades = r.run()
            trades["matched"] = 0.0
            for period in ("2025", "2026", "all"):
                start, end = study.prior.ref.PERIODS[period]
                metrics = study.prior.ref.metrics(daily, trades, start, end)
                if delay == 0:
                    row = summary[
                        (summary.label == label)
                        & (summary.period == period)
                        & (summary["case"] == "base")
                    ].iloc[0]
                    assert abs(metrics["net"] - row.net) < 1e-6
                results.append(dict(delay=delay, period=period, label=label, **metrics))
    frame = pd.DataFrame(results)
    base = frame[frame.label == study.BASE].set_index(["delay", "period"])
    for key in ["net", "drawdown", "utilization"]:
        frame["change_" + key] = (
            frame[key]
            - frame.join(
                base[[key]].rename(columns={key: "control"}), on=["delay", "period"]
            ).control
        )
    data = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
    study.signals.events.store(study.OUT / "timing.csv", data)
    print(
        frame.groupby(["label", "period"]).change_net.agg(
            ["min", "median", "max", lambda s: (s > 1e-6).sum()]
        )
    )
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    run()
