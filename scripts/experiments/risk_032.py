"""032. Reduce risk on the 031 GC portfolio using only signals visible before entry."""

from collections import defaultdict
from itertools import combinations

import numpy as np
import pandas as pd
import scaling_031 as prev

old, base, OUT = prev.old, prev.base, prev.OUT.parent / "ql-cycle-032"
VARIANTS = old.VARIANTS
LABELS = ["control", "original", "flexible", *VARIANTS]


def overlap(groups):
    # Most independent pair, using the full nomination lists, never realized fills.
    similarity = min((len(a & b) / len(a | b) for a, b in combinations(groups, 2)), default=1)
    return 2.5 if similarity < 0.5 else 1.75 if similarity < 1 else 1.0


def multiplier(flags, market, distinct):
    return min(market if "C" in flags else 2.5, distinct if "E" in flags else 2.5)


def protection(records):
    marks = [r["equity"] for r in records[-20:]]
    if len(marks) < 20:
        marks.insert(0, 10000.0)
    loss = max(marks) - marks[-1]
    return 0.45 if loss >= 600 else 0.65 if loss >= 350 else 1.0


def correlated(history, targets):
    # Pairwise complete observations using the exact same dates for both series.
    data = history.to_numpy(dtype=float)
    out = {}
    for s in targets:
        x = data[:, history.columns.get_loc(s), None]
        valid = np.isfinite(x) & np.isfinite(data)
        n = valid.sum(axis=0)
        a, b = np.where(valid, x, 0.0), np.where(valid, data, 0.0)
        with np.errstate(divide="ignore", invalid="ignore"):
            a = np.where(valid, a - a.sum(axis=0) / n, 0)
            b = np.where(valid, b - b.sum(axis=0) / n, 0)
            corr = (a * b).sum(axis=0) / np.sqrt((a * a).sum(axis=0) * (b * b).sum(axis=0))
        out[s] = frozenset(history.columns[(n >= 40) & (corr >= 0.60)]) - {s}
    return out


def prepare(m):
    px, _, _, membership = base.ref.weekly.load(base.ref.END)
    ret = px.pct_change(fill_method=None)
    sma = px.SPY.rolling(20).mean()
    vol = ret.SPY.rolling(10).std()
    growth = px.pct_change(5, fill_method=None)
    m.distinct32 = {}
    m.regime32 = {}
    m.peers32 = {}
    m.sector32 = {}
    m.diverse32 = set()
    m.alone32 = set()
    records = []
    for i, day in enumerate(m.dates):
        when = m.days[i]
        k = px.index.get_loc(when)
        prevday = px.index[k - 1]
        flags = int(px.SPY.iloc[k - 1] < sma.iloc[k - 1]) + int(vol.iloc[k - 1] > 0.015)
        m.regime32[i] = (2.5, 1.5, 1.0)[flags]
        baskets = defaultdict(set)
        for t in m.weeks.get(i, []):
            baskets[t.arm].add(t.ticker)
        weekly = set().union(*baskets.values())
        targets = weekly | {r.symbol for r, _, _ in m.plans27["BD"][i]}
        if not targets:
            continue
        peers = correlated(ret.iloc[k - 60 : k], sorted(targets))
        sec = m.sectors[when.year]
        active = membership[
            (membership.start <= prevday) & (membership.end.isna() | (membership.end > prevday))
        ]
        names = sorted((set(active.ticker) & set(sec) & set(px)) - {"SPY", "GOOG", "FOX", "NWS"})
        med = growth.loc[prevday, names].groupby([sec[s] for s in names]).median()
        for s in sorted(targets):
            group = sec.get(s, "other")
            positive = bool(med.get(group, 0) > 0)
            independent = overlap([v for v in baskets.values() if s in v])
            m.distinct32[i, s] = independent
            m.peers32[i, s] = peers[s]
            m.sector32[i, s] = 3000 if positive else 2000
            if s in weekly and not peers[s] & weekly:
                m.diverse32.add((i, s))
            if s in weekly and positive and not any(sec.get(u) == group for u in weekly - {s}):
                m.alone32.add((i, s))
            records.append(
                dict(
                    day=day,
                    symbol=s,
                    asof=str(prevday.date()),
                    weekly=s in weekly,
                    regime=m.regime32[i],
                    distinct=independent,
                    sector=group,
                    cap=m.sector32[i, s],
                    diverse=(i, s) in m.diverse32,
                    alone=(i, s) in m.alone32,
                    correlated=",".join(sorted(peers[s] & weekly)),
                )
            )
    return pd.DataFrame(records)


class Replay(prev.prev.Replay):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, "control", case, schedule)
        self.rules = label if label != "control" else ""
        self.last = -1

    def goal(self, s, target, confirmed, arm, weekly):
        m, i = self.m, self.i
        if self.last != i:
            self.last = i
            self.risk = protection(self.days) if "D" in self.rules else 1.0
        independent = m.distinct32[i, s] if weekly else 2.5
        boost = multiplier(self.rules, m.regime32[i], independent) if confirmed else 1.0
        amount = target * boost * m.factors.get((self.day, arm), 1.0)
        if weekly and "A" in self.rules and (i, s) in m.diverse32:
            amount *= 1.25
        if weekly and "B" in self.rules and (i, s) in m.alone32:
            amount *= 1.25
        amount = base.ex.tick(min(1000, amount)) * self.risk
        # The shadow includes every simultaneous reservation, even unfilled limits.
        if "A" in self.rules:
            peers = m.peers32[i, s]
            used = sum(t.amount for t in self.shadow if t.ticker == s or t.ticker in peers)
            amount = min(amount, 2500 - used)
        if "B" in self.rules:
            sector = self.sector(s)
            used = sum(t.amount for t in self.shadow if self.sector(t.ticker) == sector)
            amount = min(amount, m.sector32[i, s] - used)
        return base.ex.tick(max(0, amount))

    def event_goal(self, s, g, initial):
        return self.goal(
            s, initial, s in self.m.confirmed[self.i], ("older", "scheduled")[g], False
        )

    def reserve(self, arm, s, target, limit, decision, deadline, market=False):
        if arm in base.WEEK and deadline == 300:
            target = self.goal(s, target, self.m.votes[self.i, s] >= 2, arm, True)
        return super().reserve(arm, s, target, limit, decision, deadline, market)
