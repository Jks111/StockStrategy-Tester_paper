"""Cycle 002. Offline weekly stock groups, no QuantLab run or broker operations."""

import argparse
import json
import sys

import numpy as np
import pandas as pd
from quarterly_risk_001 import FX, PUBLIC, ROOT, check
from quarterly_risk_001 import OUT as INPUT

from quantlab.calendars import sessions
from quantlab.data.fx import usd_per_eur
from quantlab.strategies.weekly_peers import broken, choose, independent

OUT = ROOT / "var/experiments/ql-cycle-002"


def load(end):
    sys.path.insert(0, str(INPUT / "deps"))
    import duckdb

    check(ROOT / "src/quantlab/data/ecb_usd_per_eur.csv", FX)
    for name, digest in PUBLIC.items():
        check(INPUT / name, digest)
    days = pd.to_datetime(sorted(sessions("XNYS", "2024-01-01", end)))
    with duckdb.connect(config={"threads": 2}) as db:
        data = db.execute(
            """
            select date,ticker, adj_close as px, adj_close * open / close as opening,
                   volume * close as dollars
            from read_parquet(?) where date between '2024-01-01' and ?
            """,
            [str(INPUT / "prices.parquet"), end],
        ).df()
        members = db.execute(
            """select * from read_parquet(?) where "end" is null or "end">='2024-01-01'""",
            [str(INPUT / "membership_intervals.parquet")],
        ).df()
    gaps = pd.read_csv(INPUT / "no_trade_days.csv", parse_dates=["date"])
    data = data.set_index(["date", "ticker"]).drop(
        gaps.set_index(["date", "ticker"]).index, errors="ignore"
    )
    px, opening, dollars = [
        data[col].unstack().reindex(days) for col in ["px", "opening", "dollars"]
    ]
    if px.SPY.isna().any() or opening.SPY.isna().any():
        raise ValueError("Check exchange dates")
    return px, opening, dollars, members


def exit_index(relative, leader, peers):
    """First following open after joint failure. None denotes scheduled Friday/holiday close."""
    for k in range(len(relative) - 1):
        today = relative.iloc[k]
        if broken(today, leader, peers):
            return k + 1
    return None


def fills(op, cl, budget, early=None, mult=1, delay=False):
    """Return each slot's daily P/L changes, gross exposure during each session and costs."""
    buy = cl[0] if delay else op[0]
    sell = cl[-1] if early is None else op[early]
    if (
        np.any(~np.isfinite(buy))
        or np.any(~np.isfinite(sell))
        or np.any(buy <= 0)
        or np.any(sell <= 0)
    ):
        raise ValueError("Missing executable price")
    slip = 0.0008 * mult
    fee = 0.01 * mult
    qty = budget / (buy * (1 + slip))
    stop = len(cl) - 1 if early is None else early
    value = qty * cl
    if not np.isfinite(value[: stop + int(early is None)]).all():
        raise ValueError("Missing holding mark")
    pnl = value - budget - fee
    pnl[stop:] = qty * sell * (1 - slip) - budget - 2 * fee
    value[stop] = qty * sell
    value[stop + 1 :] = 0
    return (
        np.diff(pnl, axis=0, prepend=np.zeros_like(pnl[:1])),
        value,
        qty * (sell + buy) * slip + 2 * fee,
    )


