"""Offline quarterly risk study. Never registers strategies, jobs, runs or orders."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var/experiments/ql-cycle-001"
sys.path.insert(0, str(ROOT / "src"))
from quantlab.calendars import sessions
from quantlab.data.fx import usd_per_eur
from quantlab.strategies.range_leaders import WATCHLIST

PUBLIC = {
    "prices.parquet": "6500676c1304b9989343e5c15dd49a0425e78fe33b99ffd05638b4e27b439ce5",
    "membership_intervals.parquet": "bcf51260bc24cba1be9fe436ee86f10867587bdb69ce251f3060d63db64354aa",
    "no_trade_days.csv": "e6ce9efaeea91b3e3e8198a6a3b20bf56d217e82fe83c83b133fab27492de2f1",
    "exit_gaps.csv": "7fd978df63316793d0b9c7497ba13aa48789f71c02b2db919e884fb0f215364a",
    "recycled_tickers.csv": "58cf35bc54c5c7d93c5ea60039965bc4293cf8fdfb29bedef0b8aac369c16375",
}
LOCAL = {
    "d4f50dfe13bf9c75": "8e2d05032ea86b7a3d5a7dafee20989b3d9a266f7b32f17df7bbbc83db97544d",
    "0db51d833b6c0fcd": "a98af2b30e29b80e3612576fc3e32c477c7c22a7778b2b7bcd7bc5ff7359b8ac",
    "58cf7a806d0b86ca": "509ea40b6d31b32c74f2942adcc1d63d71cf63674ef286935b0c9b6c8a5296a7",
}
FX = "990b018b8d85ca8d5d6b3e477f6d80702fbd9a22945944511df7af29b8ef862b"
SEED = 20261212
SLOTS = 10
REPLAYS = 1000
CAPITAL = 10000


def check(path, expected):
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError(f"Different snapshot: {path}")
    return path


def load_prices(stage, days):
    if stage == "watch":
        frames = []
        for key, digest in LOCAL.items():
            path = check(ROOT / f"var/market/{key}.csv.gz", digest)
            frames.append(pd.read_csv(path, usecols=["symbol", "session", "close"]))
        data = pd.concat(frames).drop_duplicates()
        price = data.pivot(index="session", columns="symbol", values="close")[sorted(WATCHLIST)]
        price.index = pd.to_datetime(price.index)
        return price.reindex(days), None

    sys.path.insert(0, str(OUT / "deps"))
    import duckdb

    for name, digest in PUBLIC.items():
        check(OUT / name, digest)
    with duckdb.connect(config={"threads": 2}) as db:
        data = db.execute(
            "SELECT date,ticker,adj_close FROM read_parquet(?) WHERE date BETWEEN ? AND ?",
            [str(OUT / "prices.parquet"), days[0], days[-1]],
        ).df()
        members = db.execute(
            "SELECT * FROM read_parquet(?)", [str(OUT / "membership_intervals.parquet")]
        ).df()
    price = data.pivot(index="date", columns="ticker", values="adj_close").reindex(days)
    for row in pd.read_csv(OUT / "no_trade_days.csv", parse_dates=["date"]).itertuples():
        if row.date in days and row.ticker in price:
            price.loc[row.date, row.ticker] = np.nan
    # Cover failed banks whose first liquidation price came after index deletion.
    for row in pd.read_csv(
        OUT / "exit_gaps.csv", parse_dates=["last_trade", "next_trade"]
    ).itertuples():
        if row.last_trade in days and row.next_trade in days:
            price.loc[(days > row.last_trade) & (days < row.next_trade), row.ticker] = np.nan
            actual = price.at[row.next_trade, row.ticker] / price.at[row.last_trade, row.ticker]
            if not np.isclose(actual, 1 + row.change, atol=0.0001):
                raise ValueError(f"Unverified recovery for {row.ticker}")
    if not pd.read_csv(OUT / "recycled_tickers.csv").empty:
        raise ValueError("Check ticker identities before scoring")
    if price.SPY.isna().any():
        raise ValueError("Calendar mismatch")
    return price, members


def universe(history, members):
    if len(history) != 127:
        raise ValueError("Need 126 past returns")
    valid = history.columns[(history.gt(0) & np.isfinite(history)).all()]
    if members is not None:
        active = (members.start <= history.index[0]) & (
            members.end.isna() | (members.end > history.index[-1])
        )
        valid = valid.intersection(members.loc[active, "ticker"])
    return history[sorted(valid)]


def select(history):
    if history.shape[1] < SLOTS:
        return []
    x = history.to_numpy()
    returns = x[1:] / x[:-1] - 1
    cov = np.cov(returns, rowvar=False)
    # At a given step the denominator and variance of existing picks are common.
    score = cov.diagonal().copy()
    picks = []
    for _ in range(SLOTS):
        i = score.argmin()
        picks.append(history.columns[i])
        score += 2 * cov[i]
        score[i] = np.inf
    return picks


def mark(prices, budget, multiplier=1):
    """Cumulative marked P/L per slot, including fees on actual trade dates."""
    filled = prices.iloc[0].notna()
    value = prices.ffill().div(prices.iloc[0]).fillna(0) * budget
    paid = filled.astype(float) * budget
    slip = 0.0008 * multiplier
    fee = 0.01 * multiplier * filled
    exposure = value / (1 + slip)
    gross = (value - paid) / (1 + slip)
    pnl = exposure - paid - fee
    pnl.iloc[-1] -= slip * exposure.iloc[-1] + fee
    return pnl, gross, exposure


def summarize(path):
    equity = CAPITAL + np.r_[0, path.to_numpy().cumsum()]
    peak = np.maximum.accumulate(equity)
    draw = peak - equity
    return dict(
        net=round(float(equity[-1] - CAPITAL), 2),
        dd=round(float(draw.max()), 2),
        dd_pct=round(float(100 * (draw / peak).max()), 3),
        trough=str(path.index[draw.argmax() - 1].date()) if draw.max() else None,
    )


def periods(days, first):
    groups = days[days >= first].to_period("Q")
    for quarter in groups.unique():
        dates = days[days >= first][groups == quarter]
        yield str(quarter), days.get_loc(dates[0]), dates


def simulate(stage):
    check(ROOT / "src/quantlab/data/ecb_usd_per_eur.csv", FX)
    start, end = (
        ("2006-01-01", "2015-12-31") if stage == "replication" else ("2017-01-01", "2026-09-30")
    )
    days = pd.to_datetime(sorted(sessions("XNYS", str(int(start[:4]) - 1) + "-01-01", end)))
    price, members = load_prices(stage, days)
    rng = np.random.default_rng(SEED)
    quarters, trades, paths, samples, exceptions = [], [], [], [], []
    for quarter, i, dates in periods(days, start):
        history = universe(price.iloc[i - 127 : i], members)
        picks = select(history)
        if not picks:
            raise ValueError(f"{quarter}: insufficient coverage, investigate before scoring")
        names = history.columns
        future = price.loc[dates, names]
        budget = 100 * usd_per_eur(str(dates[0].date()))
        # No substitution on failed entry. Internal gaps mark flat until the next print.
        filled = future.iloc[0].notna()
        unresolved = future.iloc[-1].isna() & filled
        for name in names[future.isna().any()]:
            exceptions.append(
                dict(
                    quarter=quarter,
                    ticker=name,
                    selected=name in picks,
                    failed_entry=not filled[name],
                    unresolved=bool(unresolved[name]),
                    missing=int(future[name].isna().sum()),
                )
            )
        daily = pd.DataFrame(index=dates)
        for label, lag, mult in (("base", 0, 1), ("double", 0, 2), ("delay", 1, 1)):
            delayed = future.iloc[lag:]
            dollars = 100 * usd_per_eur(str(delayed.index[0].date()))
            net, gross, exposure = mark(delayed, dollars, mult)
            daily[label] = net[picks].sum(axis=1)
            daily[label + "_control"] = net.mean(axis=1) * SLOTS
            if label != "base":
                continue
            daily["gross"] = gross[picks].sum(axis=1)
            # Report only observable positions, not stale marks after a final print.
            observable = exposure.where(future.notna(), 0)
            daily["exposure"] = observable[picks].sum(axis=1)
            daily["control_exposure"] = observable.mean(axis=1) * SLOTS
            daily["held"] = (observable[picks] > 0).sum(axis=1)
            daily["zero_recovery"] = daily.base.copy()
            daily["zero_control"] = daily.base_control.copy()
            loss = exposure.iloc[-1] * (1 - 0.0008) * unresolved
            daily.loc[dates[-1], "zero_recovery"] -= loss[picks].sum()
            daily.loc[dates[-1], "zero_control"] -= loss.mean() * SLOTS
            for label, change in (("haircut", -0.05), ("premium", 0.05)):
                daily[label] = daily.base.copy()
                daily[label + "_control"] = daily.base_control.copy()
                daily.loc[dates[-1], label] += change * loss[picks].sum()
                daily.loc[dates[-1], label + "_control"] += change * loss.mean() * SLOTS
            if members is not None:
                spy = mark(price.loc[dates, ["SPY"]], budget * SLOTS)[0]
                daily["spy"] = spy.SPY
            choices = rng.random((REPLAYS, len(names))).argpartition(SLOTS - 1, axis=1)[:, :SLOTS]
            sample = net.to_numpy()[:, choices].sum(axis=2)
            samples.append(np.diff(sample, axis=0, prepend=np.zeros((1, REPLAYS))))
            for ticker in picks:
                trades.append(
                    dict(
                        quarter=quarter,
                        signal=days[i - 1].date(),
                        entry=dates[0].date(),
                        end=dates[-1].date(),
                        ticker=ticker,
                        budget=budget,
                        filled=bool(filled[ticker]),
                        unresolved=bool(unresolved[ticker]),
                        last_print=future[ticker].last_valid_index(),
                        gross=gross[ticker].iloc[-1],
                        net=net[ticker].iloc[-1],
                    )
                )
        levels = ["held", "exposure", "control_exposure"]
        pnl = daily.drop(columns=levels)
        pnl.loc[dates[0], ["delay", "delay_control"]] = 0
        if not np.isfinite(pnl).all().all():
            raise ValueError("Invalid daily P/L")
        quarters.append(
            dict(
                quarter=quarter,
                eligible=len(names),
                sessions=len(dates),
                missing_exit=int(unresolved.sum()),
                missed=int((~filled).sum()),
                **pnl.iloc[-1].to_dict(),
            )
        )
        changes = pnl.diff()
        changes.iloc[0] = pnl.iloc[0]
        paths.append(changes.join(daily[levels]))
    return (
        pd.concat(paths),
        pd.DataFrame(quarters),
        pd.DataFrame(trades),
        np.vstack(samples),
        exceptions,
    )


def run(stage):
    daily, quarters, trades, samples, exceptions = simulate(stage)
    portfolio = daily.drop(columns=["held", "exposure", "control_exposure"])
    stats = {col: summarize(portfolio[col]) for col in portfolio}
    fills = trades[trades.filled]
    random_paths = np.vstack((np.zeros(REPLAYS), samples.cumsum(axis=0)))
    random_dd = (np.maximum.accumulate(random_paths, axis=0) - random_paths).max(axis=0)
    net = daily.base.sum()
    control = daily.base_control.sum()
    assert np.isclose(net, fills.net.sum()) and np.isclose(control, quarters.base_control.sum())
    assert (CAPITAL + daily.base.cumsum() - daily.exposure >= 0).all()
    annual = portfolio.groupby(daily.index.year).sum()
    delta = (annual.base - annual.base_control).to_numpy()
    # Resample whole years in pairs (same year for both arms), no iid trade assumption.
    draws = np.random.default_rng(SEED).choice(delta, (10000, len(delta))).sum(axis=1)

    def interval(x):
        return np.quantile(x, [0.025, 0.50, 0.975]).round(2).tolist()

    summary = dict(
        stage=stage,
        paths=stats,
        quarters=len(quarters),
        sessions=len(daily),
        active=int((daily.held > 0).sum()),
        three_plus=int((daily.held >= 3).sum()),
        min_observed=int(daily.held.min()),
        overnight_sessions=int((daily.held > 0).sum()) - len(quarters),
        avg_exposure=round(float(daily.exposure.mean()), 2),
        control_exposure=round(float(daily.control_exposure.mean()), 2),
        trades=len(fills),
        names=int(fills.ticker.nunique()),
        unresolved=int(fills.unresolved.sum()),
        costs=round(float(fills.gross.sum() - net), 2),
        without_best_five=round(float(net - fills.net.nlargest(5).sum()), 2),
        delta=round(float(net - control), 2),
        paired_year_bootstrap=interval(draws),
        beat_quarters=int((quarters.base > quarters.base_control).sum()),
        random_net=interval(random_paths[-1]),
        random_dd=interval(random_dd),
        random_beaten_pct=round(float(100 * (random_paths[-1] < net).mean()), 1),
        passes=bool(
            stats["double"]["net"] > 0
            and net >= 0.8 * max(0, control)
            and stats["base"]["dd"] <= 0.8 * stats["base_control"]["dd"]
        ),
    )
    dest = OUT / stage
    dest.mkdir(parents=True, exist_ok=True)
    for name, frame in (
        ("trades", trades),
        ("quarters", quarters),
        ("annual", annual.rename_axis("year").reset_index()),
        ("daily", daily.rename_axis("date").reset_index()),
        ("exceptions", pd.DataFrame(exceptions)),
    ):
        frame.to_csv(dest / f"{name}.csv", index=False, float_format="%.8f")
    output = json.dumps(summary, indent=2, allow_nan=False)
    (dest / "summary.json").write_text(output + "\n", encoding="utf8")
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["watch", "recent", "replication"])
    run(parser.parse_args().stage)
