"""Shared-capital factorial event study. No network calls or trading hooks."""

import gzip
import hashlib
import json
from collections import defaultdict
from copy import copy
from pathlib import Path

import coordination_023 as prior
import numpy as np
import pandas as pd
import quotes_024 as tape

ex, ref, sim = prior.ex, prior.ref, prior.sim
OUT = tape.OUT
SIGNALS = "d875c29ef8048a4bdfcbc456afa0267763e275f1e6ba952b94c8680ed7dd9049"
CONTROL = "82dd3d8683cac6bbe5bf901816336af8c8fca07af390df121448f0c3480a1318"
BASE = "hybrid"
LABELS = [BASE, *prior.VARIANTS]


def inputs(m):
    frame = pd.read_csv(ref.weekly.check(OUT / "signals.csv", SIGNALS))
    m.events24 = defaultdict(list)
    m.bidask = {}
    m.raw_open = {}
    idx = {day: i for i, day in enumerate(m.dates)}
    digest, counts = load_books(m, frame, tape.CACHE)
    for row in frame.itertuples():
        m.events24[idx[row.day]].append((row, idx[row.exit]))
    return dict(
        raw=digest,
        updates=dict(counts),
        filings=(OUT / "filings.sha256").read_text(),
        signals=SIGNALS,
        purchases=tape.events.PURCHASES,
        control=CONTROL,
        prices=ref.weekly.PUBLIC,
        sectors=ref.SECTORS,
        weekly=ref.old.SOURCES,
        iex=m.digest,
        weekly_quotes=m.quote_digest,
    )


def load_books(m, frame, cache, jobs=tape.jobs):
    h = hashlib.sha256()
    for path in sorted(cache.glob("opens-*.json")):
        raw = path.read_bytes()
        h.update(raw)
        for symbol, opens in json.loads(raw).items():
            for day, price in opens.items():
                m.raw_open.setdefault((day, symbol.replace(".", "-")), price)
    counts = defaultdict(int)
    for day, side, anchor, names in jobs(frame):
        raw = gzip.decompress((cache / f"{day}-{side}.json.gz").read_bytes())
        h.update(raw)
        data = json.loads(raw)
        assert (day, side, anchor.isoformat(), names) == (
            data["day"],
            data["side"],
            data["anchor"],
            sorted(data["book"]),
        )
        for name, rows in data["book"].items():
            s = name.replace(".", "-")
            units = 100 if day < "2025-11-03" else 1
            if side == "sell":
                # Series normally scales ask depth. Store displayed bid depth instead.
                rows = [[t, b, a, az, bz] for t, b, a, bz, az in rows]
            m.bidask.setdefault((day, side, s), ex.Series(rows, anchor, units))
            counts[side] += len(rows)
    print("SIP", dict(counts), h.hexdigest(), flush=True)
    return h.hexdigest(), dict(counts)


def buy_eligibility(book, opening, case):
    sec = 10 if case == "offset" else 0
    q = book.at(sec, 5)
    if not opening or not np.isfinite(opening):
        return "missing_open", None, 0
    if not q:
        return "missing_quote", None, 0
    bid, ask = q
    if (ask - bid) / ask > 0.002:
        return "spread", None, 0
    if not opening * 0.99 <= ask <= opening * 1.01:
        return "band", None, 0
    limit = ex.tick(min(ask * 1.0005, opening * 1.01))
    return "ready", sec, limit


def buy(book, opening, size, case):
    status, sec, limit = buy_eligibility(book, opening, case)
    if status != "ready":
        return status, None, limit
    fill = book.execute(sec + (5 if case == "slow" else 1), 60, limit, size, case == "strict")
    return "filled" if fill else "expired", fill, limit


def liquidation(book, shares, case):
    if not len(book.t) or not np.isfinite(shares):
        return None
    start = 5 if case == "slow" else 11 if case == "offset" else 1
    strict = case == "strict"
    dwell = 0.5 if strict else 0.1
    eligible = book.valid & (book.size >= shares * (2 if strict else 1))
    first = max(0, book.t.searchsorted(start, side="right") - 1)
    for k in np.flatnonzero(eligible[first:]) + first:
        when = max(start, book.t[k])
        if when + dwell >= 60:
            break
        j = book.t.searchsorted(when + dwell, side="right")
        if when + dwell - book.t[k] < 5 and eligible[k:j].all():
            return float(book.bid[k:j].min()), float(when), float(book.size[k:j].min())
    return None


