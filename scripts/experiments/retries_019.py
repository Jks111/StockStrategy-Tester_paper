"""Cycle 019. Replay weekly order retries against the frozen cycle 018 quotes, offline."""

import hashlib
import json
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
from pathlib import Path

import execution_018 as ex
import numpy as np
import pandas as pd

ref = ex.ref
OUT = ex.OUT.parent / "ql-cycle-019"
PRIOR = "6e46a077aefc3310a09748352e58808c7604b766c71b7d61c140e21ea30a7239"
CASES = ("base", "double", "slow", "strict", "offset", "sip_ask")


@dataclass(frozen=True)
class Design:
    label: str
    rule: str
    independent: bool = True
    selective: bool = False
    quiet: bool = False


DESIGNS = (
    Design("current", "cap", False),
    Design("patient", "patient", False),
    Design("A", "retry", False),
    Design("B", "patient"),
    Design("C", "ladder"),
    Design("D", "patient", selective=True),
    Design("E", "patient", quiet=True),
    Design("F", "full", selective=True, quiet=True),
    Design("AB", "retry"),
    Design("ABQ", "retry", quiet=True),
    Design("CQ", "ladder", quiet=True),
    Design("DQ", "patient", selective=True, quiet=True),
    Design("F_noQ", "full", selective=True),
    Design("currentQ", "cap", False, quiet=True),
)
# Boundaries are effective cancel confirmations. The prior bid remains live up to that time.
STEPS = {
    "cap": ((0, 0),),
    "patient": ((0, 20),),
    "retry": ((0, 20), (60, 0)),
    "ladder": ((0, 30), (40, 20), (80, 10), (120, 5)),
    "full": ((0, 30), (40, 20), (80, 10), (120, 5), (160, 0)),
}


def eligible(book, sec):
    if not book.reference or not book.ratio or sec >= book.deadline:
        return None
    q = book.signal.at(sec, book.age)
    if q and book.reference * 0.99 <= q[1] <= ex.tick(book.reference * 1.01):
        return q
    return None


