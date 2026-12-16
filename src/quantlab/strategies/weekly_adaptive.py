"""Four-week paper selection, using scheduled closes for both shadow portfolios."""

from typing import NamedTuple

import numpy as np
import pandas as pd

from .weekly_peers import EXCLUDE, choose


def normalize(x):
    centered = x - x.mean(axis=0)
    return centered / np.maximum(np.linalg.norm(centered, axis=0), 1e-12)


def lag_forecast(excess, near):
    # The most recent five observations cannot influence link or lag estimation.
    train = excess[:-5]
    if len(train) != 125:
        raise ValueError("125 historical returns required before signal")
    best = np.zeros_like(near, dtype=float)
    horizon = np.ones_like(near)
    for lag in (1, 3, 5):
        blocks = []
        for end in (65, 125):
            target = normalize(train[end - 60 : end])
            leader = normalize(train[end - 60 - lag : end - lag])
            blocks.append(np.einsum("ti,tij->ij", target, leader[:, near]))
        score = np.minimum(*blocks)
        horizon = np.where(score > best, lag, horizon)
        best = np.maximum(best, score)
    top = np.argsort(-best, axis=1, kind="stable")[:, :2]
    leaders = np.take_along_axis(near, top, axis=1)
    lags = np.take_along_axis(horizon, top, axis=1)
    weights = np.take_along_axis(best, top, axis=1)
    moves = excess[-lags, leaders]
    return (weights * moves).sum(axis=1), leaders, lags, weights


class PeerSignals(NamedTuple):
    scores: pd.DataFrame
    correlations: np.ndarray
    returns: np.ndarray
    relative_five_day: np.ndarray
    leaders: np.ndarray
    lags: np.ndarray
    weights: np.ndarray


def peer_signals(px, dollars, members):
    """Compute the common peer and lag scores before portfolio-specific ranking."""
    if len(px) != 131 or not dollars.index.equals(px.index):
        raise ValueError("Expected 131 aligned trailing sessions")
    active = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    valid = (px.gt(0) & dollars.gt(0)).all() & (dollars.iloc[-25:-5].median() > 20e6)
    names = sorted(set(active.ticker).intersection(valid.index[valid]) - EXCLUDE - {"SPY"})
    if len(names) < 300:
        raise ValueError("Check coverage")
    x = px[names].to_numpy()
    spy = px.SPY.to_numpy()
    raw = x[1:] / x[:-1] - 1
    rel = raw - (spy[1:] / spy[:-1] - 1)[:, None]
    r5 = x[-1] / x[-6] - spy[-1] / spy[-6]
    corr = np.corrcoef(rel[-125:-5], rowvar=False)
    if not np.isfinite(corr).all():
        raise ValueError("Bad history")
    np.fill_diagonal(corr, -np.inf)
    near = np.argsort(-corr, axis=1, kind="stable")[:, :12]
    peer = r5[near[:, :8]].mean(axis=1)
    gap = peer - r5
    lag, leaders, lags, weights = lag_forecast(rel, near)

    data = pd.DataFrame(index=names)
    data["peer"] = np.where((peer > 0) & (gap > 0) & (rel[-1] > 0), peer * gap, 0.0)
    data["lag"] = lag
    return PeerSignals(data, corr, raw, r5, leaders, lags, weights)


def voting(px, dollars, members):
    data = peer_signals(px, dollars, members).scores
    nominees = set()
    for col in data:
        nominees.update(
            data.loc[data[col] > 0, col].sort_values(ascending=False, kind="stable").head(12).index
        )
    votes = data.rank(pct=True).loc[sorted(nominees)].mean(axis=1)
    picks = votes.sort_values(ascending=False, kind="stable").head(6).index.tolist()
    return picks if len(picks) >= 3 else []


def shadows(px, dollars, members):
    pairs, *_ = choose(px.tail(64), dollars.tail(64), members)
    return dict(
        pairs=[s for a, b, _ in pairs for s in (a, b)] if len(pairs) >= 2 else [],
        vote=voting(px, dollars, members),
    )


def shadow_net(names, opening, closing, budget):
    if not names:
        return 0.0
    prices = opening.loc[names]
    ends = closing.loc[names]
    if not all(np.isfinite(p).all() and (p > 0).all() for p in (prices, ends)):
        raise ValueError("Missing adaptive shadow prices")
    return float((budget * (ends / prices * 0.9992 / 1.0008 - 1) - 0.02).sum())


def winner(history):
    if len(history) != 4 or not all(
        np.isfinite(float(r[k])) for r in history for k in ("pairs", "vote")
    ):
        raise ValueError("Expected four complete shadow returns")
    return "vote" if sum(float(r["vote"]) - float(r["pairs"]) for r in history) > 0 else "pairs"