class Replay(prior.Replay):
    def __init__(self, m, label, case, core="AC"):
        super().__init__(m, core, case)
        self.rules = "" if label == BASE else label
        self.audit = []

    def candidates(self):
        return ((row, j, 750) for row, j in self.m.events24[self.i] if row.rule in self.rules)

    def allocate(self):
        m, i = self.m, self.i
        if not self.rules or i not in m.events24:
            return
        # Reserve all eligible slots before observing any of their subsequent fills.
        shadow = copy(self)
        shadow.live = self.live.copy()
        shadow.stats = self.stats.copy()
        occupied = self.closed | {t.ticker for t in self.live}
        if self.pending:
            occupied.add(self.pending[1])
        sectors = {self.sector(t.ticker) for t in self.live if t.arm == "rotation"}
        reserved = []
        for row, j, target in self.candidates():
            s = row.symbol
            sec = self.sector(s)
            day = row.day
            record = dict(
                day=day,
                side="buy",
                symbol=s,
                rule=row.rule,
                exit=row.exit,
                amount=0.0,
                status="occupied",
            )
            self.audit.append(record)
            if s in occupied:
                continue
            if sec in sectors or sec == "other" or len(sectors) >= 4:
                record["status"] = "sector_or_slots"
                continue
            opening = m.raw_open.get((day, s))
            book = m.bidask[day, "buy", s]
            q = book.at(self.offset, 5)
            if q:
                record.update(bid=q[0], ask=q[1])
            status, _, _ = buy_eligibility(book, opening, self.case)
            if status != "ready":
                record["status"] = status
                continue
            if not np.isfinite(m.opens[s][i]):
                record["status"] = "missing_scale"
                continue
            target = min(target, 3000 - shadow.used(ref.EXTRA))
            if not shadow.book("rotation", s, 1, target, j):
                record["status"] = "budget"
                continue
            amount = shadow.live[-1].amount
            reserved.append((row, j, amount, record))
            occupied.add(s)
            sectors.add(sec)
        for row, j, amount, record in reserved:
            s = row.symbol
            raw = m.raw_open[row.day, s]
            status, fill, limit = buy(m.bidask[row.day, "buy", s], raw, amount, self.case)
            record.update(status=status, amount=amount, limit=limit)
            if fill:
                record.update(price=fill.price, second=fill.second, depth=fill.displayed)
                ratio = m.opens[s][i] / raw
                assert fill.price <= limit + 1e-8 and fill.second < 60
                ok = self.book(
                    "rotation",
                    s,
                    fill.price * ratio * (1 + self.bp),
                    amount,
                    j,
                    16,
                    source=row.rule,
                )
                assert ok and self.live[-1].amount == amount
        assert self.cash >= shadow.cash - 1e-6 and self.used(ref.EXTRA) <= 3000.0001

    def sell(self, t, price, why):
        if t.arm == "rotation":
            day = self.m.dates[self.i]
            s = t.ticker
            raw = self.m.raw_open.get((day, s))
            ratio = self.m.opens[s][self.i] / raw if raw else np.nan
            shares = t.amount * ratio / t.buy
            bid = liquidation(self.m.bidask[day, "sell", s], shares, self.case)
            record = dict(
                day=day, side="sell", symbol=s, rule=t.source, amount=t.amount, shares=shares
            )
            if bid:
                px, second, depth = bid
                price = px * ratio
                record.update(status="filled", price=px, second=second, depth=depth)
                why = "bid"
            else:
                # Do not silently drop a position with an unavailable exit.
                price *= 0.995
                record.update(status="close_penalty")
            self.audit.append(record)
        super().sell(t, price, why)


def verify(summary):
    data = pd.read_csv(ref.weekly.check(prior.OUT / "summary.csv", CONTROL))
    old = data[data.label == "AC"].set_index(["case", "period"])
    new = summary[summary.label == BASE].set_index(["case", "period"])
    fields = ["net", "drawdown", "utilization", "entries", "active", "overnight", "w_filled"]
    assert np.allclose(old.loc[new.index, fields], new[fields], rtol=0, atol=1e-6)


