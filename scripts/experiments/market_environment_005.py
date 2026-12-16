"""Simulation only. Early switching on the identical frozen cycle 004 portfolios."""

import numpy as np
import pandas as pd
from market_switch_004 import OUT as PREVIOUS
from market_switch_004 import bounds, inputs
from weekly_peers_002 import check, drawdown, load

from quantlab.strategies.weekly_peers import EXCLUDE

OUT = PREVIOUS.parent / "ql-cycle-005"
HASH = "e8a22d8c026647231091e4d919a78f754cc17f3a8226d7da41afe3a0152bdadb"
RULES = ["environment", "fast", "unanimous", "expiry"]


def market_votes(px, dollars, members):
    if len(px) != 61 or not px.index.equals(dollars.index):
        raise ValueError("61 trailing sessions required")
    cohort = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    valid = (px.gt(0) & dollars.gt(0)).all() & (dollars.tail(20).median() > 20e6)
    names = sorted(set(cohort.ticker).intersection(valid.index[valid]) - EXCLUDE - {"SPY"})
    x = px[names]
    prior = x.iloc[-6] / x.iloc[-11] - 1
    now = x.iloc[-1] / x.iloc[-6] - 1
    n = len(names) // 10
    leaders = prior.nlargest(n).index
    laggards = prior.nsmallest(n).index
    rotation = now[laggards].mean() - now[leaders].mean()
    vol = dollars[leaders]
    high = leaders[vol.iloc[-10:-5].mean() > vol.iloc[-30:-10].median()]
    win = (now[high] > px.SPY.iloc[-1] / px.SPY.iloc[-6] - 1).mean() if len(high) >= 10 else 0.5
    return dict(rotation=rotation, high_volume_leaders=len(high), failure=0.5 - win)


def features(f, trades):
    px, op, dollars, members = load("2026-12-11")
    rows = []
    for week, stamp in f.signal.items():
        i = px.index.get_loc(pd.Timestamp(stamp))
        m = market_votes(px.iloc[i - 60 : i + 1], dollars.iloc[i - 60 : i + 1], members)
        tickers = trades[trades.week == week]
        # Realized breadth is shifted below before it can enter any decision.
        for mode, opening in [("open", op), ("close", px)]:
            rel = px.loc[week] / opening.loc[f.at[week, "entry"]]
            beats = rel > rel.SPY
            rates = {arm: beats[t.symbol].mean() for arm, t in tickers.groupby("arm")}
            m[mode] = rates["vote"] - rates["pairs"]
        rows.append(m)
    result = pd.DataFrame(rows, index=f.index)
    result[["open", "close"]] = result[["open", "close"]].shift(1).fillna(0)
    return result


def decide(delta, signals):
    if not delta.index.equals(signals.index) or not delta.index.is_monotonic_increasing:
        raise ValueError("Misaligned features")
    history = delta.shift(1)
    slow = history.rolling(4).sum()
    base = slow > 0
    use = pd.DataFrame({"four": base})
    for length, minimum, name in [
        (2, 2, "environment"),
        (2, 0, "fast"),
        (2, 3, "unanimous"),
        (3, 2, "expiry"),
    ]:
        faster = history.rolling(length).sum()
        votes = np.sign(signals).eq(np.sign(faster), axis=0).sum(axis=1)
        trigger = slow.notna() & faster.ne(0) & (votes >= minimum)
        use[name] = base.where(~trigger, faster > 0)
    return use


def run():
    f, paths, w, trades = inputs()
    a, b = w["pairs"], w["vote"]
    indicators = features(f, trades)
    previous = pd.read_csv(check(PREVIOUS / "weekly.csv", HASH), index_col="week")
    calls = {}
    pnl = {}
    for mode in ["net", "double", "delay"]:
        signals = indicators[["rotation", "failure", "close" if mode == "delay" else "open"]]
        gap = b[mode] - a[mode]
        calls[mode] = decide(gap, signals)
        pnl[mode] = calls[mode].mul(gap, axis=0).add(a[mode], axis=0)
    np.testing.assert_allclose(previous.recent, pnl["net"].four, atol=1e-6)
    use = calls["net"]
    net = pnl["net"]
    OUT.mkdir(exist_ok=True)
    f[["signal", "entry"]].join(indicators).join(use.add_prefix("vote_")).join(net).to_csv(
        OUT / "decisions.csv"
    )
    net.groupby(net.index.str[:7]).sum().to_csv(OUT / "monthly.csv")
    rows = []
    events = []
    for rule in RULES:
        for i in np.flatnonzero(use[rule] != use.four):
            wk = f.index[i]
            events.append(
                dict(
                    rule=rule,
                    week=wk,
                    signal=f.at[wk, "signal"],
                    to="vote" if use.at[wk, rule] else "pairs",
                    next_agrees=use.four.iloc[i + 1] == use.at[wk, rule]
                    if i + 1 < len(f)
                    else None,
                    gain=net.at[wk, rule] - net.at[wk, "four"],
                )
            )
    pd.DataFrame(events).to_csv(OUT / "overrides.csv", index=False)
    idx = f.index
    for period, dates in [
        ("2025", idx[idx < "2026"]),
        ("2026", idx[idx >= "2026"]),
        ("pooled", idx),
        ("June26+", idx[idx >= "2026-06-01"]),
    ]:
        gains = net.loc[dates, RULES].sub(net.four.loc[dates], axis=0)
        ci = bounds(gains)
        for rule in use:
            chosen = use.loc[dates, rule]
            left = paths["pairs"]
            left = left[left.week.isin(dates)]
            daily = (
                paths["vote"]
                .loc[left.index, left.columns]
                .where(left.week.map(chosen), left, axis=0)
            )
            slots = trades[trades.week.isin(dates)]
            held = slots[slots.arm.eq(slots.week.map(chosen.map({True: "vote", False: "pairs"})))]
            total = net.loc[dates, rule].sum()
            np.testing.assert_allclose([daily.net.sum(), held.net.sum()], total, atol=1e-6)
            gain = net.loc[dates, rule] - net.four.loc[dates]
            override = chosen != use.four.loc[dates]
            earlier = override & (chosen == use.four.loc[dates].shift(-1))
            rows.append(
                dict(
                    rule=rule,
                    period=period,
                    net=total,
                    dd=drawdown(daily.net),
                    gain=gain.sum(),
                    overrides=override.sum(),
                    wins=(gain > 0).sum(),
                    early=earlier.sum(),
                    early_gain=gain[earlier].sum(),
                    vote=chosen.sum(),
                    changes=int((chosen.values[1:] != chosen.values[:-1]).sum()),
                    double=pnl["double"].loc[dates, rule].sum(),
                    delay=pnl["delay"].loc[dates, rule].sum(),
                    ex_two_gain=gain.sum() - gain.clip(lower=0).nlargest(2).sum(),
                    costs=held.cost.sum(),
                    trades=len(held),
                    days=(daily.positions > 0).sum(),
                    exposure=daily.value.mean(),
                    matched=b.risk.loc[dates].where(chosen, a.risk.loc[dates]).sum(),
                    **(ci.loc[rule].to_dict() if rule in RULES else {}),
                )
            )
    report = pd.DataFrame(rows).round(2)
    report.to_csv(OUT / "summary.csv", index=False)
    print(report.to_string(index=False))


if __name__ == "__main__":
    run()
