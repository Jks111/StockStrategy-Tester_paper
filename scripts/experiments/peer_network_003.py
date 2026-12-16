"""QuantLab cycle 003. Offline only. Run singles before teams, then report and overlay."""

import argparse

import numpy as np
import pandas as pd
from weekly_peers_002 import ROOT, check, drawdown, fills, load, usd_per_eur

from quantlab.strategies.weekly_adaptive import lag_forecast as lag_forecast
from quantlab.strategies.weekly_adaptive import peer_signals
from quantlab.strategies.weekly_peers import choose

OUT = ROOT / "var/experiments/ql-cycle-003"
PANELS = {
    "customers_panel.csv": "6d1310cb329dbffef82069f682efe831e51c006ce0fd7732110f6a0c9959a477",
    "reports_panel.csv": "3d0d090a47c4dc830cccdffccc6433ea248f684a58e7b27e57b2f94cfc113697",
}
FAMILIES = ["peer", "lag", "customer"]
SINGLES = FAMILIES + ["direct"]
SEED = 20261213


def links():
    customers, filings = [
        pd.read_csv(check(OUT / k, h), keep_default_na=False, dtype={"reporter_cik": str})
        for k, h in PANELS.items()
    ]
    customers = customers.query("side=='customer' and kind=='listed' and basis=='revenue'").copy()
    customers = customers[
        (customers.filed >= "2023-10-01") & (customers.share > 0) & (customers.share <= 1)
    ]
    reports = filings[filings.reporter_cik.isin(customers.reporter_cik)].copy()
    reports = reports.sort_values(["filed", "accession"])
    reports["next_report"] = reports.groupby("reporter_cik").filed.shift(-1).fillna("9999-12-31")
    return customers.merge(
        reports[["reporter_cik", "accession", "next_report"]],
        on=["reporter_cik", "accession"],
        validate="many_to_one",
    )


def network(panel, day, names):
    cutoff = str((day - pd.Timedelta(days=450)).date())
    stamp = str(day.date())
    active = panel[
        (panel.filed < stamp)
        & (panel.filed >= cutoff)
        & (panel.next_report >= stamp)
        & panel.reporter.isin(names)
        & panel.counterparty_ticker.isin(names)
        & (panel.reporter != panel.counterparty_ticker)
    ]
    active = active.sort_values(
        ["reporter", "share", "counterparty_ticker"], ascending=[True, False, True]
    )
    return active.drop_duplicates(["reporter", "counterparty_ticker"])


def supply(edges, names, r5, r10):
    loc = {n: j for j, n in enumerate(names)}
    weights = np.zeros((len(names), len(names)))
    customer = {}
    for e in edges.itertuples():
        weights[loc[e.reporter], loc[e.counterparty_ticker]] = e.share
        customer.setdefault(e.reporter, e.counterparty_ticker)
    mass = weights.sum(axis=1)
    direct = (weights * r5).sum(axis=1)
    # Pass a second shock along two links, without inventing any missing revenue shares.
    indirect = (weights * (weights * r10).sum(axis=1)).sum(axis=1)
    return direct, direct + 0.5 * indirect, direct > mass * r5, customer


def signals(px, dollars, members, panel):
    shared = peer_signals(px, dollars, members)
    data = shared.scores
    names = data.index.tolist()
    x = px[names].to_numpy()
    spy = px.SPY.to_numpy()
    r10 = x[-1] / x[-11] - spy[-1] / spy[-11]
    edges = network(panel, px.index[-1], names)
    direct, customer, behind, dominant = supply(edges, names, shared.relative_five_day, r10)
    data["direct"] = np.where(behind, direct, 0.0)
    data["customer"] = np.where(behind, customer, 0.0)
    data["client"] = [dominant.get(n, "") for n in names]
    data["supplier"] = data.client != ""
    data["bucket"] = pd.qcut(
        pd.Series(shared.returns[-125:-5].std(axis=0), index=names).rank(method="first"), 10, labels=False
    )
    data["driver"] = [
        " ".join(f"{names[j]}@{h}" for j, h, w in zip(js, hs, ws) if w > 0)
        for js, hs, ws in zip(shared.leaders, shared.lags, shared.weights)
    ]
    return data, pd.DataFrame(shared.correlations, index=names, columns=names), edges


