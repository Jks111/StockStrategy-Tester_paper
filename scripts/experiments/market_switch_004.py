"""Offline research only. Run after cycles 002 and 003."""

import numpy as np
import pandas as pd
from peer_network_003 import OUT as PREV
from peer_network_003 import resample
from weekly_peers_002 import check, drawdown, fills, load

from quantlab.strategies.weekly_peers import EXCLUDE

OUT = PREV.parent / "ql-cycle-004"
HASHES = {
    "overlay_daily.csv": "0be60a162baa374586c90a2f3d137019812d562fa758e6baa358e6ceb712cefb",
    "overlay_trades.csv": "8c7d4f8f17b27d8e0dd57f1a13f350dbc58a990fdbd8f14dc0b95bad83c385f8",
    "teams/daily.csv": "4c907d8b0d68fa2129bb5c33c5280f3dc2ad81cc9c34fbb0f45e4bb97226df58",
    "teams/trades.csv": "f6dd7b90d1939753dcd16cd93c36d327e93f332df32f612f0ff8af02ebb28ed5",
    "teams/coverage.csv": "e8ef8e208ab7fd53c94716fbfed19dab89f6c29223b034c87420f98760102743",
    "../ql-cycle-002/recent/weeks.csv": "d6829c8e12b7493d605f5d31ff07eca2d4679c555d5d2c0c427d104b128c3a10",
    "../ql-cycle-002/last/weeks.csv": "60adead3b14808b6b76e7f531cd130c7a9fa91327b854298e02b8cf4783a8a95",
}
FEATURES = ["trend", "vol_ratio", "breadth", "rotation", "dispersion"]
RULES = ["stress", "rotation", "breadth", "recent", "probability", "dollars"]
MODELS = RULES[-2:]


def read(key):
    return pd.read_csv(check(PREV / key, HASHES[key]), keep_default_na=False)


def market(px, dollars, members):
    if len(px) != 61 or not px.index.equals(dollars.index):
        raise ValueError("61 aligned sessions required")
    active = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    valid = (px.gt(0) & dollars.gt(0)).all() & (dollars.tail(20).median() > 20e6)
    names = sorted(set(active.ticker).intersection(valid.index[valid]) - EXCLUDE - {"SPY"})
    x = px[names]
    spy = px.SPY
    r = spy.pct_change().dropna()
    latest = x.iloc[-1] / x.iloc[-6] - 1
    earlier = x.iloc[-6] / x.iloc[-11] - 1
    return dict(
        trend=spy.iloc[-1] / spy.iloc[-21] - 1,
        vol_ratio=r.tail(20).std() / r.std(),
        breadth=(x.iloc[-1] > x.tail(20).mean()).mean(),
        rotation=latest.rank().corr(earlier.rank()),
        dispersion=latest.std(),
        eligible=len(names),
        volatility=r.tail(20).std() * np.sqrt(252),
    )


def predict(train, y, current):
    """Fit on realized spreads only. Return probability of voting winning and forecast USD."""
    if len(train) < 20 or len(y) != len(train):
        raise ValueError("Insufficient or misaligned labels")
    mean = train.mean(axis=0)
    scale = np.maximum(train.std(axis=0), 1e-10)
    x = np.column_stack([np.ones(len(y)), np.clip((train - mean) / scale, -3, 3)])
    z = np.r_[1.0, np.clip((current - mean) / scale, -3, 3)]
    penalty = np.eye(x.shape[1])
    penalty[0, 0] = 0
    beta = np.linalg.solve(x.T @ x + 20 * penalty, x.T @ y)
    label = (y > 0).astype(float)
    if label.min() == label.max():
        return float(label[0]), z @ beta
    b = np.zeros(x.shape[1])
    for _ in range(40):
        p = 1 / (1 + np.exp(-x @ b))
        step = np.linalg.solve(
            x.T @ (x * (p * (1 - p))[:, None]) + 5 * penalty, x.T @ (label - p) - 5 * penalty @ b
        )
        b += step
        if np.max(np.abs(step)) < 1e-10:
            break
    return 1 / (1 + np.exp(-z @ b)), z @ beta


