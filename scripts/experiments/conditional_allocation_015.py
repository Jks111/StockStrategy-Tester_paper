"""Cycle 015. Offline conditional allocation with the frozen 014 simulation and opening tape."""

import hashlib
import json

import allocation_014 as ref
import numpy as np
import pandas as pd

OUT = ref.OUT.parent / "ql-cycle-015"
SOURCE = "ffb38d69e99daf47612e4b6525ca6a9d5d9be1cd610219974b85aa99ae17e338"
THRESHOLDS = (40, 45, 50, 55, 60, 65, 75, 90)
CASES = ("base", "double", "slower", "partial")
OUTAGES = tuple(f"outage{k}" for k in range(4))


def idle(overnight):
    """Unallocated percentage of the nominal budget including cash set aside."""
    return (1000000 - round(overnight * 100)) / 10000


class Conditional(ref.Replay):
    def __init__(self, data, config, threshold, case):
        super().__init__(data, config, 5, case)
        self.threshold = threshold
        self.observations = []
        self.missed = False

    def primary(self):
        # Suppress the affected primary fills only. Keep the original ranking and retry eligibility.
        self.missed = self.case in OUTAGES and self.week_no % 4 == OUTAGES.index(self.case)
        super().primary()
        self.missed = False

    def quote(self, *args, **kwargs):
        return None if self.missed else super().quote(*args, **kwargs)

    def supplemental(self):
        first = idle(self.daily[self.start]["overnight"])
        previous = idle(self.daily[-1]["overnight"])
        eligible = min(first, previous) >= self.threshold
        # Post-hoc sensitivity. A completely empty opening tape can masquerade as
        # a missed batch. Preserve its cash but allow no catch-up trades that week.
        if self.case == "gap" and not any(
            (self.start, pick.ticker) in self.m.tape for pick in self.m.weeks[self.start]
        ):
            eligible = False
        before = len(self.live)
        if eligible:
            super().supplemental()
        self.observations.append(
            dict(
                week=self.m.dates[self.start],
                day=self.m.dates[self.i],
                initial_idle=first,
                prior_idle=previous,
                eligible=eligible,
                buys=len(self.live) - before,
                dollars=sum(t.amount for t in self.live[before:]),
            )
        )


def grid(case):
    yield "A", 0
    for config in ref.CONFIGS[1:]:
        for threshold in (90,) if case in OUTAGES else (0, *THRESHOLDS):
            yield config, threshold


def write(frame, name, first=True):
    frame.to_csv(
        OUT / (name + ".csv"),
        index=False,
        mode="w" if first else "a",
        header=first,
        lineterminator="\n",
        float_format="%.8f",
    )


def week_profit(daily):
    dates = pd.to_datetime(daily.index)
    friday = (dates + pd.to_timedelta(4 - dates.weekday, unit="D")).strftime("%Y-%m-%d")
    # Keep year-end stub sessions in the year where they earned P/L.
    return daily.equity.diff().fillna(daily.equity - 10000).groupby([dates.year, friday]).sum()


def compare(weekly, base, period):
    dif = weekly - base
    if period != "all":
        dif = dif.loc[int(period)]
    return dict(
        delta=dif.sum(),
        no_best=dif.sum() - dif.max(),
        best_week=dif.max(),
        wins=(dif > 1e-6).sum(),
        losses=(dif < -1e-6).sum(),
    )


