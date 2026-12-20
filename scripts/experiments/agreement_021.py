"""021. Weekly agreement and portfolio weights. Frozen local inputs only."""

import hashlib
import json
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
import retries_019 as sim

ex, ref = sim.ex, sim.ref
OUT = sim.OUT.parent / "ql-cycle-021"
LABELS = ("current", "shared25", "shared50", "graded", "single25")
PERIODS = ("2025", "2026", "all")
CONTROL = "67111e4c4d06b8129c255a62251a56909c30f7753b0648c85eee82adb30cff1d"


def votes(plans):
    baskets = defaultdict(set)
    for t in plans:
        if t.ticker in baskets[t.arm]:
            raise ValueError("Repeated symbol in one basket")
        baskets[t.arm].add(t.ticker)
    raw = Counter(s for names in baskets.values() for s in names)
    distinct = Counter(s for names in set(map(frozenset, baskets.values())) for s in names)
    return raw, distinct


def size(plans, label):
    counts, _ = votes(plans)
    original, tilted = Counter(), Counter()
    targets = []
    for t in plans:
        n = counts[t.ticker]
        factor = {
            "current": 4,
            "shared25": 4 + int(n > 1),
            "shared50": 4 + 2 * int(n > 1),
            "graded": 3 + n,
            "single25": 4 + int(n == 1),
        }[label]
        original[t.arm] += t.amount
        tilted[t.arm] += factor * t.amount
        targets.append(factor * t.amount)
    if label == "current":
        return [t.amount for t in plans]
    # Normalize once before seeing quotes. Leave rounding and cap residuals in cash.
    return [min(1000, ex.tick(x * original[t.arm] / tilted[t.arm])) for t, x in zip(plans, targets)]


class Replay(sim.Portfolio):
    def __init__(self, m, label, case):
        super().__init__(m, sim.DESIGNS[0], case)
        self.label = label

    def planned_sizes(self, plans):
        return size(plans, self.label)


def selections(m, orders, trades):
    """One row per planned stock-week, retaining partial ownership and different exit dates."""
    hits = orders[orders.status == "filled"].groupby(["day", "symbol"])
    lots = trades[trades.arm.isin(ref.WEEKLY)].groupby(["entry", "ticker"])
    rows = []

    def common(price, end):
        # Same $300 notional and closing date irrespective of the selected exit policy.
        return 100 * (end * 0.9992 / (price * 1.0008) - 1 - 0.02 / 300)

    for i, plans in sorted(m.weeks.items()):
        counts, unique = votes(plans)
        day = m.dates[i]
        j = m.ends[i]
        for s, n in sorted(counts.items()):
            k = day, s
            end = m.closes[s][j]
            names = sorted(t.arm for t in plans if t.ticker == s)
            row = dict(
                day=day,
                ticker=s,
                votes=n,
                distinct=unique[s],
                arms="+".join(names),
                final=m.dates[j],
                all_picks=common(m.opens[s][i], end),
                filled=k in hits.groups,
                amount=0.0,
                net=0.0,
            )
            if row["filled"]:
                group = hits.get_group(k)
                assert group.execution.nunique() == 1
                buy = group.execution.iloc[0] * m.market18[i, s].ratio
                sub = lots.get_group(k)
                assert set(group.arm) == set(sub.arm) and len(group) == len(sub)
                capital = sub.amount.sum()
                pnl = sub.net.sum()
                row.update(
                    amount=capital,
                    net=pnl,
                    actual=100 * pnl / capital,
                    same_exit=common(buy, end),
                    filled_slots=len(sub),
                )
            rows.append(row)
    result = pd.DataFrame(rows)
    assert np.isfinite(result.all_picks).all()
    assert result.votes.sum() == len(orders)
    assert np.isclose(result.net.sum(), trades[trades.arm.isin(ref.WEEKLY)].net.sum())
    return result


