"""022. Offline agreement weights, live-at-poll budget transfers and selective bids."""

import hashlib
import json
from collections import Counter, defaultdict
from copy import copy
from itertools import product
from pathlib import Path

import agreement_021 as previous
import numpy as np
import pandas as pd

sim, ref, ex = previous.sim, previous.ref, previous.ex
OUT = sim.OUT.parent / "ql-cycle-022"
CONTROL = "4748d31f403fa915312041ed31620e4a93552fc3dd4a30346fa608c77ce74d29"
ORIGINAL = "d41b66d9806ddd26fbeb58ffe175fb8eedb9226183ec33736f88eb7d45581c03"
RECYCLED = "aa5f8bde18bed42d2d0e088a810da11c2de8a2127945b63592d8d2b936efe61d"
MODES = ("cap", "cap_open", "select", "select_open")
RULES = (
    "equal",
    "graded",
    "priority",
    "cut25",
    "cut50",
    "cut75",
    "distinct",
    "move",
    "graded_move",
    "combined",
)
MOVE = {"move", "graded_move", "combined"}
BASE = "cap:equal"
LIMITS = {"adaptive": 3000, "followers": 1500, "joint": 1200, "mix": 1800}
DESIGNS = {d.label: d for d in sim.DESIGNS}


def factor(rule, n):
    if rule.startswith("cut"):
        return 1 - int(rule[3:]) / 100 if n == 1 else 1
    priority = 1.5 if n >= 3 else 1
    graded = 1 + (n - 1) * 0.25
    if rule == "combined":
        return graded * priority * (0.5 if n == 1 else 1)
    if rule == "priority":
        return priority
    if rule in {"graded", "graded_move", "distinct"}:
        return graded
    return 1


def targets(plans, rule, opens=None):
    raw, distinct = previous.votes(plans)
    counts = distinct if rule in {"distinct", "combined"} else raw
    total = Counter()
    weights = Counter()
    raw_sizes = []
    for t in plans:
        total[t.arm] += t.amount
        weight = t.amount * factor(rule, counts[t.ticker])
        if opens is not None and t.ticker not in opens:
            weight = 0
        weights[t.arm] += weight
        raw_sizes.append(weight)
    sizes = [
        min(1000, ex.tick(w * total[t.arm] / weights[t.arm])) if w else 0
        for t, w in zip(plans, raw_sizes)
    ]
    return counts, sizes