def ordered(score):
    return list(score[score > 0].sort_values(ascending=False, kind="stable").index)


def distinct(candidates, data, corr=None):
    picks = []
    clients = set()
    for name in candidates:
        key = data.at[name, "client"]
        if key and key in clients:
            continue
        if corr is not None and picks and corr.loc[name, picks].max() > 0.60:
            continue
        picks.append(name)
        clients.add(key)
    return picks


def selections(data, corr, index, teams):
    ranks = {k: ordered(data[k]) for k in SINGLES}
    for k in ("customer", "direct"):
        ranks[k] = distinct(ranks[k], data)
    if not teams:
        return {k: v[:6] for k, v in ranks.items()}
    picks = []
    for j in range(3):
        k = FAMILIES[(j + index) % 3]
        picks.extend([s for s in ranks[k] if s not in picks][:2])
    votes = data[["peer", "lag"]].rank(pct=True)
    votes["customer"] = 0.5
    eligible = data.supplier
    votes.loc[eligible, "customer"] = data.loc[eligible, "customer"].rank(pct=True)

    def vote(cols):
        nominated = set().union(*(ranks[k][:12] for k in cols))
        return ordered(votes.loc[sorted(nominated), cols].mean(axis=1))

    candidates = vote(FAMILIES)
    return dict(
        split=picks,
        vote=candidates[:6],
        diverse=distinct(candidates, data, corr)[:6],
        two_vote=vote(["peer", "lag"])[:6],
    )


def merger_marks(prices):
    """Estimate the value of the ANSS claim after completion, only for trade accounting."""
    if "ANSS" not in prices or prices.index[-1] != pd.Timestamp("2025-07-18"):
        return prices
    prices = prices.copy()
    mask = (prices.index >= pd.Timestamp("2025-07-17")) & prices.ANSS.isna()
    prices.loc[mask, "ANSS"] = 199.91 + 0.3399 * prices.loc[mask, "SNPS"]
    return prices


def outcomes(op, cl, budget):
    if not op.index.equals(cl.index):
        raise ValueError("Calendar mismatch")
    op, cl = merger_marks(op), merger_marks(cl)
    # Keep missed entries as cash. Carry last mark for terminal gaps and flag estimates.
    entry = op.iloc[0].notna()
    mark = cl.ffill().fillna(op.iloc[0]).fillna(1)
    o = op.fillna(1).to_numpy()
    values = {}
    for label, mult, delay in [("net", 1, False), ("double", 2, False), ("delay", 1, True)]:
        pnl, value, cost = fills(o, mark.to_numpy(), budget, mult=mult, delay=delay)
        valid = cl.iloc[0].notna() if delay else entry
        values[label] = pd.DataFrame(pnl * valid.to_numpy(), index=cl.index, columns=cl.columns)
        if label == "net":
            values["value"] = pd.DataFrame(
                value * entry.to_numpy(), index=cl.index, columns=cl.columns
            )
            values["cost"] = pd.Series(cost, index=cl.columns) * entry
    return values


