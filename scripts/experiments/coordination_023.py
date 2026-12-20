"""023. Factorial offline replay of weekly pricing, transfers and complementary picks."""

import hashlib
import itertools
import json
from collections import Counter, defaultdict
from copy import copy
from functools import lru_cache
from pathlib import Path

import coordination_020 as tape
import coordination_022 as parent
import numpy as np
import pandas as pd

sim, ref, ex = parent.sim, parent.ref, parent.ex
OUT = parent.OUT.parent / "ql-cycle-023"
CONTROL = "25d6a659abcd40068f228edfdcca63576604b4f79b6bf38987e24f63d7fdf46f"
BASE = "reference"
CURRENT = "paper_rules"
FLAGS = "ABCDE"
VARIANTS = ["".join(combo) for n in range(1, 6) for combo in itertools.combinations(FLAGS, n)]


def discount(votes, vol, available):
    vol = vol if np.isfinite(vol) else 0.02
    bp = 20 + 5 * (2 - votes) + 500 * (vol - 0.02) - 5 * (available >= 3750)
    return min(40, max(5, round(bp)))


def room(plans, sizes, live):
    used = Counter()
    for t in live:
        used[t.ticker] += round(t.amount * 100)
    for t, size in zip(plans, sizes):
        used[t.ticker] += round(size * 100)
    return {s: max(0, 150000 - amount) for s, amount in used.items()}


def correlations(returns, day, held, names):
    if not held or not names:
        return {}
    k = returns.index.get_loc(day)
    hist = returns.iloc[max(0, k - 60) : k]
    basket = hist[list(held)].mean(axis=1, skipna=False)
    scores = {}
    for s in names:
        x = hist[s]
        mask = x.notna() & basket.notna()
        if mask.sum() < 50:
            continue
        corr = x[mask].corr(basket[mask])
        if np.isfinite(corr) and abs(corr) <= 0.30:
            scores[s] = corr
    return dict(sorted(scores.items(), key=lambda item: abs(item[1])))


def setup(m):
    coverage = ex.histories(m)
    late = tape.histories(m)
    print("Quote updates", coverage.updates.sum(), "additional", late.updates.sum(), flush=True)
    # Keep the IEX opening bar and prior-minute close in both eligibility tests.
    for key, book in m.feed_checks["iex"].items():
        consolidated = copy(book)
        consolidated.signal = book.book
        m.feed_checks["sip_ask"][key] = consolidated
    m.market18.update(m.feed_checks["iex"])
    prices = ref.weekly.load(ref.END)[0]
    returns = prices.pct_change(fill_method=None)

    @lru_cache(maxsize=None)
    def rank(i, held):
        return correlations(returns, m.days[i], held, m.ranks[i]["quiet"])

    m.rank23 = rank