def forecast(f, spread):
    if (
        not f.index.equals(spread.index)
        or not f.index.is_monotonic_increasing
        or not f.index.is_unique
    ):
        raise ValueError("Chronological labels required")
    scores = pd.DataFrame(index=f.index)
    scores["recent"] = spread.shift().rolling(4).sum()
    scores["prior_probability"] = (spread > 0).astype(float).shift().expanding(20).mean()
    x = f[FEATURES].to_numpy()
    y = spread.to_numpy()
    scores[MODELS + ["fixed_probability", "fixed_dollars"]] = np.nan
    split = sum(f.index < "2026")
    for i in range(20, len(x)):
        scores.loc[f.index[i], MODELS] = predict(x[:i], y[:i], x[i])
        if i >= split and split >= 20:
            scores.loc[f.index[i], ["fixed_probability", "fixed_dollars"]] = predict(
                x[:split], y[:split], x[i]
            )
    use = pd.DataFrame(index=f.index)
    use["pairs"] = False
    use["vote"] = True
    use["stress"] = (f.trend < 0) & (f.vol_ratio > 1)
    use["rotation"] = f.rotation < 0
    use["breadth"] = f.breadth < 0.5
    use["recent"] = scores.recent > 0
    for prefix in ("", "fixed_"):
        use[prefix + "probability"] = scores[prefix + "probability"] > 0.5
        use[prefix + "dollars"] = scores[prefix + "dollars"] > 0
    return use, scores


def inputs():
    px, op, dollars, members = load("2026-12-11")
    cov = read("teams/coverage.csv").set_index("week")
    old = (
        pd.concat([read(f"../ql-cycle-002/{s}/weeks.csv") for s in ("recent", "last")])
        .set_index("week")
        .loc[cov.index]
    )
    paths = {}
    ledgers = {}
    weekly = {}
    for arm, k, d, t in [
        ("pairs", "scheduled", "overlay_daily.csv", "overlay_trades.csv"),
        ("vote", "two_vote", "teams/daily.csv", "teams/trades.csv"),
    ]:
        df = read(d).query("strategy==@k").set_index("date").sort_index()
        tr = read(t).query("strategy==@k").copy()
        wk = df.groupby("week")[["net", "double", "delay"]].sum()
        pd.testing.assert_index_equal(wk.index, cov.index)
        wk["risk"] = old.held_match if arm == "pairs" else df.groupby("week").risk.sum()
        wk["cost"] = tr.groupby("week").cost.sum()
        wk["entry"] = df.reset_index().groupby("week").date.min()
        wk["first"] = df.groupby("week").net.first()
        wk["slots"] = tr.groupby("week").size()
        np.testing.assert_allclose(wk.net, tr.groupby("week").net.sum(), atol=1e-6)
        assert not tr.duplicated(["week", "symbol"]).any() and wk.slots.between(4, 6).all()
        paths[arm] = df
        ledgers[arm] = tr[["week", "symbol", "budget", "cost", "net"]].assign(arm=arm)
        weekly[arm] = wk
    pd.testing.assert_series_equal(paths["pairs"].week, paths["vote"].week)
    pd.testing.assert_series_equal(weekly["pairs"].entry, weekly["vote"].entry)
    np.testing.assert_allclose(weekly["pairs"].net, old.held, atol=1e-6)
    rows = []
    for week, stamp in cov.signal.items():
        i = px.index.get_loc(pd.Timestamp(stamp))
        entry = weekly["pairs"].at[week, "entry"]
        assert str(px.index[i + 1].date()) == entry
        x = market(px.iloc[i - 60 : i + 1], dollars.iloc[i - 60 : i + 1], members)
        assert x["eligible"] > 300
        rows.append(dict(week=week, signal=stamp, entry=entry, **x))
        for arm, tr in ledgers.items():
            batch = tr[tr.week == week]
            names = batch.symbol.tolist()
            cl = px.loc[entry:week, names]
            opening = op.loc[entry:week, names]
            budget = batch.budget.to_numpy()
            pnl = fills(opening.to_numpy(), cl.to_numpy(), budget)[0]
            np.testing.assert_allclose(pnl.sum(axis=0), batch.net, atol=1e-6)
            np.testing.assert_allclose(
                pnl.sum(axis=1), paths[arm].loc[entry:week, "net"], atol=1e-6
            )
            weekly[arm].loc[week, "spy"] = fills(
                op.loc[entry:week, "SPY"].values, px.loc[entry:week, "SPY"].values, budget.sum()
            )[0].sum()
    f = pd.DataFrame(rows).set_index("week")
    assert (f.signal.iloc[1:].values >= f.index[:-1].values).all() and np.isfinite(
        f[FEATURES]
    ).all().all()
    return f, paths, weekly, pd.concat(ledgers.values(), ignore_index=True)


def bounds(gains):
    draws = resample(gains)
    dev = draws - gains.sum().values
    sd = dev.std(axis=0)
    crit = np.quantile((dev / np.maximum(sd, 1e-10)).max(axis=1), 0.95)
    return pd.DataFrame(
        dict(
            low=np.quantile(draws, 0.025, axis=0),
            high=np.quantile(draws, 0.975, axis=0),
            simultaneous=gains.sum().values - crit * sd,
        ),
        index=gains.columns,
    )


