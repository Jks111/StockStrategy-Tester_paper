"""030. Allocate unused capital using information available at each entry window."""

from collections import Counter, defaultdict, deque

import allocation_029 as prev
import pandas as pd
import quotes_030 as quotes

old, base, OUT = prev.old, prev.base, quotes.OUT
LABELS = ["control", "cd", "uncapped", *old.VARIANTS]
SHADOW = "565cc5fb39560a247a7a21365b4f54690d05a93d6ba1dbee21fd57420483c703"
RESERVE = "f86fb9e5a643f42a063d721eda71003d45d9a28fca5a07c32867076a13b3671f"


def history(days, events, exits):
    # A recovered name can appear at 20 different start seconds. Give it one vote.
    observed = events[(events.label == "B") & (events.case == "base") & events.retry].copy()
    observed["ret"] = observed.net / observed.amount
    pending = defaultdict(list)
    for (day, s, rule), ret in observed.groupby(["day", "symbol", "rule"]).ret.mean().items():
        end = exits[day, s, rule]
        assert day <= end
        pending[end].append((rule, ret))
    results = defaultdict(lambda: deque(maxlen=10))
    for day in days:
        for rule, window in results.items():
            yield dict(day=day, rule=rule, n=len(window), mean=sum(window) / len(window))
        for rule, ret in pending[day]:
            results[rule].append(ret)


def nominations(m, frame):
    idx = {day: i for i, day in enumerate(m.dates)}
    m.reserve30 = defaultdict(list)
    for r in frame.itertuples():
        assert r.symbol not in m.due.get(r.day, set())
        m.reserve30[idx[r.day]].append((r, idx[r.exit], 2))
    m.alternates = []
    m.confirmed = []
    weekly = set()
    exits = {}
    for i, day in enumerate(m.dates):
        if i in m.weeks:
            weekly = {r.ticker for r in m.weeks[i]}
        votes = defaultdict(set)
        for s in weekly:
            votes[s].add("weekly")
        for r, _, _ in m.reserve30[i]:
            votes[r.symbol].add("reserve")
        originals = {r.symbol for r, _, _ in m.plans27["BD"][i]}
        for r, j, _ in m.plans27["BD"][i]:
            exits[day, r.symbol, r.rule] = m.dates[j]
        alternatives = []
        for group, rows in enumerate([m.events24[i], m.events25[i]]):
            for r, j in rows:
                if r.rule == "P":
                    continue
                # Related peer rules count once, including the scheduled consensus.
                family = (
                    {"A": "peer", "B": "peer", "C": "network", "D": "insider"}
                    if group
                    else {"A": "drift", "B": "peer", "C": "insider", "D": "index", "E": "news"}
                )
                votes[r.symbol].add(family[r.rule])
                if r.symbol not in originals and r.rule in ("AC" if group else "AE"):
                    if group:
                        r = r._replace(rule="new_" + r.rule)
                    alternatives.append((r, j, group))
        m.alternates.append(alternatives)
        m.confirmed.append({s for s, v in votes.items() if len(v) >= 2})
    return exits


def screen(frame, prices):
    # Apply after ranking so the original six names remain the entire opportunity set.
    vol = prices.pct_change(fill_method=None).rolling(20).std().shift(3)
    eligible = [vol.at[pd.Timestamp(r.day), r.symbol] >= 0.005 for r in frame.itertuples()]
    return frame.loc[eligible]


def prepare(m, hashes):
    check = old.signals.check
    frame = pd.read_csv(check(OUT / "reserve.csv", RESERVE)).assign(rule="R")
    frame = screen(frame, base.ref.weekly.load(base.ref.END)[0])
    assert len(frame) == 2664
    hashes["screened"] = len(frame)
    exits = nominations(m, frame)
    archive = pd.read_csv(check(prev.OUT / "events.csv", SHADOW))
    scores = pd.DataFrame(history(m.dates, archive, exits))
    m.enabled = {(r.day, r.rule) for r in scores.itertuples() if r.n >= 3 and r.mean > 0}
    digest, counts = base.prior.load_books(m, quotes.universe(), quotes.CACHE, quotes.jobs)
    hashes.update(reserve=RESERVE, shadow=SHADOW, quotes030=digest, updates030=counts)
    return scores


def room(invested):
    return 5800 - invested if invested < 5000 else 0


