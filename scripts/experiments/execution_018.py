"""Cycle 018. Offline historical quote replay. All times are seconds from the regular open."""

import gzip
import hashlib
import itertools
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import allocation_014 as ref
import conditional_allocation_015 as prior
import numpy as np
import pandas as pd
import quiet_017 as prev
import quotes_018 as source

from quantlab.calendars import schedule
from quantlab.domain import instant

OUT = source.OUT
QUOTE_SHA = "dcdcea803960a1f2549423450a8b7bae124cd8e2e78acc4db668ee651f867834"
TRADE_HASH = "e758cfa76b7d292ef0e7c33a3c3ef4c58822ea0ed0217955868663543403baa8"
DISCOUNTS = (5, 10, 15, 20, 25, 30, "auto")
WINDOWS = (20, 60, 240)
STRESS = ("base", "double", "slow", "strict")
WEEKLY = ("adaptive", "mix", "followers", "joint")


@dataclass(frozen=True)
class Policy:
    discount: int | str = 0
    wait: int = 0
    life: int = 240

    @property
    def name(self):
        return f"{self.discount}-{self.wait}-{self.life}"


CURRENT = Policy()
PRIMARY = Policy(10)
GRID = [Policy(*v) for v in itertools.product(DISCOUNTS, (0, 20, 60), WINDOWS)]


@dataclass(frozen=True)
class Fill:
    second: float
    price: float
    ask: float
    bid: float
    displayed: float


@dataclass(frozen=True)
class Order:
    status: str
    decision: int = 0
    expiry: int = 0
    limit: float = 0.0
    offer: float = 0.0
    bid: float = 0.0
    fill: Fill | None = None


class Series:
    """Piecewise constant top of book. An invalid update ends the previous quote."""

    def __init__(self, rows, opening, units):
        if not rows:
            self.t = self.bid = self.ask = self.size = self.valid = np.array([], dtype=float)
            return
        times, bid, ask, bs, az = zip(*rows)
        stamp = pd.to_datetime(list(times), utc=True, format="ISO8601").as_unit("ns").asi8
        if np.any(np.diff(stamp) < 0):
            raise ValueError("Non-chronological quote tape")
        # Use the final state at identical exchange times.
        keep = np.r_[np.diff(stamp) > 0, True]
        self.t = (stamp[keep] - pd.Timestamp(opening).value) / 1e9
        self.bid = np.asarray(bid, dtype=float)[keep]
        self.ask = np.asarray(ask, dtype=float)[keep]
        self.size = np.asarray(az, dtype=float)[keep] * units
        self.valid = (
            (self.bid > 0)
            & (self.bid <= self.ask)
            & np.isfinite(self.ask)
            & (self.size > 0)
            & (np.asarray(bs)[keep] > 0)
        )

    def at(self, second, age):
        k = self.t.searchsorted(second, side="right") - 1
        if k < 0 or second - self.t[k] >= age or not self.valid[k]:
            return None
        return float(self.bid[k]), float(self.ask[k])

    def execute(self, start, end, limit, dollars, strict=False):
        """Require sufficient continuously displayed asks for the confirmation interval."""
        dwell = 0.5 if strict else 0.1
        if start + dwell >= end or not len(self.t):
            return None
        a = max(0, self.t.searchsorted(start, side="right") - 1)
        b = self.t.searchsorted(end)
        ask = self.ask[a:b]
        eligible = self.valid[a:b] & (ask <= limit - (0.01 if strict else 0) + 1e-9)
        eligible &= self.size[a:b] * ask >= dollars * (2 if strict else 1)
        for loc in np.flatnonzero(eligible):
            k = a + loc
            when = max(start, self.t[k])
            if when + dwell >= end:
                break
            j = self.t.searchsorted(when + dwell, side="right")
            if when + dwell - self.t[k] >= 5 or not eligible[loc : j - a].all():
                continue
            # A marketable arrival can improve. A resting bid pays its posted limit.
            offer = float(np.max(self.ask[k:j]))
            price = offer if when == start else limit
            return Fill(float(when), price, offer, float(self.bid[k]), float(self.size[k:j].min()))
        return None


