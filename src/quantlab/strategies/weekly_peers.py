"""Signal selection shared between cycle 002 and the paper worker."""

import numpy as np
import pandas as pd

FOLLOW = "weekly_followers"
MIX = "weekly_independent"
JOINT = "weekly_coordinated"
ADAPTIVE = "weekly_adaptive"
NAMES = {
    FOLLOW: "Weekly · Followers alone",
    MIX: "Weekly · Independent combination",
    JOINT: "Weekly · Coordinated selection and exits",
    ADAPTIVE: "Weekly · Four-week adaptive",
}
EXCLUDE = {"GOOG", "FOX", "NWS"}
MARKET = "SPY"


def choose(px, dollars, members):
    """Only receives the 64 completed closes ending at signal time."""
    if len(px) != 64 or not px.index.equals(dollars.index):
        raise ValueError("Expected 64 aligned sessions")
    active = members[
        (members.start <= px.index[0]) & (members.end.isna() | (members.end > px.index[-1]))
    ]
    valid = (px.gt(0) & dollars.gt(0)).all() & (dollars.iloc[-23:-3].median() > 20e6)
    names = sorted((set(active.ticker) & set(valid.index[valid])) - EXCLUDE - {MARKET})
    if len(names) < 10:
        raise ValueError("Missing signal history")
    x = px[names].to_numpy()
    spy = px.SPY.to_numpy()
    daily = x[1:] / x[:-1] - 1
    excess = daily - (spy[1:] / spy[:-1] - 1)[:, None]
    corr = np.corrcoef(excess[:-3], rowvar=False)
    if not np.isfinite(corr).all():
        raise ValueError("Invalid correlations")
    np.fill_diagonal(corr, -np.inf)
    near = np.argsort(-corr, axis=1, kind="stable")[:, :8]
    shock = x[-1] / x[-4] - spy[-1] / spy[-4]
    activity = (dollars[names].iloc[-3:].mean() / dollars[names].iloc[-23:-3].median()).to_numpy()
    strength = shock * np.sqrt(np.minimum(activity, 4))
    leaders = [i for i in np.argsort(-strength, kind="stable") if shock[i] > 0 and activity[i] > 1]
    # Each peer can be a catch-up candidate even without a qualifying volume shock.
    gap = shock[:, None] - shock[near]
    link = np.take_along_axis(corr, near, axis=1)
    lift = excess[-1, near]
    score = np.where((gap > 0) & (lift > 0) & (link >= 0.25), gap * lift * link, 0)
    standalone = np.zeros(len(names))
    np.maximum.at(standalone, near.ravel(), score.ravel())
    followers = [i for i in np.argsort(-standalone, kind="stable") if standalone[i] > 0]
    pairs = []
    used = []
    for i in leaders:
        if i in used or (shock[near[i]] > 0).sum() < 5:
            continue
        for k in np.argsort(-score[i], kind="stable"):
            j = near[i, k]
            if score[i, k] <= 0 or j in used:
                continue
            if used and corr[np.ix_([i, j], used)].max() > 0.6:
                continue
            pairs.append((names[i], names[j], [names[p] for p in near[i]]))
            used.extend([i, j])
            break
        if len(pairs) == 3:
            break
    buckets = pd.qcut(
        pd.Series(daily[:-3].std(axis=0), index=names).rank(method="first"), 10, labels=False
    )
    return pairs, [names[i] for i in leaders], [names[i] for i in followers], buckets


def independent(leaders, followers, n):
    half = n // 2
    return leaders[:half] + [s for s in followers if s not in leaders[:half]][:half]


def broken(relative, leader, peers):
    return relative[leader] < 0 and sum(relative[s] < 0 for s in peers) >= 5