def compare_groups(picks):
    stats, spreads = [], []
    for field in ("votes", "distinct"):
        for period in PERIODS:
            p = picks if period == "all" else picks[picks.day.str.startswith(period)]
            for label, subset in [("multiple", p[p[field] > 1]), *p.groupby(field)]:
                x = subset[subset.filled]
                stats.append(
                    dict(
                        period=period,
                        count=field,
                        group=label,
                        planned=len(subset),
                        filled=len(x),
                        weeks=x.day.nunique(),
                        win=100 * (x.actual > 0).mean(),
                        mean=x.actual.mean(),
                        median=x.actual.median(),
                        same_exit=x.same_exit.mean(),
                        all_picks=subset.all_picks.mean(),
                        pnl=x.net.sum(),
                        invested=x.amount.sum(),
                        per_dollar=100 * x.net.sum() / x.amount.sum(),
                    )
                )
            for outcome in ("actual", "same_exit", "all_picks"):
                means = (
                    p.groupby(["day", p[field] > 1])[outcome]
                    .mean()
                    .unstack()
                    .reindex(columns=[False, True])
                )
                paired = means.dropna()
                if paired.empty:
                    continue
                gap = (paired[True] - paired[False]).to_numpy()
                rng = np.random.default_rng(21021)
                n = len(means)
                blocks = (rng.integers(0, n, (5000, (n + 3) // 4, 1)) + np.arange(4)) % n
                values = (means[True] - means[False]).to_numpy()[blocks.reshape(5000, -1)[:, :n]]
                low, high = np.nanquantile(np.nanmean(values, axis=1), [0.025, 0.975])
                spreads.append(
                    dict(
                        period=period,
                        count=field,
                        outcome=outcome,
                        weeks=len(gap),
                        gap=gap.mean(),
                        low=low,
                        high=high,
                        win_weeks=int((gap > 0).sum()),
                    )
                )
    return pd.DataFrame(stats), pd.DataFrame(spreads)


def screen(summary):
    data = summary.set_index(["case", "label", "period"]).to_dict("index")

    def passes(label, period):
        a = data["base", label, period]
        return bool(
            a["delta"] > 0
            and a["no_best"] > 0
            and a["drawdown"] <= 1.1 * data["base", "current", period]["drawdown"]
            and data["double", label, period]["delta"] > 0
        )

    rows = []
    for label in LABELS[1:]:
        rows.append(
            dict(
                label=label,
                **{p: passes(label, p) for p in PERIODS},
                train_net=data["base", label, "2025"]["net"],
            )
        )
    eligible = [r for r in rows if r["2025"] and r["label"] != "single25"]
    chosen = max(eligible, key=lambda r: r["train_net"])["label"] if eligible else "current"
    print("Selected for 2026:", chosen, flush=True)
    return pd.DataFrame(rows).assign(selected=chosen)


def diagnostics(picks, trades, weekly):
    """Post-score attribution only. No new portfolio choices."""
    focus = trades[trades.arm.isin(ref.WEEKLY) & trades.label.isin(["graded", "current"])]
    by_name = focus.pivot_table(
        index=["entry", "ticker"], columns="label", values="net", aggfunc="sum", fill_value=0
    ).reset_index()
    by_name["delta"] = by_name.graded - by_name.current
    by_name = by_name.merge(
        picks[["day", "ticker", "votes", "distinct"]].rename(columns={"day": "entry"}),
        on=["entry", "ticker"],
        validate="one_to_one",
        how="left",
    )
    assert by_name.votes.notna().all()
    risk = []
    diffs = np.column_stack([(weekly[k] - weekly["current"]).to_numpy() for k in LABELS[1:]])
    n = len(diffs)
    for length in (1, 4, 8, 13):
        rng = np.random.default_rng(19019)
        blocks = (rng.integers(0, n, (5000, (n + length - 1) // length, 1)) + np.arange(length)) % n
        draws = diffs[blocks.reshape(5000, -1)[:, :n]].sum(axis=1)
        penalty = np.quantile((draws - diffs.sum(axis=0)).max(axis=1), 0.95)
        for label, values, delta in zip(LABELS[1:], draws.T, diffs.sum(axis=0)):
            lo, hi = np.quantile(values, [0.025, 0.975])
            risk.append(
                dict(label=label, block=length, low95=lo, high95=hi, adjusted_low=delta - penalty)
            )
    return by_name, pd.DataFrame(risk)


def run():
    control = pd.read_csv(ref.weekly.check(OUT.parent / "ql-cycle-020/summary.csv", CONTROL))
    m = ex.prev.load()
    ex.histories(m)
    original = m.market18
    results, weekly = [], {}
    traces = defaultdict(list)
    for case in sim.CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for label in LABELS:
            replay = Replay(m, label, case)
            daily, trades = replay.run()
            trades["matched"] = 0.0
            orders = pd.DataFrame(replay.logs)
            sim.verify(trades, orders, pd.DataFrame(replay.attempts), case)
            assert not orders.duplicated(["day", "arm", "symbol"]).any()
            assert (
                orders.groupby(["day", "arm"]).planned.sum()
                <= orders.groupby(["day", "arm"])
                .arm.first()
                .map({"adaptive": 3000, "followers": 1500, "joint": 1200, "mix": 1800})
                + 1e-6
            ).all()
            week = ex.prior.week_profit(daily)
            if label == "current":
                benchmark = week
            if case == "base":
                weekly[label] = week
                if label == "current":
                    picks = selections(m, orders, trades)
                for name, frame in (
                    ("orders", orders),
                    ("trades", trades),
                    ("daily", daily.reset_index()),
                ):
                    traces[name].append(frame.assign(label=label))
            for period in PERIODS:
                results.append(
                    dict(
                        case=case,
                        label=label,
                        period=period,
                        **ex.metrics(daily, trades, orders, period, benchmark),
                    )
                )
        print(case, "done", flush=True)
    summary = pd.DataFrame(results)
    fields = ["net", "drawdown", "utilization", "w_filled", "entries"]
    baseline = summary[summary.label == "current"].set_index(["case", "period"])
    old = control[control.label == "current"].set_index(["case", "period"])
    assert np.allclose(baseline[fields], old.loc[baseline.index, fields], rtol=0, atol=1e-6)
    groups, paired = compare_groups(picks)
    ledger = pd.concat(traces["trades"], ignore_index=True)
    attribution, sensitivity = diagnostics(picks, ledger, weekly)
    baseline_orders = pd.read_csv(
        ref.weekly.check(
            OUT.parent / "ql-cycle-020/orders.csv",
            "316d9b97cd732fca04d222a3f533946f183c7e47ad9981cd48d0f7231999bbaa",
        )
    )
    pd.testing.assert_frame_equal(
        baseline_orders[baseline_orders.label == "current"].reset_index(drop=True),
        traces["orders"][0].reset_index(drop=True),
        check_dtype=False,
        rtol=0,
        atol=1e-6,
    )
    outputs = dict(
        attribution=attribution,
        sensitivity=sensitivity,
        summary=summary,
        groups=groups,
        paired=paired,
        picks=picks,
        screen=screen(summary),
        intervals=sim.intervals(weekly),
        **{k: pd.concat(v, ignore_index=True) for k, v in traces.items()},
    )
    OUT.mkdir(exist_ok=True)
    hashes = dict(
        control=CONTROL,
        quotes=m.quote_digest,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=ex.prev.CANDIDATES,
        weekly=ref.old.SOURCES,
    )
    for name, frame in outputs.items():
        path = OUT / (name + ".csv")
        frame.to_csv(path, index=False, lineterminator="\n", float_format="%.8f")
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")
    print(hashes["summary.csv"])


if __name__ == "__main__":
    run()