class Replay(parent.Replay):
    def __init__(self, m, flags, case):
        super().__init__(copy(m), "select", "graded_move", case)
        self.flags = flags
        if "E" in flags:
            self.rule = "quiet"
            self.m.ranks = m.ranks.copy()

    def entry_rule(self, book, sec, ask, votes):
        if "A" not in self.flags:
            return super().entry_rule(book, sec, ask, votes)
        if votes >= 3:
            return "cap"
        return sim.first_rule(parent.DESIGNS["B"], book, sec, ask)

    def transfer_limits(self, plans, sizes):
        limits = {}
        if "B" in self.flags:
            limits["headroom"] = room(plans, sizes, self.live)
        if "D" in self.flags:
            limits["quarters"] = 3 if all(self.m.regime[self.i]) else 1
        return limits

    def bid(self, intent, book, sec, quote, votes, available):
        if "C" not in self.flags or intent.rule != "patient":
            return super().bid(intent, book, sec, quote, votes, available)
        bp = discount(votes, book.vol, available)
        limit = ex.tick(min(book.reference * 1.01, intent.anchor * (1 - bp / 10000)))
        dollars = sum(amount for _, amount in intent.slots)
        return book.at_limit(sec, book.deadline, limit, *quote, dollars, self.market_case), bp

    def allocate(self):
        if "E" not in self.flags or self.i not in self.m.ranks:
            return
        assert self.i not in self.m.weeks
        held = tuple(sorted({t.ticker for t in self.live if t.arm in ref.WEEKLY}))
        self.scores = self.m.rank23(self.i, held)
        self.m.ranks[self.i] = {"quiet": list(self.scores)}
        super().allocate()

    def candidate_fill(self, symbol, size, bars):
        book = self.m.market18[self.i, symbol]
        size = ex.tick(size)
        order = book.first(ex.Policy(15, self.offset), size, self.market_case)
        row = ex.describe(self.m, self.i, symbol, "quiet", order, size)
        row.update(correlation=self.scores[symbol], initial=size, planned=size, added=0)
        self.logs.append(row)
        if order.fill:
            # Convert on the consolidated opening scale, independent of signal feed.
            return int(order.fill.second // 60), order.fill.price * (1 + self.bp) / bars[0]["o"]
        return None


def verify(r, trades, orders, attempts, case):
    sim.verify(trades, orders, attempts, case)
    assert not orders.duplicated(["day", "symbol", "arm"]).any()
    assert not attempts.duplicated(["day", "symbol"]).any()
    assert (attempts.amount <= 2000.00001).all()
    assert (orders.amount <= 1000.00001).all()
    assert (orders.amount <= orders.planned + 1e-6).all()
    quiet = orders[orders.arm == "quiet"]
    if len(quiet):
        assert quiet.correlation.abs().le(0.30).all()
        assert quiet.expiry.le(1200).all() and quiet.amount.le(750).all()
        assert quiet.loc[quiet.decision > 0, "decision"].ge(960).all()
        assert quiet.groupby("day").amount.sum().le(3000.00001).all()
        assert (
            abs(
                quiet.loc[quiet.status == "filled", "amount"].sum()
                - trades.loc[trades.arm == "independent", "amount"].sum()
            )
            < 1e-5
        )
    if r.transfers:
        moves = pd.DataFrame(r.transfers)
        assert moves.groupby(["day", "arm", "second"]).change.sum().abs().max() < 1e-6


def verify_controls(summary):
    old = pd.read_csv(ref.weekly.check(parent.OUT / "summary.csv", CONTROL))
    fields = ["net", "drawdown", "utilization", "entries", "w_filled", "active", "overnight"]
    for label, name in [(BASE, "select:graded_move"), (CURRENT, parent.BASE)]:
        expected = old[old.label == name].set_index(["case", "period"])
        actual = summary[summary.label == label].set_index(["case", "period"])
        assert np.allclose(expected.loc[actual.index, fields], actual[fields], rtol=0, atol=1e-6)


def write_report():
    fields = [
        "label",
        "period",
        "case",
        "net",
        "delta",
        "utilization",
        "drawdown",
        "no_best",
        "entries",
        "buy_days",
        "active",
        "overnight",
        "exit_costs_both_sides",
        "q_filled",
        "w_filled",
    ]
    summary = pd.read_csv(OUT / "summary.csv", usecols=fields)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    assert template.count("/*DATA*/[]") == 1
    data = summary.to_json(orient="records", double_precision=8).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/[]", data), encoding="utf8")


def run():
    m = ex.prev.load()
    setup(m)
    original = m.market18
    results, weekly, traces = [], {}, defaultdict(list)
    for case in sim.CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for label in [BASE, CURRENT, *VARIANTS]:
            if label == CURRENT:
                r = parent.Replay(m, "cap", "equal", case)
            else:
                r = Replay(m, "" if label == BASE else label, case)
            daily, trades = r.run()
            trades["matched"] = 0.0
            orders = pd.DataFrame(r.logs)
            attempts = pd.DataFrame(r.attempts)
            verify(r, trades, orders, attempts, case)
            week = ex.prior.week_profit(daily)
            if label == BASE:
                benchmark = week
            if case == "base":
                if label != CURRENT:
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
            for p in parent.previous.PERIODS:
                metrics = ex.metrics(daily, trades, orders, p, benchmark)
                start, end = ref.PERIODS[p]
                subset = orders[orders.day.between(start, end)]
                results.append(
                    dict(
                        case=case,
                        label=label,
                        period=p,
                        **metrics,
                        moved=(subset.planned - subset.initial).clip(lower=0).sum(),
                        extra_filled=subset.added.sum(),
                    )
                )
        print(case, "done", flush=True)
    summary = pd.DataFrame(results)
    verify_controls(summary)
    screen = parent.qualify(summary, sim.intervals(weekly), BASE)
    OUT.mkdir(exist_ok=True)
    hashes = dict(
        control=CONTROL,
        quotes=m.quote_digest,
        added=m.history20,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=ex.prev.CANDIDATES,
        weekly=ref.old.SOURCES,
        sectors=ref.SECTORS,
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
