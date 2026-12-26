"""031. Confirmation, performance sizing and conditional use of spare buying power."""

from collections import defaultdict, deque

import pandas as pd
import quotes_031 as quotes
import run_030 as prior

base, old, prev, OUT = prior.base, prior.old, prior.sim, quotes.OUT
TRADES = "d36ce3619322efeb35406b127da503b8745616e7a2a547aa4b1c1a9dadcb7b63"
WINDOWS = "5b44db9f814a5d6d07aff0d4463aa4fa36f154c22da1a8f4e4e11e41647c94e6"
MULT = {"A": 1.5, "F": 2.0, "G": 2.5}
VARIANTS = [
    label.replace("A", a) for label in old.VARIANTS for a in (MULT if "A" in label else ["A"])
]
LABELS = ["control", "previous", *VARIANTS]
FIXED = base.WEEK - {"joint", "basket"}


def confidence(days, trades, trend, groups):
    settled = defaultdict(list)
    for r in trades.itertuples():
        if r.arm not in base.WEEK | base.EVENT:
            continue
        arm = groups[r.entry, r.symbol] if r.arm == "rotation" else r.arm
        settled[r.exit].append(((arm, trend[r.entry]), r.net / r.amount))
    history = defaultdict(lambda: deque(maxlen=12))
    for day in days:
        for (arm, up), returns in history.items():
            if up != trend[day]:
                continue
            avg = sum(returns) / len(returns)
            factor = 1.0 if len(returns) < 6 or avg == 0 else (1.5 if avg > 0 else 0.75)
            yield dict(day=day, arm=arm, trend=up, n=len(returns), mean=avg, factor=factor)
        for key, ret in settled[day]:
            history[key].append(ret)


def sector_filter(m, px, members, trend):
    growth = px.pct_change(5, fill_method=None).shift()
    for i, day in enumerate(m.dates):
        if not trend[day]:
            continue
        ts = m.days[i]
        # Holdings known at the previous close, including then-active removals.
        yesterday = px.index[px.index.get_loc(ts) - 1]
        active = members[
            (members.start <= yesterday) & (members.end.isna() | (members.end > yesterday))
        ]
        sectors = m.sectors[ts.year]
        symbols = sorted(
            set(active.ticker) & set(sectors) & set(px) - {"GOOG", "FOX", "NWS", "SPY"}
        )
        moves = growth.loc[ts, symbols].groupby([sectors[s] for s in symbols]).median()
        for r, _, _ in m.reserve30[i]:
            if moves.get(r.sector, 0) > 0:
                yield (i, r.symbol)


def prepare(m, hashes):
    prev.prev.prepare(m)
    prev.prepare(m, hashes)
    assert hashes["quotes030"] == "b6a654cc653bb392561b50d00e9d264a5665cd4e512e0d09f0a43da52aad9af1"
    frame = pd.read_csv(old.signals.check(OUT / "windows.csv", WINDOWS))
    pd.testing.assert_frame_equal(frame, quotes.requests(m.days, m.weeks))
    digest, counts = base.prior.load_books(m, frame, quotes.CACHE, quotes.jobs)
    m.votes = {}
    for i, picks in m.weeks.items():
        voters = defaultdict(set)
        for t in picks:
            voters[t.ticker].add(t.arm)
        m.votes.update({(i, s): len(v) for s, v in voters.items()})
    px, _, _, membership = base.ref.weekly.load(base.ref.END)
    up = (px.SPY > px.SPY.rolling(20).mean()).shift()
    trend = {d: bool(up.loc[day]) for d, day in zip(m.dates, m.days)}
    m.support = set(sector_filter(m, px, membership, trend))
    groups = {
        (d, r.symbol): "scheduled" if r.rule.startswith("new_") else "older"
        for i, d in enumerate(m.dates)
        for r, _, _ in m.plans27["BD"][i]
    }
    t = pd.read_csv(old.signals.check(prev.OUT / "trades.csv", TRADES)).query("label=='control'")
    scores = pd.DataFrame(confidence(m.dates, t, trend, groups))
    m.factors = {(r.day, r.arm): r.factor for r in scores.itertuples()}
    hashes.update(
        windows=WINDOWS,
        confidence=TRADES,
        quotes031=digest,
        updates031=counts,
        eligible_reserve=len(m.support),
    )
    return scores