def first_rule(design, book, sec, ask):
    if design.rule == "cap":
        return "cap"
    last = book.closes.get(sec // 60 - 1)
    if not last:
        return None
    first = book.closes.get(0)
    if design.selective and first and first > book.reference and ask >= first:
        return "cap"
    return design.rule if sec >= book.start + 20 else None


@dataclass
class Intent:
    rule: str
    start: int
    anchor: float
    slots: list
    order: ex.Order | None = None
    count: int = 0


def attempt(intent, book, sec, quote, case):
    steps = STEPS[intent.rule]
    phase = max(i for i, (start, _) in enumerate(steps) if sec >= intent.start + start)
    bp = steps[phase][1]
    end = book.deadline
    if phase + 1 < len(steps):
        end = min(end, intent.start + steps[phase + 1][0])
    cap = ex.tick(book.reference * 1.01)
    limit = min(cap, ex.tick(intent.anchor * (1 - bp / 10000))) if bp else cap
    dollars = sum(amount for _, amount in intent.slots)
    return book.at_limit(sec, end, limit, *quote, dollars, case), bp


def recycled_amounts(plans, markets, day):
    """Pro-rate only missing first bars, within each basket, before polling."""
    total, valid = defaultdict(float), defaultdict(float)
    for t in plans:
        total[t.arm] += t.amount
        if markets[day, t.ticker].reference:
            valid[t.arm] += t.amount
    return [
        min(1000, np.floor(t.amount * total[t.arm] / valid[t.arm] * 100 + 1e-8) / 100)
        if markets[day, t.ticker].reference
        else 0.0
        for t in plans
    ]


def reserve(shadow, plans, indices, sizes):
    """Apply the same caps and fee debits to a temporary account with all outstanding slots."""
    slots = []
    for n in indices:
        t = plans[n]
        if shadow.book(t.arm, t.ticker, 1.0, sizes[n], t.j):
            slots.append((n, shadow.live[-1].amount))
    return slots


class Portfolio(ex.Portfolio):
    def __init__(self, m, design, case, recycle=False):
        super().__init__(m, quiet=ex.Policy(15) if design.quiet else None, case=case)
        self.design = design
        self.recycle = recycle
        self.attempts = []
        self.offset = 10 if case == "offset" else 0

    def candidate_fill(self, symbol, size, bars):
        if not self.offset:
            return super().candidate_fill(symbol, size, bars)
        book = self.m.market18[self.i, symbol]
        order = book.first(ex.Policy(15, self.offset), size, self.market_case)
        self.logs.append(ex.describe(self.m, self.i, symbol, "quiet", order, size))
        if order.fill:
            return int(order.fill.second // 60), order.fill.price * (1 + self.bp) / book.reference
        return None

    def planned_sizes(self, plans):
        return (
            recycled_amounts(plans, self.m.market18, self.i)
            if self.recycle
            else [t.amount for t in plans]
        )

    def primary(self):
        plans = self.m.weeks[self.i]
        sizes = self.planned_sizes(plans)
        groups = defaultdict(list)
        for n, t in enumerate(plans):
            groups[t.ticker].append(n)
        # Each ticker has a single active bid. A reservation lasts through all its
        # repricings until filled or the common cutoff. Never spend the same cash twice.
        shadow = copy(self)
        shadow.live = self.live.copy()
        shadow.stats = self.stats.copy()
        intents, final, blocked = {}, {}, set()
        for sec in range(60 + self.offset, 300, 20):
            # Use only state observable at the poll. Filled orders take 0.5 s to acknowledge.
            busy = any(
                (x.order.fill.second + 0.5 if x.order.fill else x.order.expiry) > sec
                for x in intents.values()
            )
            for symbol, indices in groups.items():
                book = self.m.market18[self.i, symbol]
                x = intents.get(symbol)
                if x and (x.order.expiry > sec or x.order.fill):
                    continue
                q = eligible(book, sec)
                if not q:
                    continue
                if x is None:
                    rule = first_rule(self.design, book, sec, q[1])
                    if not rule:
                        continue
                    if busy and not self.design.independent:
                        blocked.add(symbol)
                        continue
                    slots = reserve(shadow, plans, indices, sizes)
                    funded = {n for n, _ in slots}
                    for n in indices:
                        if n not in funded:
                            final[n] = (ex.Order("budget"), 0.0, 0)
                    if not slots:
                        continue
                    anchor = book.closes.get(sec // 60 - 1, book.reference)
                    x = intents[symbol] = Intent(rule, sec, anchor, slots)
                order, bp = attempt(x, book, sec, q, self.market_case)
                assert not x.order or (not x.order.fill and x.order.expiry <= sec)
                x.order = order
                x.count += 1
                dollars = sum(amount for _, amount in x.slots)
                self.attempts.append(
                    dict(
                        **ex.describe(self.m, self.i, symbol, "weekly", order, dollars),
                        rule=x.rule,
                        number=x.count,
                        discount=bp,
                        slots=len(x.slots),
                    )
                )
                for n, amount in x.slots:
                    final[n] = order, amount, x.count
        for n, t in enumerate(plans):
            if n not in final:
                book = self.m.market18[self.i, t.ticker]
                status = "pending" if t.ticker in blocked else "no_signal"
                if not book.reference or not book.ratio:
                    status = "no_open"
                final[n] = ex.Order(status), 0.0, 0
        for n, (order, amount, count) in sorted(
            final.items(),
            key=lambda item: (item[1][0].fill.second if item[1][0].fill else np.inf, item[0]),
        ):
            t = plans[n]
            record = ex.describe(self.m, self.i, t.ticker, t.arm, order, amount)
            record.update(attempts=count, planned=sizes[n])
            self.logs.append(record)
            if order.fill:
                f = order.fill
                price = f.price * self.m.market18[self.i, t.ticker].ratio * (1 + self.bp)
                ok = self.book(t.arm, t.ticker, price, amount, t.j, int(f.second // 60), t.at_open)
                assert ok and self.live[-1].amount == amount
        assert self.cash >= shadow.cash - 1e-6


def verify(trades, orders, attempts, case):
    filled = orders[orders.status == "filled"]
    bought = trades[trades.arm.isin(ref.WEEKLY | {"independent"})]
    assert len(filled) == len(bought)
    assert (filled.execution <= filled.limit_price + 1e-9).all()
    assert (filled.observed_ask <= filled.limit_price + 1e-9).all()
    assert (filled.fill_time >= filled.decision + (5 if case == "slow" else 1)).all()
    assert (filled.fill_time < filled.expiry).all()
    assert (attempts.expiry <= 300).all()
    group = attempts.groupby(["day", "symbol"])
    assert (group.number.max() == group.size()).all()
    assert (attempts.decision >= group.expiry.shift().fillna(0)).all()
    assert (
        attempts.loc[attempts.status == "filled", "number"]
        == group.number.transform("max")[attempts.status == "filled"]
    ).all()
    assert (group.amount.nunique() == 1).all()


def screen(summary):
    data = summary.set_index(["case", "label", "period"]).to_dict("index")
    rows = []
    for design in DESIGNS[2:]:
        label = design.label

        def passes(period, stress):
            a = data["base", "current", period]
            b = data["base", label, period]
            return bool(
                b["net"] > a["net"]
                and b["utilization"] > a["utilization"]
                and b["drawdown"] <= 1.1 * a["drawdown"]
                and (
                    not stress or (b["no_best"] > 0 and data["double", label, period]["delta"] > 0)
                )
            )

        rows.append(
            dict(
                label=label,
                train=passes("2025", True),
                passed=passes("2025", False) and passes("2026", False) and passes("all", True),
                train_net=data["base", label, "2025"]["net"],
                forward_net=data["base", label, "2026"]["net"],
            )
        )
    result = pd.DataFrame(rows)
    result["selected"] = False
    if result.train.any():
        result.loc[result[result.train].train_net.idxmax(), "selected"] = True
    return result


def intervals(weekly):
    names = [name for name in weekly if name != "current"]
    values = np.column_stack([(weekly[k] - weekly["current"]).to_numpy() for k in names])
    n = len(values)
    rng = np.random.default_rng(19019)
    blocks = (rng.integers(0, n, (5000, (n + 3) // 4, 1)) + np.arange(4)) % n
    draws = values[blocks.reshape(5000, -1)[:, :n]].sum(axis=1)
    net = values.sum(axis=0)
    penalty = np.quantile((draws - net).max(axis=1), 0.95)
    lo, hi = np.quantile(draws, [0.025, 0.975], axis=0)
    return pd.DataFrame(dict(label=names, low95=lo, high95=hi, adjusted_low=net - penalty))


def evaluate(m, reference=None):
    OUT.mkdir(exist_ok=True)
    recycle = reference is not None
    dest = OUT / "recycled" if recycle else OUT
    dest.mkdir(exist_ok=True)
    controls = {} if reference is None else reference.copy()
    old = pd.read_csv(ref.weekly.check(ex.OUT / "summary.csv", PRIOR))
    rows, weekly = [], {}
    traces = defaultdict(list)
    original = m.market18
    for case in CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for design in DESIGNS:
            label = design.label
            r = Portfolio(m, design, case, recycle)
            daily, trades = r.run()
            trades["matched"] = list(ex.prev.original.matched(m, r, trades))
            orders, attempts = pd.DataFrame(r.logs), pd.DataFrame(r.attempts)
            verify(trades, orders, attempts, case)
            week = ex.prior.week_profit(daily)
            if label == "current" and not recycle:
                controls[case] = week
            benchmark = controls[case]
            if case == "base":
                weekly[label] = week
                for name, frame in (
                    ("orders", orders),
                    ("attempts", attempts),
                    ("daily", daily.reset_index()),
                    ("trades", trades),
                ):
                    traces[name].append(frame.assign(label=label))
            for period in ref.PERIODS:
                vals = ex.metrics(daily, trades, orders, period, benchmark)
                start, end = ref.PERIODS[period]
                subset = attempts[attempts.day.between(start, end)]
                retry = subset[(subset.number > 1) & (subset.status == "filled")]
                rows.append(
                    dict(
                        case=case,
                        label=label,
                        period=period,
                        **vals,
                        attempts=len(subset),
                        retries=(subset.number > 1).sum(),
                        retry_slots=retry.slots.sum(),
                    )
                )
        print(case, "complete", flush=True)
    m.market18 = original
    results = pd.DataFrame(rows)
    # Compare like-for-like history, including any impact of reserving cash before execution.
    baseline = old.query("case == 'base' and label=='fixed'").set_index("period")
    fields = ["net", "drawdown", "utilization", "w_filled"]
    check = (
        results.query("case == 'base' and label=='current'").set_index("period")[fields]
        - baseline[fields]
    )
    frames = dict(
        summary=results,
        intervals=intervals(
            {"current": controls["base"], **{"R" + k: v for k, v in weekly.items()}}
            if recycle
            else weekly
        ),
        prior_delta=check.reset_index(),
        **{k: pd.concat(v, ignore_index=True) for k, v in traces.items()},
    )
    if not recycle:
        assert check.abs().max().max() < 1e-6
        frames["screen"] = screen(results)
    hashes = dict(
        quotes=m.quote_digest,
        prior=PRIOR,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=ex.prev.CANDIDATES,
    )
    for name, frame in frames.items():
        path = dest / (name + ".csv")
        frame.to_csv(path, index=False, lineterminator="\n", float_format="%.8f")
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (dest / "manifest.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")
    print(check.round(4))
    if not recycle:
        print(frames["screen"])
    return controls


def write_view():
    fields = [
        "case",
        "label",
        "period",
        "net",
        "drawdown",
        "utilization",
        "active",
        "days",
        "w_filled",
        "q_filled",
        "retry_slots",
    ]
    frames = [
        pd.read_csv(folder / "summary.csv", usecols=fields).assign(allocation=name)
        for name, folder in (("original", OUT), ("recycled", OUT / "recycled"))
    ]
    data = pd.concat(frames, ignore_index=True).to_json(orient="records", double_precision=8)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    if template.count("/*DATA*/[]") != 1:
        raise ValueError("Invalid report template")
    page = template.replace("/*DATA*/[]", data.replace("<", r"\u003c"))
    (OUT / "report.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    data = ex.prev.load()
    ex.histories(data)
    baseline = evaluate(data)
    evaluate(data, baseline)
    write_view()
