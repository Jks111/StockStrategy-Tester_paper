"""029. Simulate earmarked event capital, selective retries and split forecasts."""

from collections import defaultdict, deque
from functools import lru_cache

import numpy as np
import pandas as pd
import quality_028 as quality
import run_028 as previous

old, base = previous.old, previous.base
OUT = previous.OUT.parent / "ql-cycle-029"
TRAIN = "5afa45e0a4b617e3e7fbac7ee71cc2cdee8c1ecee3131cc4e68115a3a544cf4c"
# In these controls, isolate the two size changes and the group limits.
# All keep the 028 C defensive half-size and the joint $3,000 ceiling.
SIZES = {
    "equal": (750, 750),
    "raise": (1000, 750),
    "trim": (750, 500),
    "both": (1000, 500),
    "limits": (750, 750),
}
PRIOR = {"original": "", "older": "legacy", "ac": "AC", "acd": "ACD", "bcd": "BCD"}
LABELS = ["control", *PRIOR, *SIZES, *old.VARIANTS]


def scale(vol):
    if not np.isfinite(vol) or vol <= 0:
        return 1.0
    return min(1.5, max(0.6, 0.02 / vol))


def volatility(prices):
    return prices.pct_change(fill_method=None).rolling(20).std().shift()


def fit_history(training, days):
    pending = defaultdict(list)
    fits = [quality.Fit(), quality.Fit()]
    recent = [deque(maxlen=20), deque(maxlen=20)]
    index = {day: i for i, day in enumerate(days)}
    for (day, s), f in training.groupby(["day", "symbol"]):
        assert f.exit.nunique() == 1 and f.scheduled.nunique() == 1
        end = index[f.exit.iloc[0]]
        assert end >= index[day]
        group = int(f.scheduled.iloc[0])
        samples = list(zip(f[quality.COLS].to_numpy(), f.response.to_numpy()))
        fits[group].pending[end].append(samples)
        pending[end].append((group, float(f.response.mean())))
    for i, day in enumerate(days):
        for group, ret in pending.pop(i - 1, []):
            recent[group].append(ret)
        for group, model in enumerate(fits):
            beta = model.update(i)
            window = recent[group]
            yield dict(
                day=day,
                group=group,
                count=model.count,
                recent=float(np.mean(window)) if len(window) >= 10 else 0.0,
                **dict(zip(quality.COLS, beta)),
            )


def prepare(m):
    training = pd.read_csv(old.signals.check(previous.OUT / "training.csv", TRAIN))
    models = pd.DataFrame(fit_history(training, m.dates))
    coefs = {
        (r.day, r.group): np.array([getattr(r, k) for k in quality.COLS])
        for r in models.itertuples()
    }
    m.recent29 = {(r.day, r.group): r.recent for r in models.itertuples()}
    sizes = quality.bid_sizes(m)
    prices = base.ref.weekly.load(base.ref.END)[0]
    vol = volatility(prices)
    m.env29 = {}
    for (day, _), f in m.features27.items():
        assert m.env29.setdefault(day, f.environment) == f.environment
    m.pred29 = {}
    m.vol29 = {}
    for i, day in enumerate(m.dates):
        for r, j, _ in m.plans27["BD"][i]:
            s = r.symbol
            assert s != "SPY"
            group = int(r.rule.startswith("new_"))
            book = m.bidask[day, "buy", s]
            opening = m.raw_open.get((day, s))
            m.vol29[day, s] = scale(vol.at[pd.Timestamp(day), s])
            for sec in range(56):
                obs = quality.features(book, sizes[day, s], opening, sec, group)
                if obs:
                    m.pred29[day, s, sec] = float(obs[0] @ coefs[day, group])
    m.lookup29 = finder(m)
    return models


def budget(flags, environment, recent, weekly):
    # 0 = older event rules, 1 = scheduled earnings.
    shift = 0
    if "A" in flags:
        if environment > 0 and recent[1] > 0:
            shift = 500
        elif environment < 0 and recent[1] < 0:
            shift = -500
    caps = [2000 - shift, 1000 + shift]
    winner = None
    if "D" in flags and weekly <= 3500 and max(recent) > 0 and recent[0] != recent[1]:
        winner = int(recent[1] > recent[0])
        caps[winner] += 1000
    return caps, winner


