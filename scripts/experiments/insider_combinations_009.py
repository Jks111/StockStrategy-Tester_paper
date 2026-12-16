"""Cycle 009. Offline comparisons on archived prices and as-filed Form 4 rows."""

import argparse
import hashlib
import itertools
import json
import urllib.request
import zipfile
from pathlib import Path

import insider_recovery_008 as old
import numpy as np
import pandas as pd

from quantlab.capital import CAPITAL_USD
from quantlab.data.providers import credentials

OUT = old.OUT.parent / "ql-cycle-009"
SOURCES = {
    "2024q4_form345.zip": (
        "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/2024q4_form345.zip",
        "44763a00aa8a2077747bc015f12c6a4c09ba7cae4a2d031bf24398f9db9e52f3",
    ),
    "2025-sectors.csv": (
        "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/f455575f4e89aebf51dab5c91a470b41b68a4234/data/constituents.csv",
        "a4d79622abaec0ccae95fc078e30338ad0d7aa6e0a070c5fc94302301957635e",
    ),
    "2026-sectors.csv": (
        "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/b61fb6f07286691ee86971cab9956182094aca1f/data/constituents.csv",
        "493d7648fb12515727942f66137d84f1e34e63e8043aa14e0d7c042a7a599873",
    ),
}
INPUTS = {
    "signals.csv": "9d84fe0a9f92434f5d9608edf676596a714a77ee1932713d60c6f4108f2ee91c",
    "purchases.csv": "b983b0514de03b709ef7be958c6182e13c6ab43b013cd59ec04d119715636db6",
}