def screen(summary):
    selected = summary[summary.period.isin(["all", "2025", "2026"])]
    lookup = selected.set_index(["case", "config", "threshold", "period"]).to_dict("index")
    rows = []
    for config, threshold in grid("base"):
        if config == "A":
            continue
        row = dict(config=config, threshold=threshold)
        for period in ("2025", "2026", "all"):
            v = lookup["base", config, threshold, period]
            a = lookup["base", "A", 0, period]
            twice = lookup["double", config, threshold, period]["delta"]
            dd = v["drawdown"] / a["drawdown"] - 1
            gain = v["delta"]
            usage = v["utilization"] - a["utilization"]
            enough = v["filled_weeks"] >= (10 if period == "all" else 5)
            row.update(
                {
                    f"{key}_{period}": value
                    for key, value in dict(
                        gain=gain,
                        usage=usage,
                        dd_pct=dd * 100,
                        double=twice,
                        trimmed=v["no_best"],
                        weeks=v["filled_weeks"],
                        risk=dd <= 0.10,
                        positive=gain > 1e-6 and usage > 1e-6,
                        enough=enough,
                    ).items()
                }
            )
        train = row["positive_2025"] and row["risk_2025"] and row["enough_2025"]
        row["train"] = train and row["double_2025"] > 1e-6 and row["trimmed_2025"] > 1e-6
        row["passed"] = (
            train
            and row["positive_2026"]
            and row["risk_2026"]
            and row["risk_all"]
            and row["enough_2026"]
            and row["double_all"] > 1e-6
            and row["trimmed_all"] > 1e-6
        )
        rows.append(row)
    result = pd.DataFrame(rows)
    candidates = result[result.train & (result.threshold > 0)].sort_values(
        "gain_2025", ascending=False, kind="stable"
    )
    result["walk_forward"] = result.index.isin(candidates.index[:1])
    return result


def evaluate(m):
    ref.weekly.check(ref.OUT / "summary.csv", SOURCE)
    prior = (
        pd.read_csv(ref.OUT / "summary.csv")
        .query("window==5")
        .set_index(["case", "config", "period"])
    )
    OUT.mkdir(parents=True, exist_ok=True)
    records, observations = [], []
    for case in (*CASES, *OUTAGES, "gap"):
        for config, threshold in grid(case):
            run = Conditional(m, config, threshold, case)
            daily, trades = run.run()
            trades["matched"] = list(ref.control(m, run, trades))
            tag = dict(case=case, config=config, threshold=threshold)
            events = pd.DataFrame(run.observations)
            if config != "A":
                observations.append(events.assign(**tag))
            weekly = week_profit(daily)
            if config == "A":
                benchmark = weekly
            for period, (start, end) in ref.PERIODS.items():
                values = ref.metrics(daily, trades, start, end)
                if threshold == 0 and case in CASES:
                    stored = prior.loc[case, config, period]
                    np.testing.assert_allclose(
                        [stored[k] for k in values], list(values.values()), rtol=0, atol=1e-6
                    )
                if config == "A":
                    triggered = filled = buys = 0
                else:
                    part = events[events.day.between(start, end)]
                    triggered = part.loc[part.eligible, "week"].nunique()
                    filled = part.loc[part.buys > 0, "week"].nunique()
                    buys = part.buys.sum()
                if period in ("all", "2025", "2026"):
                    values.update(compare(weekly, benchmark, period))
                records.append(
                    dict(
                        **tag,
                        period=period,
                        triggered=triggered,
                        filled_weeks=filled,
                        buys=buys,
                        **values,
                    )
                )
            if case == "base" or case in OUTAGES:
                first = case == "base" and config == "A"
                write(daily.reset_index().assign(**tag), "daily", first)
                write(trades.assign(**tag), "trades", first)
        print(case, "complete", flush=True)
    summary = pd.DataFrame(records)
    results = screen(summary)
    write(summary, "summary")
    write(results, "screen")
    write(pd.concat(observations, ignore_index=True), "decisions")
    manifest = {
        name: hashlib.sha256((OUT / name).read_bytes()).hexdigest()
        for name in ("daily.csv", "trades.csv", "summary.csv", "screen.csv", "decisions.csv")
    }
    manifest.update(iex=m.digest, baseline=SOURCE)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print("Passing", results[results.passed][["config", "threshold"]].values.tolist())
    print(
        "Walk forward",
        results[results.walk_forward][["config", "threshold"]].values.tolist() or "A",
    )


if __name__ == "__main__":
    market = ref.Inputs()
    market.cache()
    evaluate(market)