def target(label, group, env, multiplier, winner):
    goal = SIZES.get(label, (1000, 500))[group]
    if group and env < 0:
        goal /= 2
    if "C" in label:
        goal *= multiplier
    if group == winner:
        goal *= 1.5
    return base.ex.tick(min(goal, 1000))


def checks(rule, env, conviction):
    if rule == "B":
        return 3
    if rule == "C":
        return 2
    if (rule == "new_B" and env > 0) or (rule == "new_D" and conviction >= 2):
        return 4
    return 0


def decide(book, opening, start, need, predict):
    recent = deque(maxlen=need)
    for sec in range(start, 56 if need else start + 1):
        q = old.observation(book, opening, sec)
        if q is None:
            recent.clear()
            continue
        ask, _, depth, limit = q
        if depth >= 1000:
            recent.append(ask)
        else:
            recent.clear()
        if sec != start and (len(recent) < need or max(recent) > min(recent) * 1.001):
            continue
        if predict is not None and predict(sec) < 0:
            continue
        return sec, limit
    return None


def finder(m):
    @lru_cache(maxsize=150000)
    def lookup(day, s, rule, start, monitor, filter_quality):
        f = m.features27.get((day, s))
        need = checks(rule, m.env29.get(day, 0), f.conviction if f else 0) if monitor else 0

        def predict(sec):
            return m.pred29[day, s, sec]

        return decide(
            m.bidask[day, "buy", s],
            m.raw_open.get((day, s)),
            start,
            need,
            predict if filter_quality else None,
        )

    return lookup


class Replay(base.Replay):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, base.BROKERS[0], True, case)
        self.label, self.schedule = label, schedule
        self.origins = {}
        self.events_log = []

    def allocate(self):
        m, i, day, label = self.m, self.i, self.day, self.label
        if not m.plans27["BD"][i]:
            return
        self.reset_shadow()
        weekly = sum(t.amount for t in self.live if t.arm in base.WEEK)
        env = m.env29.get(day, 0)
        caps, winner = budget(label, env, [m.recent29[day, k] for k in (0, 1)], weekly)
        self.event_cap = sum(caps)
        if label in SIZES and label != "limits":
            caps = [3000, 3000]
        used = [0.0, 0.0]
        sectors = set()
        occupied = self.closed | {t.ticker for t in self.live}
        if self.pending:
            occupied.add(self.pending[1])
        for t in self.live:
            if t.arm == "rotation":
                sectors.add(self.sector(t.ticker))
                used[self.origins[t.start, t.ticker]] += t.amount
        start = self.schedule[i]
        choices = []
        for rank, (r, j, _) in enumerate(m.plans27["BD"][i]):
            s = r.symbol
            sector = self.sector(s)
            if s in occupied or sector == "other" or sector in sectors or len(sectors) >= 4:
                continue
            answer = m.lookup29(day, s, r.rule, start, "B" in label, "E" in label)
            if not answer:
                self.log("rotation", s, "no_signal", rule=r.rule)
                continue
            sec, limit = answer
            choices.append((sec, rank, s, j, limit, r.rule))
        for sec, _, s, j, limit, rule in sorted(choices):
            sector = self.sector(s)
            if s in occupied or sector in sectors or len(sectors) >= 4:
                continue
            group = int(rule.startswith("new_"))
            goal = target(label, group, env, m.vol29[day, s], winner)
            amount = base.ex.tick(max(0, min(goal, caps[group] - used[group])))
            self.offset = sec
            sent = self.single("rotation", s, amount, j, 16, m.minutes[j] - 15, limit)
            self.offset = 0
            row = self.orders[-1]
            row.update(
                rule=rule,
                group_cap=caps[group],
                weekly_cost=weekly,
                event_cap=self.event_cap,
                boost=winner == group,
                predicted=m.pred29[day, s, sec],
                start_second=start,
            )
            if sent:
                used[group] += row["budget"]
                assert used[group] <= caps[group] + 1e-5 and sum(used) <= self.event_cap + 1e-5
                self.origins[i, s] = group
                occupied.add(s)
                sectors.add(sector)
                if row["status"] == "filled":
                    self.events_log.append((day, s, group, rule, sec > start, winner == group))