def run(stage):
    teams = stage == "teams"
    if teams and not (OUT / "singles" / "summary.json").exists():
        raise RuntimeError("Run single strategies first")
    px, op, dollars, members = load("2026-12-11")
    panel = links()
    records = []
    days = []
    coverage = []
    all_edges = []
    for _, bars in px.groupby(px.index.to_period("W-FRI")):
        first, last = bars.index[0], bars.index[-1]
        if first.year < 2025 or first.year != last.year:
            continue
        i = px.index.get_loc(first)
        history = px.iloc[i - 131 : i]
        data, corr, edges = signals(history, dollars.iloc[i - 131 : i], members, panel)
        decision = selections(data, corr, len(coverage), teams)
        names = data.index
        budget = 100 * usd_per_eur(str(first.date()))
        dates = bars.index
        universe = list(names) + ["SPY"]
        fills_by_name = outcomes(op.loc[dates, universe], bars[universe], budget)
        net = fills_by_name["net"]
        # The benchmark owns one SPY position and therefore pays one pair of fees.
        stock_net = net[names]
        matched = stock_net.T.groupby(data.bucket).mean().T
        stamp = last.date()
        all_edges.append(edges.assign(week=stamp))
        coverage.append(
            dict(
                week=stamp,
                signal=history.index[-1].date(),
                eligible=len(names),
                suppliers=int(data.supplier.sum()),
                links=len(edges),
                multihop=int(edges.counterparty_ticker.isin(edges.reporter).sum()),
                missing_entry=int(op.loc[first, names].isna().sum()),
                missing_end=int(bars.loc[last, names].isna().sum()),
            )
        )
        for arm, picks in decision.items():
            if len(picks) < 3:
                picks = []
            n = len(picks)
            frame = pd.DataFrame(index=dates)
            for label in ("net", "double", "delay", "value"):
                frame[label] = fills_by_name[label][picks].sum(axis=1)
            frame["risk"] = matched[data.loc[picks, "bucket"].tolist()].sum(axis=1)
            frame["random"] = stock_net.mean(axis=1) * n
            frame["supplier"] = stock_net.loc[:, data.supplier].mean(axis=1) * n
            frame["spy"] = (
                fills(op.loc[dates, "SPY"].to_numpy(), bars.SPY.to_numpy(), budget * n)[0]
                if n
                else 0
            )
            frame["positions"] = int(op.loc[first, picks].notna().sum())
            frame["week"] = stamp
            frame["strategy"] = arm
            days.append(frame)
            for s in picks:
                records.append(
                    dict(
                        strategy=arm,
                        signal=history.index[-1].date(),
                        entry=first.date(),
                        week=stamp,
                        symbol=s,
                        filled=pd.notna(op.at[first, s]),
                        missing_end=pd.isna(bars.at[last, s]),
                        budget=budget,
                        net=net[s].sum(),
                        cost=fills_by_name["cost"][s],
                        risk=matched[data.at[s, "bucket"]].sum(),
                        **data.loc[s].to_dict(),
                    )
                )
    dest = OUT / stage
    dest.mkdir(exist_ok=True)
    daily = pd.concat(days).rename_axis("date").reset_index()
    trades = pd.DataFrame(records)
    for label, frame in [
        ("daily", daily),
        ("trades", trades),
        ("coverage", pd.DataFrame(coverage)),
        (
            "links",
            pd.concat(all_edges)[
                [
                    "week",
                    "reporter",
                    "counterparty_ticker",
                    "share",
                    "filed",
                    "accession",
                    "filing_url",
                ]
            ],
        ),
    ]:
        frame.to_csv(dest / f"{label}.csv", index=False, float_format="%.10f")
    summarize(dest, daily, trades)


