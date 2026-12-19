"""Cycle 020. Offline account replay on pinned historical stock quotes."""

import gzip
import hashlib
import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import iex_020
import numpy as np
import pandas as pd
import quotes_020 as tape
import retries_019 as prior

ex = prior.ex
ref = prior.ref
OUT = tape.OUT
HISTORY = "bbf8231ba2a0fbb564eaee1fb364916fa2676a817ff83cd2ea2a8a106514c20c"
CONTROL = "d41b66d9806ddd26fbeb58ffe175fb8eedb9226183ec33736f88eb7d45581c03"
RESIZED = "aa5f8bde18bed42d2d0e088a810da11c2de8a2127945b63592d8d2b936efe61d"
CASES = (*prior.CASES, "iex", "caps")
ARM_LIMITS = {"adaptive": 3000, "mix": 1800, "followers": 1500, "joint": 1200}
RULES = {
    "current": "",
    "parent": "",
    "patient": "",
    **{k: k for k in "ABCDE"},
    "F": "ABCDE",
    **{"omit_" + k: "ABCDE".replace(k, "") for k in "ABCDE"},
}


def histories(m):
    coverage = []
    digest = hashlib.sha256()
    m.late = {}
    m.feed_checks["iex"] = {}
    m.feed_checks["caps"] = m.feed_checks["iex"]
    days = {day: i for i, day in enumerate(m.dates)}
    for day, feed, off, names in tape.source.jobs():
        if feed != "sip":
            continue
        weekly = off == 60
        i = days[day]
        opening = tape.source.schedule("XNYS", int(day[:4]))[day][0]
        units = 100 if day < "2025-11-03" else 1

        def read(kind):
            raw = gzip.decompress((tape.CACHE / f"{day}-{kind}.json.gz").read_bytes())
            digest.update(raw)
            data = json.loads(raw)
            if (data["day"], data["feed"], data["offset"]) != (day, kind, 960) or sorted(
                data["quotes"]
            ) != names:
                raise ValueError(day)
            rows = data["quotes"]
            coverage.append(
                dict(
                    day=day,
                    feed=kind,
                    weekly=weekly,
                    names=len(rows),
                    available=sum(bool(r) for r in rows.values()),
                    updates=sum(map(len, rows.values())),
                )
            )
            return rows

        iex = read("iex")
        if weekly:
            sip = read("sip")
        else:
            raw = (iex_020.DIR / f"{day}.json").read_bytes()
            digest.update(raw)
            bars = json.loads(raw)
        for name in names:
            s = name.replace(".", "-")
            market = m.market18[i, s]
            signal = ex.Series(iex[name], opening, units)
            if weekly:
                m.late[i, s] = ex.Market(
                    m,
                    i,
                    s,
                    False,
                    market.reference,
                    market.ratio,
                    market.closes,
                    signal,
                    ex.Series(sip[name], opening, units),
                    market.vol,
                )
            else:
                minutes = {
                    int((ex.instant(r["t"]) - opening).total_seconds() // 60): r
                    for r in bars.get(name, [])
                }
                m.feed_checks["iex"][i, s] = ex.Market(
                    m,
                    i,
                    s,
                    False,
                    minutes.get(0, {}).get("o"),
                    market.ratio,
                    {k: b["c"] for k, b in minutes.items()},
                    signal,
                    market.book,
                    market.vol,
                )
    m.history20 = digest.hexdigest()
    if m.history20 != HISTORY:
        raise ValueError(f"Cycle 020 history changed: {m.history20}")
    print("history", m.history20, len(coverage), flush=True)
    return pd.DataFrame(coverage)


def confidence(move, market):
    # The first completed minute is available before the first planned decision.
    return 1 + int(move > 0) + int(market.closes.get(0, 0) > market.reference)


def amounts(plans, books, day, features):
    budgets = defaultdict(float)
    eligible = defaultdict(float)
    weights = defaultdict(float)
    scores = []
    for t in plans:
        market = books[day, t.ticker]
        budgets[t.arm] += t.amount
        score = 0
        if market.reference:
            score = t.amount * confidence(features[day, t.ticker][0], market)
            eligible[t.arm] += t.amount
            weights[t.arm] += score
        scores.append(score)
    # Tilt only the dollars released by missing bars. Preserve funded base allocations.
    return [
        min(1000, t.amount + (budgets[t.arm] - eligible[t.arm]) * score / weights[t.arm])
        if score
        else 0
        for t, score in zip(plans, scores)
    ]


def history(trades, days, i):
    group = defaultdict(list)
    lo, hi = days[max(0, i - 20)], days[i]
    for t in trades:
        if not lo <= t["exit"] < hi:
            continue
        arm = t["arm"]
        if arm in ref.WEEKLY:
            group["weekly"].append(t)
            group[arm].append(t)
        elif arm == "independent":
            group["quiet"].append(t)
    return {
        k: sum(t["net"] for t in rows) / sum(t["amount"] for t in rows)
        for k, rows in group.items()
        if len(rows) >= 3
    }


def contest(recent):
    if not {"weekly", "quiet"} <= recent.keys():
        return 0
    return int(np.sign(recent["weekly"] - recent["quiet"]))


def multiplier(value, favorable):
    if favorable and value > 0:
        return 1.25
    if not favorable and value < 0:
        return 0.75
    return 1.0


def late_offer(book, sec):
    # Require a fresh IEX ask confirming a post-open recovery and a recent completed bar.
    q = prior.eligible(book, sec)
    if not q:
        return None
    k = sec // 60
    last = next((book.closes[j] for j in range(k - 1, k - 4, -1) if j in book.closes), None)
    if not last or not book.reference < last <= q[1]:
        return None
    return q, ex.tick(last * 0.999)


class Portfolio(prior.Portfolio):
    def __init__(self, m, label, case):
        self.features = RULES[label]
        self.label = label
        self.later = []
        self.policies = []
        self.tilt = 0
        self.recent = {}
        self.initial = {}
        design = next(
            d for d in prior.DESIGNS if d.label == ("current" if label == "current" else "DQ")
        )
        super().__init__(m, design, case, recycle=label != "current")

    def primary(self):
        i = self.i
        if self.label == "current":
            return super().primary()
        self.recent = history(self.trades, self.m.dates, i)
        self.tilt = contest(self.recent) if "C" in self.features else 0
        self.favorable = all(self.m.regime[i])
        select = self.label != "patient" and ("E" not in self.features or self.favorable)
        self.design = replace(self.design, selective=select)
        before = len(self.logs)
        super().primary()
        self.initial = self.logs[before:]
        self.policies.append(
            dict(
                day=self.m.dates[i],
                selective=select,
                tilt=self.tilt,
                favorable=self.favorable,
                weekly_return=self.recent.get("weekly"),
                quiet_return=self.recent.get("quiet"),
                requested=sum(r["planned"] for r in self.initial),
            )
        )

    def planned_sizes(self, plans):
        if not self.features:
            return super().planned_sizes(plans)
        sizes = (
            amounts(plans, self.m.market18, self.i, self.m.features)
            if "A" in self.features
            else super().planned_sizes(plans)
        )
        if "B" in self.features:
            sizes = [
                x * multiplier(self.recent.get(t.arm, 0), self.favorable)
                for x, t in zip(sizes, plans)
            ]
        factor = 1 + 0.20 * self.tilt
        if self.tilt < 0 and sum(sizes):
            factor = min(factor, 6000 / sum(sizes))
        return [min(1000, ex.tick(x * factor)) for x in sizes]

    def book(self, arm, s, buy, amount, end, *args, **kwargs):
        # Also invoked on 019's temporary reservation account before checking depth.
        if self.case == "caps" and arm in ARM_LIMITS:
            amount = min(amount, ARM_LIMITS[arm] - self.used({arm}))
        return super().book(arm, s, buy, amount, end, *args, **kwargs)

    def candidate_limit(self):
        return 750 - 250 * self.tilt

    def candidate_fill(self, symbol, size, bars):
        if self.case not in ("iex", "caps"):
            return super().candidate_fill(symbol, size, bars)
        book = self.m.market18[self.i, symbol]
        order = book.first(self.quiet_policy, round(size, 4), self.market_case)
        self.logs.append(ex.describe(self.m, self.i, symbol, "quiet", order, size))
        if order.fill:
            # Price mapping remains on the consolidated raw scale even if the decision uses IEX.
            return int(order.fill.second // 60), order.fill.price * (1 + self.bp) / bars[0]["o"]
        return None

    def allocate(self):
        if self.i in self.m.weeks and "D" in self.features:
            self.recover()
        super().allocate()

    def recover(self):
        i = self.i
        held = {t.ticker for t in self.live} | self.closed
        if self.pending:
            held.add(self.pending[1])
        targets = {r["symbol"] for r in self.initial if r["status"] == "expired"} - held
        by_symbol = {}
        for t in self.m.weeks[i]:
            if t.ticker in targets:
                by_symbol.setdefault(t.ticker, t)
        # One attempt per symbol. Require settlement of the morning orders before this new signal.
        cap = 6000 if self.tilt < 0 else 7500
        budget = min(
            cap - self.used(ref.WEEKLY | ref.EXTRA),
            self.cash - 1300 - (900 - self.used(ref.POOL)) - 300 - 3 * self.fee,
        )
        reserved = 0.0
        room = {arm: limit - self.used({arm}) for arm, limit in ARM_LIMITS.items()}
        chosen = set()
        for sec in range(960 + self.offset, 1200, 20):
            for s, t in by_symbol.items():
                if s in chosen:
                    continue
                size = ex.tick(min(500, budget - reserved))
                if len(chosen) >= 3 or size < 150:
                    return
                if self.case == "caps":
                    size = ex.tick(min(size, room[t.arm]))
                    if size < 150:
                        continue
                book = self.m.late[i, s]
                offer = late_offer(book, sec)
                if not offer:
                    continue
                q, limit = offer
                chosen.add(s)
                reserved += size
                room[t.arm] -= size
                order = book.at_limit(sec, 1200, limit, *q, size, self.market_case)
                record = ex.describe(self.m, i, s, t.arm, order, size)
                self.later.append(record)
                if order.fill:
                    f = order.fill
                    price = f.price * book.ratio * (1 + self.bp)
                    ok = self.book(
                        t.arm, s, price, size, t.j, int(f.second // 60), t.at_open, source="late"
                    )
                    assert ok and self.live[-1].amount == size


def screen(results):
    index = results.set_index(["case", "label", "period"]).to_dict("index")
    rows = []
    for label in RULES:
        if label == "current":
            continue

        def passes(period, stress=False):
            r = index["base", label, period]
            b = index["base", "current", period]
            return (
                r["net"] > b["net"]
                and r["utilization"] > b["utilization"]
                and r["drawdown"] <= 1.1 * b["drawdown"]
                and (
                    not stress or (r["no_best"] > 0 and index["double", label, period]["delta"] > 0)
                )
            )

        rows.append(
            dict(
                label=label,
                primary=label in tuple("ABCDEF"),
                train=passes("2025", True),
                passed=passes("2025") and passes("2026") and passes("all", True),
                train_net=index["base", label, "2025"]["net"],
                forward_net=index["base", label, "2026"]["net"],
            )
        )
    out = pd.DataFrame(rows)
    out["selected"] = False
    pool = out[out.primary & out.train]
    if len(pool):
        out.loc[pool.train_net.idxmax(), "selected"] = True
    return out


def controls(results):
    old = pd.read_csv(ref.weekly.check(prior.OUT / "summary.csv", CONTROL))
    resized = pd.read_csv(ref.weekly.check(prior.OUT / "recycled" / "summary.csv", RESIZED))
    for label, old_label, table in (
        ("current", "current", old),
        ("parent", "DQ", resized),
        ("patient", "E", resized),
    ):
        fields = ["net", "drawdown", "utilization", "entries", "w_filled", "q_filled"]
        a = results[(results.label == label) & results.case.isin(prior.CASES)].set_index(
            ["case", "period"]
        )
        b = table[table.label == old_label].set_index(["case", "period"])
        if not (a[fields] - b[fields]).abs().lt(1e-6).all().all():
            raise ValueError(f"Prior control changed: {label}")


def evaluate(m, coverage):
    rows, weekly = [], {}
    traces = defaultdict(list)
    original = m.market18
    for case in CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for label in RULES:
            r = Portfolio(m, label, case)
            daily, trades = r.run()
            if case == "caps":
                totals = trades[trades.arm.isin(ARM_LIMITS)].groupby(["arm", "entry"]).amount.sum()
                assert all(total <= ARM_LIMITS[arm] + 1e-6 for (arm, _), total in totals.items())
            trades["matched"] = list(ex.prev.original.matched(m, r, trades))
            orders, attempts = pd.DataFrame(r.logs), pd.DataFrame(r.attempts)
            later = pd.DataFrame(r.later, columns=orders.columns)
            prior.verify(trades, pd.concat([orders, later], ignore_index=True), attempts, case)
            assert not later.duplicated(["day", "symbol"]).any()
            assert (later.decision >= 960).all() and (later.expiry == 1200).all()
            assert (later.status == "filled").sum() == (trades.source == "late").sum()
            week = ex.prior.week_profit(daily)
            if label == "current":
                benchmark = week
            if case == "base":
                weekly[label] = week
                for name, frame in (
                    ("orders", orders),
                    ("attempts", attempts),
                    ("late", later),
                    ("daily", daily.reset_index()),
                    ("trades", trades),
                    ("policy", pd.DataFrame(r.policies)),
                ):
                    if len(frame):
                        traces[name].append(frame.assign(label=label))
            for period, (start, end) in ref.PERIODS.items():
                vals = ex.metrics(daily, trades, orders, period, benchmark)
                extra = later[later.day.between(start, end)]
                closed = trades[(trades.source == "late") & trades.exit.between(start, end)]
                rows.append(
                    dict(
                        case=case,
                        label=label,
                        period=period,
                        **vals,
                        late_orders=len(extra),
                        late_fills=(extra.status == "filled").sum(),
                        late_net=closed.net.sum(),
                    )
                )
        print(case, "complete", flush=True)
    m.market18 = original
    results = pd.DataFrame(rows)
    controls(results)
    gates = screen(results)
    frames = dict(
        summary=results,
        coverage=coverage,
        screen=gates,
        intervals=prior.intervals(weekly),
        **{k: pd.concat(v, ignore_index=True) for k, v in traces.items()},
    )
    hashes = dict(
        added=m.history20,
        quotes=m.quote_digest,
        prior=CONTROL,
        resized=RESIZED,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=ex.prev.CANDIDATES,
    )
    for name, frame in frames.items():
        path = OUT / (name + ".csv")
        frame.to_csv(path, index=False, lineterminator="\n", float_format="%.8f")
        hashes[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")
    print(gates.to_string(index=False))
    return results


def write_view(results):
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
        "late_fills",
        "entries",
    ]
    data = results[fields].to_json(orient="records", double_precision=8)
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    if template.count("/*DATA*/[]") != 1:
        raise ValueError("Invalid report template")
    (OUT / "report.html").write_text(
        template.replace("/*DATA*/[]", data.replace("<", r"\u003c")), encoding="utf8"
    )


if __name__ == "__main__":
    data = ex.prev.load()
    ex.histories(data)
    write_view(evaluate(data, histories(data)))