def evaluate(m, *, labels=LABELS, replay=Replay, verify_control=verify, comparison=None):
    base = labels[0]
    original = m.market18
    results, weekly, traces = [], {}, defaultdict(list)
    for case in sim.CASES:
        m.market18 = original | m.feed_checks.get(case, {})
        for label in labels:
            r = replay(m, label, case)
            daily, trades = r.run()
            trades["matched"] = 0.0
            orders = pd.DataFrame(r.logs)
            audit = pd.DataFrame(r.audit)
            new = trades[trades.arm == "independent"]
            assert (daily.cash >= 1299.9999).all()
            assert len(new) == sum(x["side"] == "buy" and x["status"] == "filled" for x in r.audit)
            assert len(new) == sum(x["side"] == "sell" for x in r.audit)
            week = ex.prior.week_profit(daily)
            if label == base:
                benchmark = week
            if case == "base":
                if label != comparison:
                    weekly["current" if label == base else label] = week
                for key, frame in (
                    ("orders", audit),
                    ("trades", trades),
                    ("daily", daily.reset_index()),
                ):
                    if len(frame):
                        traces[key].append(frame.assign(label=label))
            for period in prior.parent.previous.PERIODS:
                metrics = ex.metrics(daily, trades, orders, period, benchmark)
                start, end = ref.PERIODS[period]
                sold = new[new.exit.between(start, end)]
                results.append(
                    dict(
                        case=case,
                        label=label,
                        period=period,
                        **metrics,
                        event_trades=len(sold),
                        fallback=(sold.reason != "bid").sum(),
                        event_cost=sold.cost.sum(),
                    )
                )
        print(case, "done", flush=True)
    summary = pd.DataFrame(results)
    verify_control(summary)
    screen = prior.parent.qualify(summary, sim.intervals(weekly), base)
    return dict(
        summary=summary,
        screen=screen,
        **{k: pd.concat(v, ignore_index=True) for k, v in traces.items()},
    )


def portability(m, screen):
    """Secondary checks only. Keep the primary selection and tests on 023 AC."""
    m.market18 = m.original24
    labels = sorted(set(["ABCDE", *"ABCDE", *screen.loc[screen.selected, "label"]]))
    rows = []
    historical = pd.read_csv(ref.weekly.check(prior.OUT / "summary.csv", CONTROL))
    for core, code in [("selective", ""), ("simple_hybrid", "A")]:
        for label in [BASE, *labels]:
            r = Replay(m, label, "base", core=code)
            daily, trades = r.run()
            trades["matched"] = 0.0
            if label == BASE:
                benchmark = ex.prior.week_profit(daily)
            for period in prior.parent.previous.PERIODS:
                metrics = ex.metrics(daily, trades, pd.DataFrame(r.logs), period, benchmark)
                if label == BASE:
                    old = historical[
                        (historical.label == (code or "reference"))
                        & (historical["case"] == "base")
                        & (historical.period == period)
                    ].iloc[0]
                    assert abs(old.net - metrics["net"]) < 1e-6
                rows.append(
                    dict(
                        core=core,
                        added="none" if label == BASE else label,
                        period=period,
                        **metrics,
                    )
                )
    return pd.DataFrame(rows)


def report(summary):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    assert template.count("/*DATA*/[]") == 1
    data = summary.to_json(orient="records", double_precision=8).replace("<", r"\u003c")
    (OUT / "report.html").write_text(template.replace("/*DATA*/[]", data), encoding="utf8")


def run():
    m = ex.prev.load()
    ex.histories(m)
    hashes = inputs(m)
    path = OUT / "manifest.json"
    if path.exists():
        saved = json.loads(path.read_text())
        if saved["raw"] != hashes["raw"]:
            raise ValueError("Historical SIP data changed")
    m.original24 = m.market18
    frames = evaluate(m)
    frames["portability"] = portability(m, frames["screen"])
    for name, frame in frames.items():
        target = OUT / (name + ".csv")
        frame.to_csv(target, index=False, lineterminator="\n", float_format="%.8f")
        hashes[target.name] = hashlib.sha256(target.read_bytes()).hexdigest()
    path.write_text(json.dumps(hashes, indent=2))
    report(frames["summary"])
    print(hashes["summary.csv"], flush=True)


if __name__ == "__main__":
    run()