def size(goal, flags, confirmed, strong, factor):
    flexible = "B" in flags and strong
    boost = MULT.get(flags[:1], 1) if confirmed else 1
    if flexible:
        boost = max(boost, 1.5)
    cap = 1500 if flexible else 1000
    return base.ex.tick(min(cap, goal * boost * (factor if "C" in flags else 1)))


def add_limit(book, opening, start, cost):
    obs = old.observation(book, opening, start)
    if obs and book.at(start, 5)[0] >= max(opening, cost * 1.0025):
        return obs[3]
    return None


class Replay(prev.Replay):
    def __init__(self, m, label, case, schedule):
        # The earlier allocator supplies the unmodified initial event pass only.
        super().__init__(m, "control", case, schedule)
        self.rules = label if label != "control" else ""
        self.added = set()

    def event_goal(self, s, g, initial):
        if g == 2:
            return initial
        confirmed = s in self.m.confirmed[self.i]
        factor = self.m.factors.get((self.day, ("older", "scheduled")[g]), 1)
        return size(initial, self.rules, confirmed, confirmed, factor)

    def reserve(self, arm, s, target, limit, decision, deadline, market=False):
        flexible = False
        if arm in base.WEEK and deadline == 300:
            count = self.m.votes[self.i, s]
            flexible = count >= 3
            target = size(
                target, self.rules, count >= 2, flexible, self.m.factors.get((self.day, arm), 1)
            )
        if arm == "rotation" and deadline == 1020:
            flexible = s in self.m.confirmed[self.i]
        limits = dict(order_cap=1500, ticker_cap=2500) if flexible and "B" in self.rules else {}
        return super().reserve(arm, s, target, limit, decision, deadline, market, **limits)

    def progressive(self):
        m, i, day = self.m, self.i, self.day
        groups = defaultdict(list)
        for t in self.live:
            if t.arm in FIXED and i < t.end and i - t.start < 3:
                groups[t.ticker].append(t)
        for s, lots in groups.items():
            t = lots[0]
            key = t.end, s
            if key in self.added or s in self.closed or s in m.due.get(day, set()):
                continue
            assert all((u.end, u.exit_min) == (t.end, t.exit_min) for u in lots)
            book = m.bidask[day, "add", s]
            opening = m.raw_open.get((day, s))
            if not opening:
                continue
            invested = sum(u.amount for u in lots)
            cost = invested / (sum(u.units for u in lots) * self.scale(s))
            limit = add_limit(book, opening, self.start, cost)
            if not limit:
                continue
            sector = self.sector(s)
            used = sum(u.amount for u in self.shadow if self.sector(u.ticker) == sector)
            goal = base.ex.tick(min(1000, invested, 2500 - used))
            held = sum(u.amount for u in self.shadow if u.ticker == s)
            if sector == "other" or min(goal, 2000 - held) < 150:
                continue
            request = self.reserve(t.arm, s, goal, limit, 1800 + self.start, 1860)
            if not request:
                continue
            row, qty = request
            self.added.add(key)
            row.update(mode30="progressive", basis=cost)
            hit = book.execute(
                row["send"] - 1800 + self.delay, 60, limit, row["budget"], self.case == "strict"
            )
            if hit:
                self.buy(
                    t.arm,
                    s,
                    qty,
                    hit.price,
                    self.scale(s),
                    t.end,
                    t.exit_min,
                    row,
                    hit,
                    row["budget"],
                )
            else:
                row["status"] = "expired"

    def allocate(self):
        super().allocate()
        if "D" not in self.rules and "E" not in self.rules:
            return
        self.context()
        self.start = self.schedule[self.i]
        if "D" in self.rules:
            self.progressive()
        if "E" in self.rules:
            extra = prev.room(sum(t.amount for t in self.shadow))
            if extra <= 0:
                return
            self.event_cap = 7500
            self.caps = [0, 0, self.used[2] + extra]
            for r, j, g in self.m.reserve30[self.i]:
                if self.r_count >= 4 or self.caps[2] - self.used[2] < 150:
                    break
                if (self.i, r.symbol) in self.m.support:
                    self.later(r, j, g, "reserve")
