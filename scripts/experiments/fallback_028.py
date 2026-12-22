"""028. Five entry rules and all combinations on one historical account."""

from collections import Counter, deque
from functools import lru_cache

import quality_028 as quality

old, base = quality.old, quality.base


def decide(book, opening, start, flags, predict):
    """Stop at the first qualifying observation. No post-submission retries."""
    late = "B" in flags and start >= 10
    watch = late or "A" in flags
    recent = deque(maxlen=3)
    for sec in range(start, 56 if watch else start + 1):
        q = old.observation(book, opening, sec)
        if not q:
            recent.clear()
            continue
        ask, _, depth, limit = q
        if depth >= 1000:
            recent.append(ask)
        else:
            recent.clear()
        immediate = sec == start and not late
        if not immediate and (len(recent) < 3 or max(recent) > min(recent) * 1.001):
            continue
        if "E" in flags and predict(sec) < 0:
            continue
        return sec, limit, ("immediate" if immediate else "late" if late else "fallback")
    return None


def capacity(flags, scheduled, negative, used):
    amount = 750
    if "D" in flags:
        amount = 500 if scheduled else 1000
    if "C" in flags and scheduled and negative:
        amount /= 2
    if "D" in flags:
        amount = min(amount, (1000 if scheduled else 2000) - used)
    return max(0, base.ex.tick(amount))


def finder(m):
    @lru_cache(maxsize=350000)
    def lookup(day, s, second, policy):
        def prediction(sec):
            return m.predictions[day, s, sec]

        return decide(m.bidask[day, "buy", s], m.raw_open.get((day, s)), second, policy, prediction)

    return lookup


class Replay(base.Replay):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, base.BROKERS[0], True, case)
        self.schedule = schedule
        self.policy = "".join(k for k in "ABE" if k in label)
        self.flags = label
        self.origins = {}
        self.events_log = []

    def allocate(self):
        m, i = self.m, self.i
        start = self.schedule[i]
        self.reset_shadow()
        sectors = set()
        used = Counter()
        for t in self.live:
            if t.arm == "rotation":
                sectors.add(self.sector(t.ticker))
                used[self.origins[t.start, t.ticker]] += t.amount
        occupied = self.closed | {t.ticker for t in self.live}
        if self.pending:
            occupied.add(self.pending[1])
        choices = []
        for rank, (r, j, _) in enumerate(m.plans27["BD"][i]):
            s = r.symbol
            sector = self.sector(s)
            if s in occupied or sector == "other" or sector in sectors or len(sectors) >= 4:
                continue
            answer = m.lookup28(self.day, s, start, self.policy)
            if answer is None:
                self.log("rotation", s, "no_signal", rule=r.rule)
                continue
            sec, limit, mode = answer
            choices.append((sec, rank, s, j, limit, mode, r.rule))
        for sec, _, s, j, limit, mode, rule in sorted(choices):
            sector = self.sector(s)
            if s in occupied or sector in sectors or len(sectors) >= 4:
                continue
            scheduled = rule.startswith("new_")
            negative = scheduled and m.features27[self.day, s].environment < 0
            target = capacity(self.flags, scheduled, negative, used[scheduled])
            self.offset = sec
            sent = self.single("rotation", s, target, j, 16, m.minutes[j] - 15, limit)
            self.offset = 0
            row = self.orders[-1]
            row.update(
                rule=rule,
                mode=mode,
                start_second=start,
                predicted=m.predictions.get((self.day, s, sec)),
            )
            if sent:
                self.origins[i, s] = scheduled
                used[scheduled] += row["budget"]
                if "D" in self.flags:
                    assert used[scheduled] <= (1000 if scheduled else 2000) + 1e-5
                sectors.add(sector)
                occupied.add(s)
                if row["status"] == "filled":
                    self.events_log.append((self.day, s, scheduled, mode))