class Replay(prev.Replay):
    def context(self):
        self.reset_shadow()
        self.blocked = self.closed | {t.ticker for t in self.live}
        if self.pending:
            self.blocked.add(self.pending[1])
        self.sectors = set()
        self.used = [0.0, 0.0, 0.0]
        self.r_count = 0
        for t in self.live:
            if t.arm == "rotation":
                g = self.origins[t.start, t.ticker]
                self.used[g] += t.amount
                if g == 2:
                    self.r_count += 1
                else:
                    self.sectors.add(self.sector(t.ticker))
        self.event_cap = 3000 + self.used[2]

    def event_goal(self, s, g, initial):
        if "D" in self.flags and s in self.m.confirmed[self.i]:
            return min(1000, initial * 1.5)
        return initial

    def submit(self, r, j, g, sec, limit, mode):
        s = r.symbol
        sector = self.sector(s)
        reserve = g == 2
        if s in self.blocked or sector == "other":
            return "skip"
        if not reserve and (sector in self.sectors or len(self.sectors) >= 4):
            return "skip"
        initial = 1000 if reserve else prev.target("D", g, self.env, 1, self.winner)
        goal = self.event_goal(s, g, initial)
        amount = base.ex.tick(max(0, min(goal, self.caps[g] - self.used[g])))
        self.offset = sec
        late = mode in ("refresh", "alternate", "reserve")
        sent = self.single(
            "rotation",
            s,
            amount,
            j,
            30 if late else 16,
            self.m.minutes[j] - 15,
            limit,
            event_window="refresh" if late else "buy",
        )
        self.offset = 0
        row = self.orders[-1]
        row.update(
            rule=r.rule,
            mode30=mode,
            confirmed=goal > initial,
            group_cap=self.caps[g],
            event_cap=self.event_cap,
        )
        if sent:
            self.blocked.add(s)
            self.used[g] += row["budget"]
            assert self.used[g] <= self.caps[g] + 1e-5 and sum(self.used) <= self.event_cap + 1e-5
            if reserve:
                self.r_count += 1
            else:
                self.sectors.add(sector)
            if row["status"] == "filled":
                self.origins[self.i, s] = g
                self.events_log.append((self.day, s, g, r.rule, mode, goal > initial))
        return row["status"]

    def later(self, r, j, g, mode):
        s = r.symbol
        if s in self.blocked:
            return False
        q = old.observation(
            self.m.bidask[self.day, "refresh", s], self.m.raw_open.get((self.day, s)), self.start
        )
        if not q:
            self.log("rotation", s, "no_signal", rule=r.rule, mode30=mode)
            return False
        return self.submit(r, j, g, self.start, q[3], mode) in ("filled", "expired")

    def allocate(self):
        m, i, day = self.m, self.i, self.day
        self.flags = "" if self.label == "control" else self.label
        plans = m.plans27["BD"][i]
        if not plans and "E" not in self.flags:
            return
        self.start = self.schedule[i]
        self.env = m.env29.get(day, 0)
        weekly = sum(t.amount for t in self.live if t.arm in base.WEEK)
        self.caps, self.winner = prev.budget(
            "D", self.env, [m.recent29[day, k] for k in (0, 1)], weekly
        )
        self.context()
        choices = []
        misses = []
        for rank, (r, j, _) in enumerate(plans):
            s = r.symbol
            sector = self.sector(s)
            if (
                s in self.blocked
                or sector == "other"
                or sector in self.sectors
                or len(self.sectors) >= 4
            ):
                continue
            g = int(r.rule.startswith("new_"))
            monitor = "A" in self.flags and (day, r.rule) in m.enabled
            answer = m.lookup29(day, s, r.rule, self.start, monitor, False)
            if not answer:
                self.log("rotation", s, "no_signal", rule=r.rule, mode30="first")
                misses.append((r, j, g))
            else:
                sec, limit = answer
                choices.append((sec, rank, r, j, g, limit))
        for sec, _, r, j, g, limit in sorted(choices):
            mode = "retry" if sec > self.start else "first"
            if self.submit(r, j, g, sec, limit, mode) == "expired":
                misses.append((r, j, g))
        if not (misses and ("C" in self.flags or "B" in self.flags)) and "E" not in self.flags:
            return
        self.context()  # All 09:46 attempts expired or filled before the second window.
        slots = Counter()
        for r, j, g in misses:
            if "C" not in self.flags or not self.later(r, j, g, "refresh"):
                slots[g] += 1
        if "B" in self.flags:
            for r, j, g in m.alternates[i]:
                if slots[g] and self.later(r, j, g, "alternate"):
                    slots[g] -= 1
        if "E" in self.flags:
            # Reserve all simultaneous orders, even those which subsequently expire.
            extra = room(sum(t.amount for t in self.shadow))
            if extra > 0:
                self.event_cap = 7500
                self.caps.append(self.used[2] + extra)
                for r, j, g in m.reserve30[i]:
                    if self.r_count >= 4 or self.caps[2] - self.used[2] < 150:
                        break
                    self.later(r, j, g, "reserve")