def short_history(spreads):
    """Recreate the four-week rule on each row, keeping the decision week out."""
    selected = np.zeros(spreads.shape, dtype=bool)
    windows = np.lib.stride_tricks.sliding_window_view(spreads, 4, axis=1)
    selected[:, 4:] = windows[:, :-1].sum(axis=-1) > 0
    return selected


def diagnostics(f, a, b, use, trades):
    # Shuffle only within calendar years. Replay the decision after each shuffle.
    rng = np.random.default_rng(20261213)
    gap = (b.net - a.net).to_numpy()
    simulated = np.tile(gap, (10000, 1))
    idx = f.index
    for year in ["2025", "2026"]:
        mask = idx.str.startswith(year)
        simulated[:, mask] = rng.permuted(simulated[:, mask], axis=1)
    gains = simulated * short_history(simulated)
    actual = gap * short_history(gap[None, :])[0]
    np.testing.assert_array_equal(short_history(gap[None, :])[0], use.recent)
    null = []
    stress = []
    for mode in ("net", "double", "delay"):
        spread = b[mode] - a[mode]
        changed = forecast(f, spread)[0]
        for period, mask in [
            ("2025", idx < "2026"),
            ("2026", idx >= "2026"),
            ("pooled", idx >= "2025"),
        ]:
            if mode == "net":
                sample = gains[:, mask].sum(axis=1)
                obs = actual[mask].sum()
                null.append(
                    dict(
                        period=period,
                        observed=obs,
                        median=np.median(sample),
                        p95=np.quantile(sample, 0.95),
                        fraction_at_least=(1 + (sample >= obs - 1e-8).sum()) / (len(sample) + 1),
                    )
                )
            for rule in RULES:
                choice = changed.loc[mask, rule]
                result = b.loc[mask, mode].where(choice, a.loc[mask, mode])
                stress.append(
                    dict(
                        period=period,
                        mode=mode,
                        rule=rule,
                        net=result.sum(),
                        gain=result.sum() - a.loc[mask, mode].sum(),
                        different_weeks=(choice != use.loc[mask, rule]).sum(),
                    )
                )
    pd.DataFrame(null).to_csv(OUT / "shuffle.csv", index=False)
    pd.DataFrame(stress).to_csv(OUT / "feedback.csv", index=False)
    vote = read("teams/trades.csv").query("strategy=='two_vote'")
    vote.groupby([vote.week.str[:4].rename("year"), (vote.bucket >= 8).rename("top_quintile")]).agg(
        slots=("net", "size"), net=("net", "sum"), matched=("risk", "sum")
    ).to_csv(OUT / "volatility.csv")
    spring = trades[trades.week.str[5:7].isin(["04", "05"])]
    spring.groupby(["arm", spring.week.str[:4].rename("year"), "symbol"]).net.agg(
        ["sum", "size"]
    ).to_csv(OUT / "spring.csv")