def setup(fetch):
    OUT.mkdir(exist_ok=True, parents=True)
    for name, (url, digest) in SOURCES.items():
        path = OUT / name
        if not path.exists() and fetch:
            agent = (
                credentials()["SEC_USER_AGENT"] if name.endswith(".zip") else "QuantLab-research"
            )
            with urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": agent}), timeout=45
            ) as f:
                data = f.read()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unverified data for {name}")
            path.write_bytes(data)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(name)
    for name, digest in INPUTS.items():
        if hashlib.sha256((old.OUT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(name)


def ownership(group):
    # Reject mixed transaction types or classes. A multi-row purchase may
    # repeat the final balance, or give successive post-transaction balances.
    if (
        not (
            group.TRANS_CODE.eq("P")
            & group.TRANS_ACQUIRED_DISP_CD.eq("A")
            & group.EQUITY_SWAP_INVOLVED.eq("0")
        ).all()
        or group.SECURITY_TITLE.nunique() != 1
    ):
        return np.nan, np.nan
    rows = group.sort_values("NONDERIV_TRANS_SK")
    amounts = pd.to_numeric(rows.TRANS_SHARES, errors="coerce").to_numpy(float)
    balances = pd.to_numeric(rows.SHRS_OWND_FOLWNG_TRANS, errors="coerce").to_numpy(float)
    if not (np.isfinite(balances).all() and (amounts > 0).all()):
        return np.nan, np.nan
    prior = balances.max() - amounts.sum()
    if prior < 0 or not (
        np.allclose(balances, balances.max(), rtol=0, atol=0.001)
        or np.allclose(balances, prior + amounts.cumsum(), rtol=0, atol=0.001)
    ):
        return np.nan, np.nan
    return prior, amounts.sum()


def holdings(events):
    values = {}
    for quarter in old.HASHES:
        with zipfile.ZipFile(old.archive(quarter, False)) as z:
            tx = old.read_table(
                z,
                "NONDERIV_TRANS",
                "NONDERIV_TRANS_SK TRANS_CODE DIRECT_INDIRECT_OWNERSHIP "
                "TRANS_ACQUIRED_DISP_CD SECURITY_TITLE TRANS_SHARES SHRS_OWND_FOLWNG_TRANS "
                "EQUITY_SWAP_INVOLVED",
            )
        subset = tx[
            tx.ACCESSION_NUMBER.isin(events.accession) & tx.DIRECT_INDIRECT_OWNERSHIP.eq("D")
        ]
        for acc, rows in subset.groupby("ACCESSION_NUMBER"):
            values[acc] = ownership(rows)
    return values


def buyers(issuer_events, day):
    current = issuer_events[issuer_events.observable.between(day - 19, day)]
    return current.RPTOWNERCIK.nunique()


def sectors(year):
    data = pd.read_csv(OUT / f"{year}-sectors.csv")
    data.Symbol = data.Symbol.str.replace(".", "-", regex=False)
    return data.set_index("CIK")["GICS Sector"].to_dict(), data.set_index("Symbol")[
        "GICS Sector"
    ].to_dict()


def sector_group(row, px, members, maps, j):
    by_id, by_name = maps[row.filed.year]
    sector = by_id.get(row.ISSUERCIK)
    # S&P March 7 announcement, effective March 24 2025.
    if row.ticker == "EXE" and row.filed >= pd.Timestamp("2025-03-24"):
        sector = "Energy"
    if not sector:
        raise ValueError(row.ticker)
    active = members[
        (members.start <= px.index[j - 5]) & (members.end.isna() | (members.end > px.index[j]))
    ]
    names = sorted(
        t
        for t in set(active.ticker)
        if by_name.get(t) == sector and t in px and t not in {row.ticker, "GOOG", "NWS", "FOX"}
    )
    change = px.iloc[j][names] / px.iloc[j - 5][names] - 1
    change = change.dropna()
    if len(change) < 10:
        raise ValueError("Too few sector peers")
    return sector, (change < 0).mean(), " ".join(change.index)


def additional_clusters(events, px, dollars, members):
    # A new owner may arrive during the original cooldown. Enter on the
    # second public signal only. Never backfill the first buyer's date.
    days = px.index
    rel = px.pct_change(20, fill_method=None)
    rel = rel.sub(rel.SPY, axis=0)
    rel3 = px.pct_change(3, fill_method=None)
    rel3 = rel3.sub(rel3.SPY, axis=0)
    vol = px.pct_change(fill_method=None).rolling(20).std()
    result = []
    for _, events_i in events.groupby("ISSUERCIK"):
        if events_i.RPTOWNERCIK.nunique() < 2:
            continue
        last = -100
        for j, g in events_i.groupby("observable"):
            r = g.sort_values(["value", "accession"], ascending=[False, True]).iloc[0]
            t = r.ticker
            if (
                r.filed.year < 2025
                or t not in px
                or j - last < 20
                or buyers(events_i, j) < 2
                or not rel.iloc[j][t] <= -0.03
            ):
                continue
            pool = old.universe(px, dollars, members, j)
            if t not in pool:
                continue
            known = set(events[events.observable.between(j - 19, j)].ticker)
            names = [s for s in pool if s not in known and s != t]
            distance = sum(
                ((f.iloc[j][names] - f.iloc[j][t]) / scale) ** 2
                for f, scale in [(rel, 0.05), (rel3, 0.02), (vol, 0.01)]
            )
            result.append(
                dict(
                    ticker=t,
                    filed=r.filed,
                    value=r.value,
                    accession=r.accession,
                    signal=days[j],
                    relative20=rel.iloc[j][t],
                    matches=" ".join(distance.sort_values(kind="stable").index[:12]),
                )
            )
            last = j
    return pd.DataFrame(result)


def features(px, dollars, members):
    events = pd.read_csv(old.OUT / "purchases.csv", parse_dates=["filed"])
    warm = old.original_purchases(OUT / "2024q4_form345.zip")
    events = pd.concat([warm[warm.filed < "2025-01-01"], events], ignore_index=True)
    for col in ("ISSUERCIK", "RPTOWNERCIK"):
        events[col] = events[col].astype(int)
    events["observable"] = px.index.searchsorted(events.filed, side="right")
    base = pd.read_csv(old.OUT / "signals.csv", parse_dates=["filed", "signal"]).query(
        "rule=='pullback'"
    )
    base = base.drop(columns=["rule", "peers", "initial"]).assign(source="base")
    second = additional_clusters(events, px, dollars, members).assign(source="second")
    rows = pd.concat([base, second], ignore_index=True).merge(
        events[["accession", "ISSUERCIK", "RPTOWNERCIK", "observable"]],
        on="accession",
        validate="many_to_one",
    )
    balances = holdings(rows)
    maps = {y: sectors(y) for y in (2025, 2026)}
    output = []
    for r in rows.itertuples(index=False):
        j = px.index.get_loc(r.signal)
        assert j == r.observable
        prior, bought = balances.get(r.accession, (np.nan, np.nan))
        n = buyers(events[events.ISSUERCIK == r.ISSUERCIK], j)
        sector, breadth, group = sector_group(r, px, members, maps, j)
        output.append(
            dict(
                **r._asdict(),
                prior=prior,
                bought=bought,
                large=bought >= 0.1 * prior,
                buyers=n,
                cluster=n >= 2,
                sector=sector,
                breadth=breadth,
                clear=breadth < 0.60,
                sector_names=group,
            )
        )
    out = pd.DataFrame(output)
    out["votes"] = out[["large", "cluster", "clear"]].astype(int).sum(axis=1)
    out.to_csv(OUT / "features.csv", index=False)
    return out


def variants(data):
    base = data[data.source == "base"]
    second = data[data.source == "second"]
    yield "original", base, 10
    for n in range(1, 4):
        for flags in itertools.combinations(["large", "cluster", "clear"], n):
            yield "+".join(flags), base[base[list(flags)].all(axis=1)], 10
    yield "pressure", base[~base.clear], 10
    yield "votes2", base[base.votes >= 2], 10
    yield "rank", base, 10
    yield "second", second, 10
    yield "second+large", second[second.large], 10
    yield "second+clear", second[second.clear], 10
    yield "second+large+clear", second[second.large & second.clear], 10
    for label, horizon in (("short", 5), ("long", 20), ("cut", 0), ("adaptive", None)):
        yield label, base, horizon


def trade_ends(px, opens, name, start, horizon):
    if horizon:
        return start + horizon - 1, False
    # Compare against a simultaneously entered SPY position. Open exit is
    # decided only after five completed sessions and frees the slot next day.
    ret = px[name].iat[start + 4] / opens[name].iat[start]
    spy = px.SPY.iat[start + 4] / opens.SPY.iat[start]
    return (start + 5, True) if ret < spy else (start + 9, False)


def path(px, opens, name, i, j, mult, exit_open, slot=old.SLOT):
    changes, _ = old.pnl(px, opens, name, i, j, mult)
    if exit_open:
        rate = mult * 0.0008
        qty = old.SLOT / (opens[name].iat[i] * (1 + rate))
        changes[-1] += qty * (opens[name].iat[j] - px[name].iat[j]) * (1 - rate)
    if slot != old.SLOT:
        fraction = slot / old.SLOT
        changes *= fraction
        changes[[0, -1]] -= (1 - fraction) * 0.01 * mult
    return changes


def choose_hold(history, signal):
    observed = [item for item in history if item[0] < signal][-20:]
    if len(observed) < 20:
        return 10
    return 20 if sum(long - 2 * short for _, short, long in observed) > 0 else 10


def horizon_history(px, opens, order, mult, delay):
    history = []
    for r in order.itertuples(index=False):
        i = px.index.get_loc(r.signal) + 1 + delay
        short = path(px, opens, r.ticker, i, i + 9, mult, False).sum()
        long = path(px, opens, r.ticker, i, i + 19, mult, False).sum()
        history.append((i + 19, short, long))
    return history


def execute(
    px,
    opens,
    signals,
    name,
    horizon,
    mult=1,
    delay=0,
    unlimited=False,
    capacity=old.CAPACITY,
    slot=old.SLOT,
):
    keys = ["signal"] + (["votes"] if name == "rank" else []) + ["value", "ticker"]
    order = signals.sort_values(keys, ascending=[True] + [False] * (len(keys) - 2) + [True])
    history = horizon_history(px, opens, order, mult, delay) if horizon is None else []
    held, matches, trades = {}, {}, []
    for r in order.itertuples(index=False):
        i = px.index.get_loc(r.signal) + 1 + delay
        held = {s: j for s, j in held.items() if j >= i}
        matches = {s: j for s, j in matches.items() if j >= i}
        if r.ticker in held or (not unlimited and len(held) >= capacity):
            continue
        length = choose_hold(history, i - 1 - delay) if horizon is None else horizon
        j, at_open = trade_ends(px, opens, r.ticker, i, length)
        match = next(s for s in r.matches.split() if unlimited or s not in matches)
        held[r.ticker], matches[match] = j, j
        paths = {s: path(px, opens, s, i, j, mult, at_open, slot) for s in (r.ticker, match, "SPY")}
        gross = slot * ((opens if at_open else px)[r.ticker].iat[j] / opens[r.ticker].iat[i] - 1)
        net = paths[r.ticker].sum()
        trades.append(
            dict(
                rule=name,
                ticker=r.ticker,
                filed=r.filed,
                signal=r.signal,
                entry=px.index[i],
                exit=px.index[j],
                exit_open=at_open,
                accession=r.accession,
                sector=r.sector,
                votes=r.votes,
                large=r.large,
                cluster=r.cluster,
                clear=r.clear,
                relative20=r.relative20,
                breadth=r.breadth,
                match=match,
                net=net,
                costs=gross - net,
                spy=paths["SPY"].sum(),
                matched=paths[match].sum(),
                start=i,
                end=j,
                slot=slot,
                delta=paths[r.ticker],
            )
        )
    return trades


PERIODS = {
    "2025": ("2025-01-01", "2025-12-31"),
    "2025_Q1Q3": ("2025-01-01", "2025-09-30"),
    "2026": ("2026-01-01", "2026-09-30"),
    "all": ("2025-01-01", "2026-09-30"),
}


def summarize(trades, days, period):
    a, b = map(pd.Timestamp, PERIODS[period])
    records = [r for r in trades if a <= r["filed"] <= b]
    change = np.zeros(len(days))
    used = change.copy()
    for r in records:
        sl = slice(r["start"], r["end"] + 1)
        change[sl] += r["delta"]
        used[sl] += r["slot"]
    eq = CAPITAL_USD + change.cumsum()
    assert used.max() <= old.CAPACITY * old.SLOT and (eq - used).min() > 0
    start = days.searchsorted(a)
    stop = max([days.searchsorted(b, side="right")] + [r["end"] + 1 for r in records])
    net = np.array([r["net"] for r in records])
    metrics = {key: sum(r[key] for r in records) for key in ["costs", "spy", "matched"]}
    return dict(
        period=period,
        trades=len(net),
        wins=(net > 0).sum(),
        net=net.sum(),
        drawdown=(np.maximum.accumulate(eq) - eq).max(),
        active_days=(used > 0).sum(),
        avg_cost=used[start:stop].mean(),
        peak=used.max(),
        without_best=net.sum() - max(net, default=0),
        **metrics,
    )


def baseline_check(trades):
    saved = pd.read_csv(old.OUT / "trades.csv").query("rule=='pullback' and case=='base'")
    actual = pd.DataFrame(trades)
    assert list(actual.accession) == list(saved.accession)
    for k in ("entry", "exit"):
        assert list(actual[k].dt.strftime("%Y-%m-%d")) == list(saved[k])
    for k in ("net", "matched", "spy"):
        np.testing.assert_allclose(actual[k], saved[k], atol=1e-8, rtol=0)


def analyze(data, px, opens):
    output, results = [], []
    base = data[data.source == "base"]
    experiments = [*variants(data), ("six", base, 10), ("split", base, 10)]
    for name, pool, horizon in experiments:
        for case, mult, delay in [("base", 1, 0), ("double", 2, 0), ("delay", 1, 1)]:
            if name == "split":
                trades = [
                    r
                    for h in (10, 20)
                    for r in execute(px, opens, pool, name, h, mult, delay, slot=150)
                ]
            elif name == "six":
                trades = execute(px, opens, pool, name, horizon, mult, delay, capacity=6, slot=150)
            else:
                trades = execute(px, opens, pool, name, horizon, mult, delay)
            if name == "original" and case == "base":
                baseline_check(trades)
            for period in PERIODS:
                results.append(dict(rule=name, case=case, **summarize(trades, px.index, period)))
            for r in trades:
                output.append(dict(case=case, **{k: v for k, v in r.items() if k != "delta"}))
    details = pd.DataFrame(output)
    details.to_csv(OUT / "trades.csv", index=False)
    report = pd.DataFrame(results)
    report.to_csv(OUT / "summary.csv", index=False)
    main = report[report.case == "base"]
    print(
        main.pivot(index="rule", columns="period", values="net")
        .join(main[main.period == "all"].set_index("rule")[["trades", "drawdown", "matched"]])
        .round(2)
        .to_string()
    )
    return details, report


def attribution(data, px, opens, details):
    base = data[data.source == "base"].set_index("accession", drop=False)
    traded = details[(details.rule == "original") & (details.case == "base")].set_index("accession")
    records = []
    for trade in execute(px, opens, base, "all", 10, unlimited=True):
        group = base.loc[trade["accession"], "sector_names"].split()
        i, j = trade["start"], trade["end"]
        # Equal weighted reference. Hold each peer to the same exit. Flag
        # stale marks rather than requiring knowledge of future membership.
        initial = opens.iloc[i][group]
        close = px.iloc[i : j + 1][group].ffill().iloc[-1]
        if initial.isna().any() or close.isna().any():
            raise ValueError(f"Check sector comparison at {px.index[i]}")
        sector = (300 * (close * 0.9992 / (initial * 1.0008) - 1) - 0.02).mean()
        first5 = path(px, opens, trade["ticker"], i, i + 4, 1, False).sum()
        taken = trade["accession"] in traded.index
        if taken:
            executed = traded.loc[trade["accession"]]
            trade.update(match=executed.match, matched=executed.matched)
        records.append(
            dict(
                **{k: v for k, v in trade.items() if k != "delta"},
                sector_net=sector,
                stale=int(px.iloc[j][group].isna().sum()),
                first5=first5,
                extra5=trade["net"] - first5,
                taken=taken,
            )
        )
    events = pd.DataFrame(records)
    events.to_csv(OUT / "opportunities.csv", index=False)
    results = []
    for yr in (2025, 2026):
        group = events[(events.filed.dt.year == yr) & (events.filed.dt.month <= 9)]
        for label, sample in [
            ("all_signals", group),
            ("executed", group[group.taken]),
            ("skipped", group[~group.taken]),
        ]:
            wins = sample.net > 0
            results.append(
                dict(
                    year=yr,
                    subset=label,
                    count=len(sample),
                    win_rate=wins.mean(),
                    avg_win=sample.net[wins].mean(),
                    avg_loss=sample.net[~wins].mean(),
                    mean=sample.net.mean(),
                    total=sample.net.sum(),
                    first5=sample.first5.sum(),
                    extra5=sample.extra5.sum(),
                    spy=sample.spy.sum(),
                    sector=sample.sector_net.sum(),
                    stock_specific=(sample.net - sample.sector_net).sum(),
                    matched=sample.matched.sum(),
                )
            )
    frame = pd.DataFrame(results)
    frame.to_csv(OUT / "attribution.csv", index=False)
    print(frame.round(2).to_string(index=False))
    comparable = events[events.taken & (events.filed.dt.month <= 9)].copy()
    comparable["year"] = comparable.filed.dt.year
    comparable["sector_excess"] = comparable.net - comparable.sector_net
    sector = comparable.groupby(["year", "sector"]).agg(
        trades=("net", "size"),
        profit=("net", "sum"),
        sector_pnl=("sector_net", "sum"),
        excess=("sector_excess", "sum"),
        spy=("spy", "sum"),
    )
    sector.to_csv(OUT / "sectors.csv")
    comparable["month"] = comparable.entry.dt.month
    samples = comparable.groupby(["year", "month"]).net.agg(["sum", "size"])
    rng = np.random.default_rng(20261214)
    draws = []
    for y in (2025, 2026):
        monthly = samples.loc[y].reindex(range(1, 11), fill_value=0)
        # Match nine filing months. No entry beyond September in either sample.
        assert monthly.loc[10, "size"] == 0
        monthly = monthly.loc[1:9].to_numpy()
        series = monthly[rng.integers(9, size=(20000, 9))].sum(axis=1)
        draws.append(series[:, 0] / np.maximum(1, series[:, 1]))
    a, b = (row for _, row in frame[frame.subset == "executed"].iterrows())
    diff = dict(
        trade_count=(a["count"] - b["count"]) * a["mean"],
        hit_rate=b["count"] * (a.win_rate - b.win_rate) * (a.avg_win - a.avg_loss),
        winner_size=b["count"] * b.win_rate * (a.avg_win - b.avg_win),
        loser_size=b["count"] * (1 - b.win_rate) * (a.avg_loss - b.avg_loss),
    )
    np.testing.assert_allclose(sum(diff.values()), a.total - b.total)
    diff["mean_change_interval"] = np.quantile(draws[1] - draws[0], [0.025, 0.975]).tolist()
    (OUT / "bridge.json").write_text(json.dumps(diff, indent=2))
    print(diff)


def robustness(details, report):
    # Drop one filing month at a time to see whether headline gains depend
    # on one month. This is attribution, not portfolio re-execution.
    rows = []
    for rule in report.rule.unique():
        for period in ("2025", "2026", "all"):
            a, b = map(pd.Timestamp, PERIODS[period])
            take = details[(details.case == "base") & details.filed.between(a, b)]
            months = take.pivot_table(
                index=take.filed.dt.to_period("M"),
                columns="rule",
                values="net",
                aggfunc="sum",
                fill_value=0,
            )
            gap = months.get(rule, 0) - months.original
            rows.append(
                dict(
                    rule=rule,
                    period=period,
                    advantage=gap.sum(),
                    excluding_best_month=gap.sum() - gap.max(),
                    different_months=int((gap.abs() > 0.001).sum()),
                )
            )
    pd.DataFrame(rows).to_csv(OUT / "robustness.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--reuse", action="store_true", help="Use locally derived feature rows")
    args = parser.parse_args()
    setup(args.fetch)
    px, opens, dollars, members = old.load("2026-12-11")
    data = (
        pd.read_csv(OUT / "features.csv", parse_dates=["filed", "signal"])
        if args.reuse
        else features(px, dollars, members)
    )
    print(data.groupby("source")[["large", "cluster", "clear"]].sum())
    details, report = analyze(data, px, opens)
    attribution(data, px, opens, details)
    robustness(details, report)
    template = Path(__file__).with_name("insider_report_009.html").read_text(encoding="utf-8")
    (OUT / "report.html").write_text(
        template.replace("__RESULTS__", report.to_json(orient="records")), encoding="utf-8"
    )