def resample(x):
    rng = np.random.default_rng(SEED)
    starts = rng.integers(len(x), size=(10000, (len(x) + 3) // 4))
    indices = ((starts[:, :, None] + np.arange(4)) % len(x)).reshape(10000, -1)[:, : len(x)]
    return np.asarray(x)[indices].sum(axis=1)


def summarize(dest, daily, trades):
    daily["week"] = daily.week.astype(str)
    trades["week"] = trades.week.astype(str)
    rows = []
    for arm, df in daily.groupby("strategy", sort=False):
        for label in ["2025", "2026", "pooled", "2026-Jun+"]:
            part = (
                df
                if label == "pooled"
                else df[df.week >= "2026-06-01"]
                if label == "2026-Jun+"
                else df[df.week.str.startswith(label)]
            )
            t = trades[(trades.strategy == arm) & trades.week.isin(part.week) & trades.filled]
            assert np.isclose(part.net.sum(), t.net.sum(), atol=1e-6)
            wk = part.groupby("week")[["net", "risk", "random", "spy", "supplier"]].sum()
            excess = wk.net - wk.risk
            lo, hi = np.quantile(resample(excess), [0.025, 0.975])
            rows.append(
                dict(
                    strategy=arm,
                    period=label,
                    net=part.net.sum(),
                    dd=drawdown(part.net),
                    costs=t.cost.sum(),
                    risk=part.risk.sum(),
                    excess=excess.sum(),
                    low=lo,
                    high=hi,
                    random=part.random.sum(),
                    supplier=part.supplier.sum(),
                    spy=part.spy.sum(),
                    double=part.double.sum(),
                    delay=part.delay.sum(),
                    drop5=part.net.sum() - t.net.nlargest(5).sum(),
                    excess_drop5=excess.sum() - excess.nlargest(5).sum(),
                    trades=len(t),
                    names=t.symbol.nunique(),
                    estimated=int(t.missing_end.sum()),
                    active=int((part.positions > 0).sum()),
                    three=int((part.positions >= 3).sum()),
                    sessions=len(part),
                    exposure=part.value.mean(),
                    weeks=len(wk),
                    traded=int((wk.net != 0).sum()),
                    wins=int((wk.net > 0).sum()),
                    best=wk.net.max(),
                    worst=wk.net.min(),
                )
            )
    summary = pd.DataFrame(rows).round(2)
    summary.to_csv(dest / "summary.csv", index=False)
    summary.to_json(dest / "summary.json", orient="records", indent=2)
    print(
        summary[
            [
                "strategy",
                "period",
                "net",
                "dd",
                "risk",
                "double",
                "delay",
                "drop5",
                "estimated",
                "trades",
                "active",
                "exposure",
            ]
        ].to_string(index=False)
    )


def interactions(pnl):
    """Paired differences between existing arms, without searching for new weights."""
    rows = []
    for label, frame in [
        ("pooled", pnl),
        ("2025", pnl.loc["2025-01-01":"2025-12-31"]),
        ("2026", pnl.loc["2026-01-01":]),
        ("2026-Jun+", pnl.loc["2026-06-01":]),
    ]:
        for arm, control in [
            ("customer", "direct"),
            ("two_vote", "peer"),
            ("two_vote", "lag"),
            ("vote", "two_vote"),
            ("diverse", "vote"),
            ("vote", "split"),
        ]:
            diff = frame[arm] - frame[control]
            low, high = np.quantile(resample(diff), [0.025, 0.975])
            rows.append(
                dict(
                    period=label,
                    strategy=arm,
                    control=control,
                    change=diff.sum(),
                    low=low,
                    high=high,
                    improved_weeks=int((diff > 1e-7).sum()),
                    worse_weeks=int((diff < -1e-7).sum()),
                    weeks=len(diff),
                    without_best_two=diff.sum() - diff.nlargest(2).sum(),
                )
            )
    return pd.DataFrame(rows).round(2)


def report():
    def read(name):
        return pd.concat(
            [pd.read_csv(OUT / k / f"{name}.csv") for k in ("singles", "teams")], ignore_index=True
        )

    daily = read("daily")
    trades = read("trades")
    summarize(OUT, daily, trades)
    wk = daily.groupby(["week", "strategy"])[["net", "risk"]].sum()
    pnl = wk.net.unstack()
    interactions(pnl).to_csv(OUT / "interactions.csv", index=False)
    pnl.to_csv(OUT / "weekly.csv")
    pnl.groupby(pnl.index.str[:7]).sum().to_csv(OUT / "monthly.csv")
    pnl[FAMILIES].corr().to_csv(OUT / "correlations.csv")
    excess = (wk.net - wk.risk).unstack()
    old = (
        pd.concat(
            [pd.read_csv(OUT.parent / "ql-cycle-002" / k / "weeks.csv") for k in ("recent", "last")]
        )
        .set_index("week")
        .loc[pnl.index, "held"]
    )
    results = []
    for period, values in [
        ("pooled", pnl),
        ("2025", pnl.loc["2025-01-01":"2025-12-31"]),
        ("2026", pnl.loc["2026-01-01":]),
    ]:
        x = excess.loc[values.index]
        boot = resample(x)
        dev = boot - x.sum().to_numpy()
        sd = dev.std(axis=0)
        # One-sided simultaneous lower bounds across all eight tested portfolios.
        crit = np.quantile((dev / sd).max(axis=1), 0.95)
        for arm in values:
            diff = values[arm] - values.split
            low, high = np.quantile(resample(diff), [0.025, 0.975])
            results.append(
                dict(
                    strategy=arm,
                    period=period,
                    excess=x[arm].sum(),
                    simultaneous_lower=x[arm].sum() - crit * sd[x.columns.get_loc(arm)],
                    against_split=diff.sum(),
                    low=low,
                    high=high,
                    previous_pairs=old.loc[values.index].sum(),
                    vs_previous=(values[arm] - old.loc[values.index]).sum(),
                )
            )
    result = pd.DataFrame(results).round(2)
    result.to_csv(OUT / "comparisons.csv", index=False)
    print(result.to_string(index=False))


def substitute(base, peers):
    if len(base) != 6:
        return base
    keep = base[:4]
    extra = [s for s in dict.fromkeys(peers[:6]) if s not in keep]
    return keep + extra[:2] if len(extra) >= 2 else base


def overlay():
    """One post-hoc substitution. Rebuild both selections using trailing data only."""
    px, op, dollars, members = load("2026-12-11")
    old = pd.concat(
        [pd.read_csv(OUT.parent / "ql-cycle-002" / k / "weeks.csv") for k in ("recent", "last")]
    ).set_index("week")
    peers = pd.read_csv(
        OUT / "singles/trades.csv",
        usecols=["strategy", "signal", "week", "symbol"],
        keep_default_na=False,
    ).query("strategy == 'peer'")
    weeks = pd.read_csv(OUT / "singles/coverage.csv").week
    daily = []
    ledger = []
    for _, bars in px.groupby(px.index.to_period("W-FRI")):
        first, last = bars.index[0], bars.index[-1]
        stamp = str(last.date())
        if stamp not in weeks.values:
            continue
        i = px.index.get_loc(first)
        pairs, *_ = choose(px.iloc[i - 64 : i], dollars.iloc[i - 64 : i], members)
        base = [name for pair in pairs for name in pair[:2]] if len(pairs) >= 2 else []
        candidates = peers[peers.week == stamp]
        assert (candidates.signal == str(px.index[i - 1].date())).all()
        hybrid = substitute(base, candidates.symbol.tolist())
        budget = 100 * usd_per_eur(str(first.date()))
        names = sorted(set(base + hybrid))
        opening = op.loc[bars.index, names]
        assert opening.iloc[0].notna().all() and bars[names].notna().all().all()
        values = outcomes(opening, bars[names], budget)
        for arm, picks in [("scheduled", base), ("hybrid", hybrid)]:
            frame = pd.DataFrame(
                {k: values[k][picks].sum(axis=1) for k in ["net", "double", "delay", "value"]},
                index=bars.index,
            )
            if arm == "scheduled":
                np.testing.assert_allclose(frame.net.sum(), old.at[stamp, "held"], atol=1e-6)
            daily.append(frame.assign(strategy=arm, week=stamp, positions=len(picks)))
            for name in picks:
                ledger.append(
                    dict(
                        strategy=arm,
                        week=stamp,
                        symbol=name,
                        net=values["net"][name].sum(),
                        cost=values["cost"][name],
                        budget=budget,
                        original=name in base,
                    )
                )
    days = pd.concat(daily).rename_axis("date").reset_index()
    trades = pd.DataFrame(ledger)
    assert days.week.nunique() == len(weeks)
    days.to_csv(OUT / "overlay_daily.csv", index=False)
    trades.to_csv(OUT / "overlay_trades.csv", index=False)
    rows = []
    for period in ["2025", "2026", "pooled", "2026-Jun+"]:
        part = (
            days
            if period == "pooled"
            else days[days.week >= "2026-06-01"]
            if period == "2026-Jun+"
            else days[days.week.str.startswith(period)]
        )
        pnl = part.groupby(["week", "strategy"]).net.sum().unstack()
        diff = pnl.hybrid - pnl.scheduled
        low, high = np.quantile(resample(diff), [0.025, 0.975])
        for arm, df in part.groupby("strategy"):
            t = trades[(trades.strategy == arm) & trades.week.isin(df.week)]
            rows.append(
                dict(
                    strategy=arm,
                    period=period,
                    net=df.net.sum(),
                    dd=drawdown(df.net),
                    double=df.double.sum(),
                    delay=df.delay.sum(),
                    drop5=df.net.sum() - t.net.nlargest(5).sum(),
                    costs=t.cost.sum(),
                    trades=len(t),
                    active=int((df.positions > 0).sum()),
                    exposure=df.value.mean(),
                    replaced=int((~t.original).sum()),
                    hybrid_diff=diff.sum(),
                    low=low,
                    high=high,
                )
            )
    summary = pd.DataFrame(rows).round(2)
    summary.to_csv(OUT / "overlay.csv", index=False)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["singles", "teams", "report", "overlay"])
    stage = parser.parse_args().stage
    if stage == "report":
        report()
    elif stage == "overlay":
        overlay()
    else:
        run(stage)