def tick(price):
    return float(np.floor(price * 100 + 1e-8) / 100)


def discount_bp(policy, bid, ask, vol):
    if policy.discount == "auto":
        return float(np.clip(0.05 * vol * 10000 + 0.5 * (ask - bid) / ask * 10000, 5, 30))
    return policy.discount


class Market:
    def __init__(self, m, i, s, weekly, reference, ratio, closes, signal, consolidated, vol):
        self.i, self.symbol = i, s
        self.start = 60 if weekly else 960
        self.age = 60 if weekly else 5
        self.deadline = self.start + 240
        self.reference = reference
        self.ratio = ratio
        self.closes = closes
        self.signal = signal
        self.book = consolidated
        self.vol = vol

    def submit(self, policy, second, dollars, case):
        if not self.reference or not self.ratio:
            return Order("no_open")
        if second < self.start + policy.wait or second >= self.deadline:
            return None
        quote = self.signal.at(second, self.age)
        if not quote:
            return None
        bid, ask = quote
        cap = tick(self.reference * 1.01)
        if not self.reference * 0.99 <= ask <= cap:
            return None
        limit = cap
        if policy.discount:
            last = self.closes.get(second // 60 - 1)
            if not last or not np.isfinite(self.vol):
                return None
            bp = discount_bp(policy, bid, ask, self.vol)
            limit = min(cap, tick(last * (1 - bp / 10000)))
        end = min(self.deadline, second + policy.life)
        return self.at_limit(second, end, limit, bid, ask, dollars, case)

    def at_limit(self, second, end, limit, bid, ask, dollars, case):
        hit = self.book.execute(
            second + (5 if case == "slow" else 1), end, limit, dollars, case == "strict"
        )
        return Order("filled" if hit else "expired", second, end, limit, ask, bid, hit)

    @lru_cache(maxsize=300000)
    def first(self, policy, dollars, case):
        for second in range(self.start + policy.wait, self.deadline, 20):
            order = self.submit(policy, second, dollars, case)
            if order:
                return order
        return Order("no_signal")


def histories(m):
    px, _, _, _ = ref.weekly.load(ref.END)
    vol = px.pct_change(fill_method=None).rolling(20).std().shift()
    m.market18 = {}
    m.feed_checks = {"sip_ask": {}, "sip_all": {}}
    days = {d: i for i, d in enumerate(m.dates)}
    h = hashlib.sha256()
    coverage = []
    for day, feed, offset, names in source.jobs():
        i = days[day]
        opening = schedule("XNYS", int(day[:4]))[day][0]
        weekly = offset == 60
        if feed != "sip":
            continue

        def read(feed):
            raw = gzip.decompress(source.path(day, feed).read_bytes())
            h.update(raw)
            data = json.loads(raw)
            assert data["day"] == day and data["feed"] == feed and data["offset"] == offset
            rows = data["quotes"]
            assert sorted(rows) == names
            coverage.append(
                dict(
                    day=day,
                    feed=feed,
                    weekly=weekly,
                    names=len(names),
                    nonempty=sum(bool(v) for v in rows.values()),
                    updates=sum(map(len, rows.values())),
                )
            )
            return rows

        sip = read("sip")
        if weekly:
            iex = read("iex")
            raw = (OUT / f"opens/{day}.json").read_bytes()
            h.update(raw)
            starts = json.loads(raw)
        units = 100 if day < "2025-11-03" else 1
        for name in names:
            s = name.replace(".", "-")
            market = Series(sip[name], opening, units)
            if weekly:
                base = m.tape.get((i, s), {})
                signal = Series(iex[name], opening, units)
                bars = starts.get(name, [])
                raw_open = bars[0]["o"] if bars and instant(bars[0]["t"]) == opening else None
            else:
                base = m.minute.get((i, s), {})
                raw_open = base.get(0, {}).get("o")
                signal = market
            reference = base.get(0, {}).get("o")
            ratio = m.opens[s][i] / raw_open if raw_open and s in m.opens else None
            if ratio is not None and not np.isfinite(ratio):
                ratio = None
            m.market18[i, s] = Market(
                m,
                i,
                s,
                weekly,
                reference,
                ratio,
                {k: v["c"] for k, v in base.items()},
                signal,
                market,
                float(vol.at[m.days[i], s]) if s in vol else np.nan,
            )
            if weekly:
                # Post-hoc attribution. Change the eligibility feed first, then the open as well.
                for code in m.feed_checks:
                    same = code == "sip_ask"
                    closes = (
                        m.market18[i, s].closes
                        if same
                        else {
                            int((instant(r["t"]) - opening).total_seconds() // 60): r["c"]
                            for r in bars
                        }
                    )
                    m.feed_checks[code][i, s] = Market(
                        m,
                        i,
                        s,
                        True,
                        reference if same else raw_open,
                        ratio,
                        closes,
                        market,
                        market,
                        m.market18[i, s].vol,
                    )
    m.quote_digest = h.hexdigest()
    if m.quote_digest != QUOTE_SHA:
        raise ValueError(f"Quote or opening bar history changed: {m.quote_digest}")
    print(len(m.market18), m.quote_digest, flush=True)
    return pd.DataFrame(coverage)


def batches(m, i, pol, target, case, block=True):
    """Process a poll as one batch. Pending buys defer subsequent polling cycles."""
    plans = m.weeks[i]
    active = set(range(len(plans)))
    results = {}
    sizes = {}
    for t in plans:
        sizes[t.ticker] = sizes.get(t.ticker, 0) + t.amount
    next_free = 0.0
    for sec in range(60, 300, 20):
        if block and sec < next_free:
            continue
        for n in sorted(active):
            t = plans[n]
            pricing = pol if target in ("all", t.arm) else CURRENT
            book = m.market18[i, t.ticker]
            # Require enough depth for all same-ticker slots even in single-arm tests.
            order = book.submit(pricing, sec, sizes[t.ticker], case)
            if not order:
                continue
            active.remove(n)
            results[n] = order
            next_free = max(next_free, order.fill.second + 0.5 if order.fill else order.expiry)
        if not active:
            break
    for n in active:
        t = plans[n]
        pricing = pol if target in ("all", t.arm) else CURRENT
        book = m.market18[i, t.ticker]
        opportunity = book.first(pricing, sizes[t.ticker], case)
        results[n] = Order("pending" if opportunity.decision else opportunity.status)
    return results


def describe(m, i, s, arm, order, amount):
    f = order.fill
    return dict(
        day=m.dates[i],
        symbol=s,
        arm=arm,
        amount=amount,
        status=order.status,
        decision=order.decision,
        expiry=order.expiry,
        limit_price=order.limit,
        bid=order.bid,
        ask=order.offer,
        fill_time=f.second if f else None,
        execution=f.price if f else None,
        observed_ask=f.ask if f else None,
        displayed_shares=f.displayed if f else None,
    )


class Portfolio(prev.original.Portfolio):
    def __init__(self, m, weekly=CURRENT, quiet=None, target="all", case="base"):
        super().__init__(m, "quiet" if quiet else "fixed", case)
        self.weekly_policy = weekly
        self.quiet_policy = quiet
        self.target = target
        self.market_case = case if case in ("slow", "strict") else "base"
        self.logs = []

    def primary(self):
        i = self.i
        key = (i, self.weekly_policy, self.target, self.market_case, self.case != "free")
        cache = self.m.batch_cache
        if key not in cache:
            cache[key] = batches(self.m, *key)
        orders = cache[key]
        for n, o in sorted(
            orders.items(), key=lambda x: (x[1].fill.second if x[1].fill else np.inf, x[0])
        ):
            t = self.m.weeks[i][n]
            record = describe(self.m, i, t.ticker, t.arm, o, t.amount)
            self.logs.append(record)
            if o.fill:
                # The limit bounds the execution. Account for extra implementation costs separately
                # by using the same all-in cost basis as 014 for all benchmark and candidate buys.
                raw = o.fill.price * self.m.market18[i, t.ticker].ratio
                if not self.book(
                    t.arm,
                    t.ticker,
                    raw * (1 + self.bp),
                    t.amount,
                    t.j,
                    int(o.fill.second // 60),
                    t.at_open,
                ):
                    record["status"] = "budget"
                else:
                    record["amount"] = self.live[-1].amount

    def candidate_fill(self, symbol, size, bars):
        market = self.m.market18[self.i, symbol]
        o = market.first(self.quiet_policy, round(size, 4), self.market_case)
        self.logs.append(describe(self.m, self.i, symbol, "quiet", o, size))
        if not o.fill:
            return None
        return int(o.fill.second // 60), o.fill.price * (1 + self.bp) / market.reference


def weekly_validation(m):
    """Check prior weekly model fills at the proxy submission time and posted cap."""
    path = prev.OUT / "trades.csv"
    trades = pd.read_csv(ref.weekly.check(path, TRADE_HASH))
    trades = trades[(trades.case == "base") & (trades.rule == "fixed") & trades.arm.isin(WEEKLY)]
    days = {day: i for i, day in enumerate(m.dates)}
    rows = []
    for t in trades.itertuples():
        i = days[t.entry]
        market = m.market18[i, t.ticker]
        bars = m.tape[i, t.ticker]
        amount = sum(p.amount for p in m.weeks[i] if p.ticker == t.ticker)
        cap = tick(market.reference * 1.01)
        for k in range(1, 5):
            if k - 1 not in bars or not 0.99 * market.reference <= bars[k - 1]["c"] * 1.0008 <= cap:
                continue
            sec = k * 60
            q = market.signal.at(sec, 60)
            allowed = q is not None and 0.99 * market.reference <= q[1] <= cap
            order = market.at_limit(sec, 300, cap, *(q or (0, 0)), amount, "base")
            record = describe(m, i, t.ticker, t.arm, order, t.amount)
            record.update(proxy="weekly", old_net=t.net, proxy_minute=t.minute, eligible=allowed)
            rows.append(record)
            break
    assert len(rows) == len(trades)
    return pd.DataFrame(rows)


def validation(m):
    """Retest previously modeled trades at the exact original signal, without new signal screening."""
    source_file = prev.OUT / "trades.csv"
    old = pd.read_csv(ref.weekly.check(source_file, TRADE_HASH))
    trades = old.query(
        "arm=='independent' and rule=='L' and case in ['base','through','through_lag1']"
    )
    rows = []
    for t in trades.itertuples():
        i = m.dates.index(t.entry)
        book = m.market18[i, t.ticker]
        bars = m.minute[i, t.ticker]
        for k in range(16, 20):
            if k - 1 not in bars:
                continue
            last = bars[k - 1]["c"]
            ceiling = tick(book.reference * 1.01)
            if not book.reference * 0.99 <= last * 1.0008 <= ceiling:
                continue
            sec = k * 60 + (60 if t.case == "through_lag1" else 0)
            limit = min(ceiling, tick(last * 0.999))
            observed = book.book.at(sec, 5)
            quote = book.at_limit(sec, 1200, limit, *(observed or (0, 0)), t.amount, "base")
            record = describe(m, i, t.ticker, "quiet", quote, t.amount)
            record.update(
                proxy=t.case,
                old_net=t.net,
                proxy_minute=t.minute,
                eligible=observed is not None and 0.99 * book.reference <= observed[1] <= ceiling,
            )
            rows.append(record)
            break
    assert len(rows) == len(trades)
    return pd.DataFrame(rows)


def run_one(m, weekly, quiet, target, case, label):
    r = Portfolio(m, weekly, quiet, target, case)
    daily, trades = r.run()
    trades["matched"] = list(prev.original.matched(m, r, trades))
    log = pd.DataFrame(r.logs)
    actual = log[log.status == "filled"]
    bought = trades[trades.arm.isin(ref.WEEKLY | {"independent"})]
    assert len(actual) == len(bought)
    assert (actual.execution <= actual.limit_price + 1e-8).all()
    assert (actual.fill_time < actual.expiry).all()
    assert (actual.observed_ask <= actual.limit_price + 1e-8).all()
    assert (actual.fill_time >= actual.decision + 1).all()
    tag = dict(
        case=case,
        label=label,
        weekly=weekly.name,
        quiet=quiet.name if quiet else "off",
        target=target,
    )
    return daily, trades, log, tag


def designs():
    yield CURRENT, None, "all", "fixed"
    yield CURRENT, CURRENT, "all", "quiet"
    for policy in GRID:
        yield policy, None, "all", "W" + policy.name
        yield CURRENT, policy, "all", "Q" + policy.name
        if policy.wait == 0 and policy.life == 240:
            yield policy, policy, "all", "J" + policy.name
    for arm in WEEKLY:
        yield PRIMARY, None, arm, "only_" + arm


def metrics(daily, trades, log, period, benchmark):
    start, end = ref.PERIODS[period]
    vals = ref.metrics(daily, trades, start, end)
    if period in ("all", "2025", "2026"):
        vals.update(prior.compare(prior.week_profit(daily), benchmark, period))
    subset = log[log.day.between(start, end)]
    for name, group in (("w", subset[subset.arm != "quiet"]), ("q", subset[subset.arm == "quiet"])):
        filled = group[group.status == "filled"]
        vals[name + "_planned"] = len(group)
        vals[name + "_submitted"] = (group.decision > 0).sum()
        vals[name + "_filled"] = len(filled)
        vals[name + "_dates"] = filled.day.nunique()
        vals[name + "_blocked"] = (group.status == "pending").sum()
        vals[name + "_missing"] = (group.status == "no_open").sum()
    closed = trades[trades.exit.between(start, end)]
    for arm in (*WEEKLY, "independent"):
        vals[arm] = closed.loc[closed.arm == arm, "net"].sum()
    return vals


def family(label):
    if label.startswith("Q"):
        return "Q"
    if label.startswith("W"):
        return "W"
    if label.startswith("J"):
        return "J"
    return "reference"


def control(label):
    return "quiet" if family(label) in ("Q", "J") else "fixed"


def screen(results):
    lookup = results.set_index(["case", "label", "period"]).to_dict("index")
    rows = []
    for _, _, _, label in designs():
        group = family(label)
        if group == "reference":
            continue
        reference = control(label)

        def passes(period, stress):
            r = lookup["base", label, period]
            b = lookup["base", reference, period]
            fixed = lookup["base", "fixed", period]
            enough = r["w_dates" if group == "W" else "q_dates"] >= 20
            normal = (
                r["net"] > max(b["net"], fixed["net"])
                and enough
                and r["drawdown"] <= 1.1 * b["drawdown"]
                and r["utilization"] >= 0.90 * b["utilization"]
            )
            if not stress:
                return normal
            doubled = lookup["double", label, period]
            return (
                normal
                and r["no_best"] > 0
                and doubled["delta"] > 0
                and doubled["net"] > lookup["double", "fixed", period]["net"]
            )

        rows.append(
            dict(
                label=label,
                group=group,
                train=passes("2025", True),
                passed=passes("2025", False) and passes("2026", False) and passes("all", True),
                train_gain=lookup["base", label, "2025"]["delta"],
                forward_gain=lookup["base", label, "2026"]["delta"],
            )
        )
    frame = pd.DataFrame(rows)
    passing = frame[frame.train].sort_values("train_gain", ascending=False, kind="stable")
    frame["walk_forward"] = frame.index.isin(passing.groupby("group").head(1).index)
    return frame


def intervals(weekly):
    results = []
    for group in ("W", "Q", "J"):
        names = [name for name in weekly if family(name) == group]
        b = weekly[control(names[0])]
        values = np.column_stack([(weekly[k] - b).to_numpy() for k in names])
        n = len(b)
        rng = np.random.default_rng(18018)
        blocks = (rng.integers(0, n, (5000, (n + 3) // 4, 1)) + np.arange(4)) % n
        picks = blocks.reshape(5000, -1)[:, :n]
        # Counts avoid creating a full trials-by-weeks-by-policies array.
        draws = np.array([np.bincount(v, minlength=n) for v in picks]) @ values
        adj = np.quantile((draws - values.sum(axis=0)).max(axis=1), 0.95)
        low, high = np.quantile(draws, [0.025, 0.975], axis=0)
        results.extend(
            dict(label=k, low95=low[j], high95=high[j], adjusted_low=values[:, j].sum() - adj)
            for j, k in enumerate(names)
        )
    return pd.DataFrame(results)


def write(name, frame):
    frame.to_csv(OUT / (name + ".csv"), index=False, float_format="%.8f", lineterminator="\n")


def write_view(results):
    fields = [
        "label",
        "period",
        "case",
        "weekly",
        "quiet",
        "net",
        "drawdown",
        "utilization",
        "w_filled",
        "q_filled",
        "w_blocked",
    ]
    data = results[results.case.isin(("base", "double"))][fields].to_json(
        orient="records", double_precision=6
    )
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    if template.count("/*DATA*/[]") != 1:
        raise ValueError("Invalid report template")
    page = template.replace("/*DATA*/[]", data.replace("<", r"\u003c"))
    (OUT / "report.html").write_text(page, encoding="utf8")


def evaluate(m, coverage):
    write("coverage", coverage)
    write("prior_fills", pd.concat([validation(m), weekly_validation(m)], ignore_index=True))
    rows = []
    all_designs = list(designs())
    paths = {}
    traces = {k: [] for k in ("orders", "trades", "daily")}
    chosen = {
        "fixed",
        "quiet",
        "W10-0-240",
        "Q10-0-240",
        "J10-0-240",
        "Wauto-0-240",
        "Qauto-0-240",
        "Jauto-0-240",
    }
    original = m.market18
    for case in (*STRESS, "free", "sip_ask", "sip_all"):
        m.market18 = original | m.feed_checks.get(case, {})
        m.batch_cache = {}
        benchmarks = {}
        for n, (w, q, target, label) in enumerate(all_designs):
            if case not in ("base", "double") and label not in chosen:
                continue
            daily, trades, log, tag = run_one(m, w, q, target, case, label)
            week = prior.week_profit(daily)
            if label in ("fixed", "quiet"):
                benchmarks[label] = week
            if case == "base":
                paths[label] = week
                for name, frame in (
                    ("orders", log),
                    ("trades", trades),
                    ("daily", daily.reset_index()),
                ):
                    traces[name].append(frame.assign(label=label))
            for period in ref.PERIODS:
                vals = metrics(daily, trades, log, period, benchmarks[control(label)])
                rows.append(dict(**tag, period=period, **vals))
            if n % 25 == 0 and case in ("base", "double"):
                print(case, n, label, flush=True)
        results = pd.DataFrame(rows)
        write("summary", results)
        if case == "base":
            for name, parts in traces.items():
                write(name, pd.concat(parts, ignore_index=True))
                parts.clear()
            write("intervals", intervals(paths))
        if case == "double":
            gates = screen(results)
            write("screen", gates)
            chosen.update(gates.loc[gates.walk_forward | gates.passed, "label"])
            for group in ("W", "Q", "J"):
                group_rows = results[
                    (results.case == "base")
                    & (results.period == "all")
                    & (results.label.map(family) == group)
                ]
                chosen.add(group_rows.loc[group_rows.net.idxmax(), "label"])
            print(
                "walk forward",
                gates.loc[gates.walk_forward, "label"].tolist(),
                "passes",
                gates.loc[gates.passed, "label"].tolist(),
                flush=True,
            )
        print(case, "done", flush=True)
    m.market18 = original
    manifest = dict(
        quotes=m.quote_digest,
        iex=m.digest,
        sip=m.minute_digest,
        candidates=prev.CANDIDATES,
        summary016=prev.SUMMARY,
    )
    for name in (
        "summary",
        "orders",
        "trades",
        "daily",
        "coverage",
        "prior_fills",
        "screen",
        "intervals",
    ):
        path = OUT / (name + ".csv")
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    write_view(results)


if __name__ == "__main__":
    data = prev.load()
    coverage = histories(data)
    evaluate(data, coverage)