def week(history, opening, closes, decision):
    pairs, leaders, followers, buckets = decision
    n = len(pairs) * 2
    if n < 4:
        return None
    budget = 100 * usd_per_eur(str(closes.index[0].date()))
    relative = (closes / history).sub(closes.SPY / history.SPY, axis=0)
    slots = []
    for leader, follower, peers in pairs:
        early = exit_index(relative, leader, peers)
        for ticker, side in [(leader, "leader"), (follower, "follower")]:
            slots.append((ticker, side, leader, peers, early))
    picks = [s[0] for s in slots]
    mixture = independent(leaders, followers, n)
    frame = pd.DataFrame(index=closes.index)
    ledger = []
    holdings = np.zeros(len(frame))
    exposure = np.zeros(len(frame))
    for label, group in [
        ("held", picks),
        ("leaders", leaders[:n]),
        ("followers", followers[:n]),
        ("mix", mixture),
    ]:
        if len(set(group)) != n:
            raise ValueError("Incomplete comparison basket")
        frame[label] = fills(opening[group].to_numpy(), closes[group].to_numpy(), budget)[0].sum(
            axis=1
        )
    frame["spy"] = fills(opening.SPY.to_numpy(), closes.SPY.to_numpy(), n * budget)[0]
    for label in [
        "group",
        "twice",
        "delay",
        "leader_half",
        "follower_half",
        "risk_match",
        "held_match",
        "held_delay",
        "held_twice",
        "held_exposure",
    ]:
        frame[label] = 0.0
    # A missing first print leaves an empty benchmark slot. Keep it in the denominator.
    # A missing later print stays marked at the previous close, and is logged.
    names = buckets.index
    valid = opening[names].iloc[0].notna()
    ref_close = closes[names].ffill().fillna(opening[names].iloc[0]).fillna(1)
    ref_open = opening[names].fillna(closes[names].ffill().shift()).fillna(1)

    def control(early):
        return fills(ref_open.to_numpy(), ref_close.to_numpy(), budget, early)[0] * valid.to_numpy()

    random_paths = {None: control(None)}
    frame["universe"] = random_paths[None].mean(axis=1) * n
    for ticker, side, leader, peers, early in slots:
        op = opening[ticker].to_numpy()
        cl = closes[ticker].to_numpy()
        delta, value, cost = fills(op, cl, budget, early)
        held, marked, held_cost = fills(op, cl, budget)
        frame["held_exposure"] += marked
        frame["held_delay"] += fills(op, cl, budget, delay=True)[0]
        frame["held_twice"] += fills(op, cl, budget, mult=2)[0]
        frame["held_match"] += random_paths[None][:, (buckets == buckets[ticker]).to_numpy()].mean(
            axis=1
        )
        frame["group"] += delta
        frame[side + "_half"] += delta
        frame["twice"] += fills(op, cl, budget, early, mult=2)[0]
        frame["delay"] += fills(op, cl, budget, early, delay=True)[0]
        if early not in random_paths:
            random_paths[early] = control(early)
        frame["risk_match"] += random_paths[early][:, (buckets == buckets[ticker]).to_numpy()].mean(
            axis=1
        )
        exposure += value
        holdings += value > 0
        ledger.append(
            dict(
                signal=history.name.date(),
                entry=frame.index[0].date(),
                week=frame.index[-1].date(),
                ticker=ticker,
                role=side,
                leader=leader,
                peers=" ".join(peers),
                budget=budget,
                exit=frame.index[early if early is not None else -1].date(),
                early=early is not None,
                vol_decile=int(buckets[ticker]) + 1,
                cost=cost,
                net=delta.sum(),
                held_cost=held_cost,
                held_net=held.sum(),
            )
        )
    frame["exposure"] = exposure
    frame["holdings"] = holdings
    return frame, ledger


ARMS = [
    "group",
    "held",
    "held_twice",
    "held_delay",
    "held_match",
    "leaders",
    "followers",
    "mix",
    "risk_match",
    "universe",
    "spy",
    "twice",
    "delay",
    "leader_half",
    "follower_half",
]


def drawdown(steps):
    path = np.r_[0, np.cumsum(steps)]
    return float((np.maximum.accumulate(path) - path).max())