def run():
    f, paths, weekly, trades = inputs()
    a, b = weekly["pairs"], weekly["vote"]
    gap = b.net - a.net
    use, scores = forecast(f, gap)
    OUT.mkdir(exist_ok=True)
    diagnostics(f, a, b, use, trades)
    f.join(scores.add_prefix("score_")).join(use.add_prefix("use_vote_")).join(
        a.net.rename("pairs")
    ).join(b.net.rename("vote")).to_csv(OUT / "decisions.csv")
    pd.concat(weekly, names=["strategy"]).to_csv(OUT / "arms.csv")
    pnl = use.mul(gap, axis=0).add(a.net, axis=0)
    pnl.loc[pnl.index < "2026", ["fixed_probability", "fixed_dollars"]] = np.nan
    pnl.to_csv(OUT / "weekly.csv")
    pnl.groupby(pnl.index.str[:7]).sum(min_count=1).to_csv(OUT / "months.csv")
    trades.groupby(["arm", trades.week.str[:4].rename("year"), "symbol"]).net.agg(
        ["sum", "size"]
    ).to_csv(OUT / "stocks.csv")
    rows = []
    diag = []
    attribution = []
    conditions = []
    idx = f.index
    for label, dates in [
        ("2025", idx[idx < "2026"]),
        ("2026", idx[idx >= "2026"]),
        ("pooled", idx),
        ("Jun26+", idx[idx >= "2026-06-01"]),
        ("first49_25", idx[:49]),
    ]:
        gains = pnl.loc[dates, RULES].sub(a.net.loc[dates], axis=0)
        ci = bounds(gains)
        ref = a.net.loc[dates]
        diff = gap.loc[dates]
        for col in FEATURES + ["volatility"]:
            v = f.loc[dates, col]
            conditions.append(
                dict(
                    period=label,
                    feature=col,
                    mean=v.mean(),
                    median=v.median(),
                    corr_gap=v.corr(diff),
                    corr_winner=v.corr((diff > 0).astype(int)),
                )
            )
        for arm, w in weekly.items():
            cut = w.loc[dates]
            t = trades[(trades.arm == arm) & trades.week.isin(dates)]
            attribution.append(
                dict(
                    period=label,
                    arm=arm,
                    first_day=cut["first"].sum(),
                    later=(cut.net - cut["first"]).sum(),
                    matched=cut.risk.sum(),
                    selection=(cut.net - cut.risk).sum(),
                    spy=cut.spy.sum(),
                    net=cut.net.sum(),
                    net_ex_best5_weeks=cut.net.sum() - cut.net.nlargest(5).sum(),
                    ex_top5_names=cut.net.sum() - t.groupby("symbol").net.sum().nlargest(5).sum(),
                    ex_apr_may=cut.loc[~cut.index.str[5:7].isin(["04", "05"]), "net"].sum(),
                    fixed_usd=((t.net + 0.02) * 110 / t.budget - 0.02).sum(),
                )
            )
        for rule in use:
            if rule.startswith("fixed_") and label not in ("2026", "Jun26+"):
                continue
            sel = use.loc[dates, rule]
            wk = b.loc[dates].where(sel, a.loc[dates], axis=0)
            net = wk.net.sum()
            gain = wk.net - ref
            path = paths["pairs"]
            path = path[path.week.isin(dates)]
            alt = paths["vote"].loc[path.index, path.columns]
            days = alt.where(path.week.map(sel), path, axis=0)
            np.testing.assert_allclose(days.net.sum(), net, atol=1e-6)
            picks = trades[trades.week.isin(dates)]
            picks = picks[picks.arm.eq(picks.week.map(sel.map({True: "vote", False: "pairs"})))]
            np.testing.assert_allclose(picks.net.sum(), net, atol=1e-6)
            other = wk[["double", "delay"]].sum() - a.loc[dates, ["double", "delay"]].sum()
            rand = sum(
                ref.loc[g].sum() + sel.loc[g].mean() * diff.loc[g].sum()
                for g in dates.groupby(dates.str[:4]).values()
            )
            rows.append(
                dict(
                    rule=rule,
                    period=label,
                    weeks=len(sel),
                    vote_weeks=int(sel.sum()),
                    changes=int((sel.values[1:] != sel.values[:-1]).sum()),
                    correct=int((sel == (diff > 0)).sum()),
                    vote_wins=int((sel & (diff > 0)).sum()),
                    net=net,
                    dd=drawdown(days.net),
                    gain=gain.sum(),
                    vs_random=net - rand,
                    matched=wk.risk.sum(),
                    double=wk.double.sum(),
                    double_gain=other.double,
                    delay=wk.delay.sum(),
                    delay_gain=other.delay,
                    ex_two_gain=gain.sum() - gain.clip(lower=0).nlargest(2).sum(),
                    drop5=net - picks.net.nlargest(5).sum(),
                    costs=wk.cost.sum(),
                    trades=len(picks),
                    days=int((days.positions > 0).sum()),
                    exposure=days.value.mean(),
                    **(ci.loc[rule].to_dict() if rule in RULES else {}),
                )
            )
        for model in ["probability", "fixed_probability"]:
            p = scores.loc[dates, model].dropna()
            if p.empty or (model.startswith("fixed") and label == "pooled"):
                continue
            actual = (diff.loc[p.index] > 0).astype(float)
            prior = (
                scores.loc[p.index, "prior_probability"]
                if model == "probability"
                else (gap.loc[gap.index < "2026"] > 0).mean()
            )
            diag.append(
                dict(
                    period=label,
                    model=model,
                    n=len(p),
                    brier=((actual - p) ** 2).mean(),
                    prior_brier=((actual - prior) ** 2).mean(),
                    correct=((p > 0.5) == actual).sum(),
                    pairs_correct=(actual == 0).sum(),
                )
            )
    for name, records in [
        ("summary", rows),
        ("probability", diag),
        ("attribution", attribution),
        ("conditions", conditions),
    ]:
        pd.DataFrame(records).round(6).to_csv(OUT / f"{name}.csv", index=False)
    print(
        pd.DataFrame(rows)
        .query("period in ['2025','2026','pooled']")[
            [
                "rule",
                "period",
                "vote_weeks",
                "correct",
                "net",
                "dd",
                "gain",
                "vs_random",
                "ex_two_gain",
                "delay_gain",
                "double_gain",
            ]
        ]
        .round(2)
        .to_string(index=False)
    )


if __name__ == "__main__":
    run()