def move_cash(plans, counts, initial, sizes, ready, ineligible, *, quarters=2, headroom=None):
    """Integer cents. Only uncommitted donors and first submissions qualify."""
    assert not ready & ineligible
    donors = defaultdict(list)
    needs = defaultdict(list)
    for k, t in enumerate(plans):
        if t.ticker in ineligible and counts[t.ticker] < 3 and sizes[k] > 0:
            donors[t.arm].append(k)
        if t.ticker in ready and counts[t.ticker] >= 3 and sizes[k] > 0:
            needs[t.arm].append(k)
    amounts = [round(x * 100) for x in sizes]
    transferred = 0
    for arm, receivers in needs.items():
        # Missing or temporarily ineligible targets can lose their entire slot.
        # Prioritize the highest agreement and then retain frozen basket order.
        for r in sorted(receivers, key=lambda k: -counts[plans[k].ticker]):
            room = min(100000 - amounts[r], round(initial[r] * 100) * quarters // 4)
            symbol = plans[r].ticker
            if headroom is not None:
                room = min(room, headroom[symbol])
            for d in sorted(donors[arm], key=lambda k: counts[plans[k].ticker]):
                taken = min(room, amounts[d])
                amounts[r] += taken
                amounts[d] -= taken
                transferred += taken
                if headroom is not None:
                    headroom[symbol] -= taken
                room -= taken
                if not room:
                    break
    sizes[:] = [x / 100 for x in amounts]
    return transferred / 100


def signal(market, second):
    # Eligibility for a transfer never depends on later execution, exit or end-of-day data.
    if not market.reference:
        return None
    q = market.signal.at(second, market.age)
    if q and market.reference * 0.99 <= q[1] <= ex.tick(market.reference * 1.01):
        return q
    return None


class Replay(sim.Portfolio):
    def __init__(self, m, mode, rule, case):
        design = DESIGNS["D" if mode.startswith("select") else "current"]
        super().__init__(m, design, case, recycle=mode.endswith("_open"))
        self.rule22 = rule
        self.transfers = []

    def entry_rule(self, book, sec, ask, votes):
        return sim.first_rule(self.design, book, sec, ask)

    def transfer_limits(self, plans, sizes):
        return {}

    def bid(self, intent, book, sec, quote, votes, available):
        return sim.attempt(intent, book, sec, quote, self.market_case)

    def primary(self):
        # Reproduce 019's one-shot path with an explicit reallocation just before
        # each group of submissions. The simulation may see only acknowledged fills.
        m, i = self.m, self.i
        plans = m.weeks[i]
        groups = defaultdict(list)
        for k, t in enumerate(plans):
            groups[t.ticker].append(k)
        markets = {s: m.market18[i, s] for s in groups}
        opens = {s for s, b in markets.items() if b.reference} if self.recycle else None
        counts, initial = targets(plans, self.rule22, opens)
        sizes = initial.copy()
        shadow = copy(self)
        shadow.live = self.live.copy()
        shadow.stats = self.stats.copy()
        locked = set()
        orders = {}
        blocked = set()
        resume = 0
        for sec in range(60 + self.offset, 300, 20):
            if sec < resume and not self.design.independent:
                for s in groups.keys() - locked:
                    if sim.eligible(markets[s], sec):
                        blocked.add(s)
                continue
            ready = {}
            ineligible = set()
            for s in groups:
                if s in locked:
                    continue
                book = markets[s]
                q = signal(book, sec)
                if q is None:
                    ineligible.add(s)
                    continue
                rule = self.entry_rule(book, sec, q[1], counts[s])
                if rule and book.ratio:
                    ready[s] = (rule, q)
            if ready and ineligible and self.rule22 in MOVE:
                before = sizes.copy()
                moved = move_cash(
                    plans, counts, initial, sizes, set(ready), ineligible,
                    **self.transfer_limits(plans, sizes),
                )
                if moved:
                    assert abs(sum(sizes) - sum(before)) < 1e-6
                    for k, t in enumerate(plans):
                        if before[k] != sizes[k]:
                            assert t.ticker not in locked
                            self.transfers.append(
                                dict(
                                    day=m.dates[i],
                                    second=sec,
                                    arm=t.arm,
                                    symbol=t.ticker,
                                    before=before[k],
                                    after=sizes[k],
                                    change=sizes[k] - before[k],
                                )
                            )
            available = 7500 - shadow.used(ref.WEEKLY | ref.EXTRA)
            for s, (rule, q) in ready.items():
                book = markets[s]
                indices = groups[s]
                locked.add(s)
                slots = sim.reserve(shadow, plans, indices, sizes)
                for k in indices:
                    orders[k] = (ex.Order("budget"), 0.0)
                if not slots:
                    continue
                anchor = book.closes.get(sec // 60 - 1, book.reference)
                intent = sim.Intent(rule, sec, anchor, slots)
                order, bp = self.bid(intent, book, sec, q, counts[s], available)
                resume = max(resume, order.fill.second + 0.5 if order.fill else order.expiry)
                total = sum(x for _, x in slots)
                self.attempts.append(
                    dict(
                        **ex.describe(m, i, s, "weekly", order, total),
                        rule=rule,
                        number=1,
                        discount=bp,
                        slots=len(slots),
                    )
                )
                for k, amount in slots:
                    orders[k] = order, amount
        for k, t in enumerate(plans):
            if k not in orders:
                b = markets[t.ticker]
                status = "pending" if t.ticker in blocked else "no_signal"
                if not b.reference or not b.ratio:
                    status = "no_open"
                orders[k] = ex.Order(status), 0.0
        for k, (order, amount) in sorted(
            orders.items(), key=lambda x: (x[1][0].fill.second if x[1][0].fill else np.inf, x[0])
        ):
            t = plans[k]
            row = ex.describe(m, i, t.ticker, t.arm, order, amount)
            row.update(
                initial=initial[k],
                planned=sizes[k],
                votes=counts[t.ticker],
                added=max(0, amount - initial[k]) if order.fill else 0.0,
            )
            self.logs.append(row)
            if order.fill:
                fill = order.fill
                price = fill.price * markets[t.ticker].ratio * (1 + self.bp)
                ok = self.book(
                    t.arm, t.ticker, price, amount, t.j, int(fill.second // 60), t.at_open
                )
                assert ok and self.live[-1].amount == amount
        assert self.cash >= shadow.cash - 1e-6
        assert all(self.used({a}) <= limit + 1e-6 for a, limit in LIMITS.items())


def qualify(summary, intervals, base=BASE):
    lookup = summary.set_index(["case", "label", "period"]).to_dict("index")

    def passed(label, p):
        a, b = lookup["base", label, p], lookup["base", base, p]
        return bool(
            a["delta"] > 0
            and a["utilization"] > b["utilization"]
            and a["drawdown"] <= 1.1 * b["drawdown"]
            and a["no_best"] > 0
            and lookup["double", label, p]["delta"] > 0
        )

    rows = []
    for name in intervals.label:
        rows.append(
            dict(
                label=name,
                train=passed(name, "2025"),
                forward=passed(name, "2026"),
                pooled=passed(name, "all"),
                net25=lookup["base", name, "2025"]["net"],
            )
        )
    screen = pd.DataFrame(rows).merge(intervals, on="label", validate="one_to_one")
    candidates = screen[screen.train]
    choice = base if candidates.empty else candidates.loc[candidates.net25.idxmax(), "label"]
    screen["selected"] = screen.label == choice
    screen["passes"] = screen.train & screen.forward & screen.pooled & (screen.adjusted_low > 0)
    print("Selected for 2026", choice, "passed", list(screen[screen.passes].label), flush=True)
    return screen


def verify_controls(summary):
    controls = (
        ("cap:equal", previous.OUT / "summary.csv", CONTROL, "current"),
        ("cap:graded", previous.OUT / "summary.csv", CONTROL, "graded"),
        (
            "select:equal",
            sim.OUT / "summary.csv",
            ORIGINAL,
            "D",
        ),
        ("select_open:equal", sim.OUT / "recycled/summary.csv", RECYCLED, "D"),
        ("cap_open:equal", sim.OUT / "recycled/summary.csv", RECYCLED, "current"),
    )
    fields = ["net", "drawdown", "utilization", "entries", "w_filled", "active"]
    for label, path, digest, name in controls:
        refdata = pd.read_csv(ref.weekly.check(path, digest))
        old = refdata[refdata.label == name].set_index(["case", "period"])
        new = summary[summary.label == label].set_index(["case", "period"])
        assert np.allclose(old.loc[new.index, fields], new[fields], rtol=0, atol=1e-6), label


def write_report():
    fields = [
        "label",
        "mode",
        "rule",
        "period",
        "case",
        "net",
        "delta",
        "utilization",
        "drawdown",
        "entries",
        "days",
        "active",
        "w_filled",
        "exit_costs_both_sides",
        "vs_mode_net",
        "no_best",
        "moved",
        "extra_filled",
    ]
    summary = pd.read_csv(OUT / "summary.csv", usecols=fields)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    assert template.count("/*DATA*/[]") == 1
    data = summary.to_json(orient="records", double_precision=8).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/[]", data), encoding="utf8")


def run():
    m = ex.prev.load()
    ex.histories(m)
    original = m.market18
    results = []
    weekly = {}
    traces = defaultdict(list)
    for case in sim.CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for mode, rule in product(MODES, RULES):
            label = mode + ":" + rule
            r = Replay(m, mode, rule, case)
            daily, trades = r.run()
            trades["matched"] = 0.0
            orders = pd.DataFrame(r.logs)
            attempts = pd.DataFrame(r.attempts)
            sim.verify(trades, orders, attempts, case)
            assert not orders.duplicated(["day", "symbol", "arm"]).any()
            assert not attempts.duplicated(["day", "symbol"]).any()
            assert (attempts[attempts.status == "filled"].amount <= 2000.00001).all()
            assert (orders.amount <= 1000.00001).all()
            assert (orders.amount <= orders.planned + 1e-6).all()
            if r.transfers:
                moves = pd.DataFrame(r.transfers)
                assert moves.groupby(["day", "arm", "second"]).change.sum().abs().max() < 1e-6
            week = ex.prior.week_profit(daily)
            if label == BASE:
                benchmark = week
            if case == "base":
                weekly["current" if label == BASE else label] = week
                for key, frame in (
                    ("orders", orders),
                    ("trades", trades),
                    ("daily", daily.reset_index()),
                    ("transfers", pd.DataFrame(r.transfers)),
                    ("attempts", attempts),
                ):
                    if len(frame):
                        traces[key].append(frame.assign(label=label))
            for p in previous.PERIODS:
                metrics = ex.metrics(daily, trades, orders, p, benchmark)
                start, end = ref.PERIODS[p]
                subset = orders[orders.day.between(start, end)]
                results.append(
                    dict(
                        case=case,
                        label=label,
                        mode=mode,
                        rule=rule,
                        period=p,
                        **metrics,
                        moved=(subset.planned - subset.initial).clip(lower=0).sum(),
                        extra_filled=subset.added.sum(),
                    )
                )
        print(case, "done", flush=True)
    summary = pd.DataFrame(results)
    verify_controls(summary)
    baselines = summary[summary.rule == "equal"].set_index(["case", "mode", "period"])
    for metric in ("net", "drawdown", "utilization"):
        summary["vs_mode_" + metric] = (
            summary[metric]
            - summary.join(
                baselines[[metric]].rename(columns={metric: "control"}),
                on=["case", "mode", "period"],
            ).control
        )
    intervals = sim.intervals(weekly)
    screen = qualify(summary, intervals)
    OUT.mkdir(exist_ok=True)
    hashes = dict(
        controls=[CONTROL, ORIGINAL, RECYCLED],
        quotes=m.quote_digest,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=ex.prev.CANDIDATES,
        weekly=ref.old.SOURCES,
    )
    for name, frame in dict(
        summary=summary,
        screen=screen,
        **{k: pd.concat(v, ignore_index=True) for k, v in traces.items()},
    ).items():
        path = OUT / (name + ".csv")
        frame.to_csv(path, index=False, lineterminator="\n", float_format="%.8f")
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")
    write_report()
    print(hashes["summary.csv"], flush=True)


if __name__ == "__main__":
    run()