def report(frame, ledger, weeks):
    pnl = frame[ARMS].sum()
    assert np.isclose(ledger.net.sum(), pnl["group"])
    assert np.isclose(ledger.held_net.sum(), pnl["held"])
    assert np.allclose(frame.leader_half + frame.follower_half, frame.group)
    scheduled = weeks[weeks.pairs >= 2]
    weekly = scheduled.set_index("week")[ARMS]
    out = dict(
        sessions=len(frame),
        active=int((frame.holdings > 0).sum()),
        three_plus=int((frame.holdings >= 3).sum()),
        weeks=len(weeks),
        traded=len(weekly),
        trades=len(ledger),
        early=int(ledger.early.sum()),
        names=int(ledger.ticker.nunique()),
        avg_exposure=round(float(frame.exposure.mean()), 2),
        costs=round(float(ledger.cost.sum()), 2),
        gross=round(float(ledger.net.sum() + ledger.cost.sum()), 2),
        wins=int((weekly.group > 0).sum()),
        worst_week=round(float(weekly.group.min()), 2) if len(weekly) else None,
        best_week=round(float(weekly.group.max()), 2) if len(weekly) else None,
        drop_five=round(float(pnl["group"] - ledger.net.nlargest(5).sum()), 2)
        if len(ledger)
        else None,
        held_drop_five=round(float(pnl["held"] - ledger.held_net.nlargest(5).sum()), 2)
        if len(ledger)
        else None,
        held_active=int((frame.held_exposure > 0).sum()),
        held_exposure=round(float(frame.held_exposure.mean()), 2),
        held_costs=round(float(ledger.held_cost.sum()), 2),
        held_wins=int((weekly.held > 0).sum()),
        held_best_week=round(float(weekly.held.max()), 2) if len(weekly) else None,
        held_worst_week=round(float(weekly.held.min()), 2) if len(weekly) else None,
        benchmark_gaps=int(weeks.gaps.sum()),
        net=pnl.round(2).to_dict(),
        dd={k: round(drawdown(frame[k]), 2) for k in ARMS},
    )
    if len(weeks) >= 10:
        rng = np.random.default_rng(20261212)
        # Paired circular four-week blocks retain idle weeks and near-term dependence.
        starts = rng.integers(len(weeks), size=(5000, (len(weeks) + 3) // 4))
        idx = ((starts[:, :, None] + np.arange(4)) % len(weeks)).reshape(5000, -1)[:, : len(weeks)]
        for arm, label in [
            ("group", "mix"),
            ("group", "risk_match"),
            ("group", "held"),
            ("held", "held_match"),
            ("held", "mix"),
        ]:
            diffs = (weeks[arm] - weeks[label]).to_numpy()
            out[arm + "_vs_" + label + "_diff_interval"] = (
                np.quantile(diffs[idx].sum(axis=1), [0.025, 0.975]).round(2).tolist()
            )
    return out


def combined():
    """Reconcile the sealed last week and the earlier sample without changing either."""

    def read(name):
        return pd.concat(
            [pd.read_csv(OUT / stage / f"{name}.csv") for stage in ("recent", "last")],
            ignore_index=True,
        )

    daily, weeks, trades = map(read, ("daily", "weeks", "trades"))
    assert daily.date.is_unique and daily.date.is_monotonic_increasing
    assert (trades.signal < trades.entry).all() and (trades.entry <= trades.exit).all()
    assert not trades.duplicated(["entry", "ticker"]).any()
    result = {"pooled": report(daily, trades, weeks)}
    for year in sorted(weeks.fold.unique()):
        result[str(year)] = report(
            daily[daily.fold == year], trades[trades.fold == year], weeks[weeks.fold == year]
        )
    monthly = weeks.groupby(weeks.week.str[:7])[ARMS].sum()
    monthly.rename_axis("week_end_month").to_csv(OUT / "monthly.csv", float_format="%.8f")
    (OUT / "combined.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    print(json.dumps(result["2026"], indent=2))


def run(stage):
    last = stage == "last"
    px, op, dollars, members = load("2026-12-11" if last else "2026-12-04")
    frames = []
    trades = []
    rows = []
    for _, bars in px.groupby(px.index.to_period("W-FRI")):
        end = bars.index[-1]
        i = px.index.get_loc(bars.index[0])
        if i < 64 or (last and str(end.date()) != "2026-12-11"):
            continue
        past = px.iloc[i - 64 : i]
        decision = choose(past, dollars.iloc[i - 64 : i], members)
        opening = op.loc[bars.index]
        results = week(past.iloc[-1], opening, bars, decision)
        if results is None:
            frame = pd.DataFrame(
                0.0, index=bars.index, columns=ARMS + ["exposure", "holdings", "held_exposure"]
            )
        else:
            frame, ledger = results
            trades.extend(ledger)
        frame["fold"] = end.year
        names = decision[-1].index
        gaps = (bars[names].isna() | opening[names].isna()).any().sum()
        rows.append(
            dict(
                week=end.date(),
                fold=end.year,
                pairs=len(decision[0]),
                eligible=len(names),
                gaps=int(gaps),
                **frame[ARMS].sum().to_dict(),
            )
        )
        frames.append(frame)
    daily = pd.concat(frames)
    weekly = pd.DataFrame(rows)
    ledger = pd.DataFrame(
        trades,
        columns=[
            "signal",
            "entry",
            "week",
            "ticker",
            "role",
            "leader",
            "peers",
            "budget",
            "exit",
            "early",
            "vol_decile",
            "cost",
            "net",
            "held_cost",
            "held_net",
        ],
    )
    ledger["fold"] = [d.year for d in ledger.week]
    summary = {}
    for year in sorted(weekly.fold.unique()):
        summary[str(year)] = report(
            daily[daily.fold == year], ledger[ledger.fold == year], weekly[weekly.fold == year]
        )
    if not last:
        summary["pooled"] = report(daily, ledger, weekly)
    dest = OUT / stage
    dest.mkdir(parents=True, exist_ok=True)
    daily.rename_axis("date").to_csv(dest / "daily.csv", float_format="%.8f")
    weekly.to_csv(dest / "weeks.csv", index=False, float_format="%.8f")
    ledger.to_csv(dest / "trades.csv", index=False, float_format="%.8f")
    output = json.dumps(summary, indent=2, allow_nan=False)
    (dest / "summary.json").write_text(output + "\n", encoding="utf8")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["recent", "last", "combined"])
    stage = parser.parse_args().stage
    if stage == "combined":
        combined()
    else:
        run(stage)
