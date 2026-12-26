"""026. Broker-specific execution on frozen signals and recorded top-of-book quotes."""

import gzip
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
import portfolio_025 as prev
import quotes_026 as tape
from fees_026 import BROKERS

prior = prev.prior
ex, ref, sim = prior.ex, prior.ref, prior.sim
weights = prior.prior.parent
OUT = tape.OUT
CASES = (
    "base",
    "slow",
    "strict",
    "double",
    "pool",
    "spy",
    "sip",
    "shared_data",
    "settled",
    "offset",
    "no_buffer",
    "miss",
    "currency",
    "price_only",
    "pool_double",
    "pool_offset",
    "pool_strict",
    "pool_slow",
)
WEEK = ref.WEEKLY | {"basket"}
EVENT = {"rotation"}


def load():
    m = ex.prev.load()
    m.batch_cache = {}
    ex.histories(m)
    inputs = prev.inputs(m)
    assert inputs["raw"] == "1dfd9e663b5d67b9cec2d355d22b7bff6c40db4262e06272127cd5006be1b1a0"
    # Check that the common price paths still reproduce both source studies.
    for replay, net in [
        (ex.Portfolio(m), 2184.034334),
        (prev.Replay(m, "BD", "base"), 4622.349986),
    ]:
        daily, _ = replay.run()
        assert abs(daily.equity.iloc[-1] - 10000 - net) < 1e-5
    fx = pd.read_csv(ref.weekly.ROOT / "src/quantlab/data/ecb_usd_per_eur.csv", index_col=0)
    m.fx = (
        fx.usd_per_eur.reindex(m.dates, method="ffill")
        .shift(fill_value=fx.usd_per_eur.loc[:"2024-12-31"].iloc[-1])
        .to_numpy()
    )
    digest = hashlib.sha256()
    m.extra = {}
    count = 0
    for p in sorted(tape.CACHE.glob("opens-*.json")):
        raw = p.read_bytes()
        digest.update(raw)
        for symbol, rows in json.loads(raw).items():
            for day, opening in rows.items():
                m.raw_open[day, symbol.replace(".", "-")] = opening
    for day, minute, anchor, names in tape.jobs(m):
        raw = gzip.decompress((tape.CACHE / f"{day}-{minute}.json.gz").read_bytes())
        digest.update(raw)
        data = json.loads(raw)
        assert [day, minute, anchor.isoformat(), names] == [
            data["day"],
            data["side"],
            data["anchor"],
            sorted(data["book"]),
        ]
        for name, rows in data["book"].items():
            symbol = name.replace(".", "-")
            count += len(rows)
            units = 100 if day < "2025-11-03" else 1
            ask = ex.Series(rows, anchor, units)
            bid = ex.Series([(t, b, a, az, bz) for t, b, a, bz, az in rows], anchor, units)
            m.extra[day, int(minute), symbol] = ask, bid
    print("New windows", len(m.extra), count, digest.hexdigest(), flush=True)
    if digest.hexdigest() != "d1e0ffcdac2683fadf4aeb1cf3c3bc7f1370265ea11c86d62c41e04636d98804":
        raise ValueError("Incomplete or changed historical quote and opening data")
    return m, dict(inputs=inputs, extra=digest.hexdigest(), updates=count, fx=ref.weekly.FX)


@dataclass
class Lot:
    arm: str
    ticker: str
    start: int
    end: int
    amount: float
    units: float
    qty: float
    exit_min: int
    scale: float
    price: float
    fees: float


def maximum(
    arm, symbol, sector, target, lots, cash, event_cap=3000, *, order_cap=1000, ticker_cap=2000
):
    # Reserve the unfilled sleeves, including outstanding orders. No borrowing.
    def used(group):
        return sum(t.amount for t in lots if t.arm in group)

    held = sum(t.amount for t in lots if t.ticker == symbol)
    room = min(target, ticker_cap - held, 8700 - sum(t.amount for t in lots), cash - 1300)
    if arm != "basket":
        room = min(order_cap, room)
    if arm in WEEK | EVENT:
        room = min(
            room,
            7500 - used(WEEK | EVENT),
            cash - 1300 - (900 - used(ref.POOL)) - (300 - used({"friday"})),
        )
    if arm in EVENT:
        room = min(
            room,
            event_cap - used(EVENT),
            2500 - sum(t.amount for t in lots if sector(t.ticker) == sector(symbol)),
        )
    if arm in ref.POOL:
        room = min(room, 900 - used(ref.POOL))
    if arm == "friday":
        room = min(room, 300 - used({"friday"}))
    return max(0, ex.tick(room))


def position_size(broker, room, limit, arm):
    # A fractional notional order spends its budget. Quantity orders use the limit.
    minimum = 150 if arm in ref.POOL | EVENT else 1
    if room < minimum:
        return 0
    qty = broker.quantity(room, limit)
    return qty if qty * limit >= 1 - 1e-8 else 0


def weekly_groups(plans, indices, sizes, pool):
    # Only the three fixed-exit arms can share both the entry and the exit.
    # Joint cannot be merged even if its realized exit happens to be Friday.
    shared = [k for k in indices if plans[k].arm != "joint"] if pool else []
    if len(shared) >= 2:
        yield "basket", sum(sizes[k] for k in shared), plans[shared[0]]
        indices = [k for k in indices if k not in shared]
    for k in indices:
        yield plans[k].arm, sizes[k], plans[k]


class Replay:
    event_cap = 3000

    def __init__(self, m, broker, events, case):
        self.pool = case == "pool" or case.startswith("pool_")
        case = case.removeprefix("pool_")
        self.m, self.b, self.events, self.case = m, broker, events, case
        self.bp = {"double": 0.0016, "no_buffer": 0}.get(case, 0.0008)
        self.delay = 5 if case == "slow" else 1
        self.offset = 10 if case == "offset" else 0
        self.cash = 10000.0
        self.pending = None
        self.live, self.trades, self.days, self.orders = [], [], [], []
        self.month = None
        self.fees = Counter()
        self.weeks = 0

    def sector(self, s):
        return self.m.sectors[self.m.days[self.i].year].get(s, "other")

    def scale(self, s):
        return self.m.opens[s][self.i] / self.m.raw_open[self.day, s]

    def log(self, arm, s, status, **more):
        record = dict(day=self.day, arm=arm, symbol=s, status=status, **more)
        self.orders.append(record)
        return record

    def charge(self, **fees):
        self.cash -= sum(fees.values())
        self.fees.update(fees)

    def pay(self, value, qty, sell):
        fees = self.b.fees(self.day, value, qty, sell, self.bp)
        self.charge(**fees)
        return sum(fees.values())

    def buy(self, arm, s, qty, price, scale, end, exit_min, row, fill, budget):
        assert scale > 0 and price > 0 and end >= self.i
        if self.b.name == "Alpaca":
            qty = self.b.quantity(budget, price)
        amount = qty * price
        self.cash -= amount
        cost = self.pay(amount, qty, False)
        self.live.append(
            Lot(arm, s, self.i, end, amount, qty / scale, qty, exit_min, scale, price, cost)
        )
        self.invested += amount
        row.update(
            status="filled",
            quantity=qty,
            price=price,
            amount=amount,
            fill=fill.second,
            depth=fill.displayed,
            fee=cost,
        )
        assert self.cash >= 1300 - 1e-6

    def reset_shadow(self):
        self.shadow = self.live.copy()
        self.available = self.cash - self.unsettled

    def reserve(self, arm, s, target, limit, decision, deadline, market=False, **limits):
        row = self.log(
            arm,
            s,
            "budget",
            decision=decision,
            deadline=deadline,
            limit=np.inf if market else limit,
            target=target,
        )
        if s in self.closed:
            row["status"] = "opposing"
            return None
        if s == "SPY" and self.case != "spy":
            row["status"] = "restricted"
            return None
        room = maximum(
            arm, s, self.sector, target, self.shadow, self.available, self.event_cap, **limits
        )
        # Allow for exit-independent charges before sizing. The implementation reserve
        # is deliberately conservative, even for quantity orders below their budget.
        room = min(room, ex.tick((self.available - 1301) / (1 + self.bp + self.b.exchange)))
        qty = position_size(self.b, room, limit, arm)
        if not qty:
            if self.b.whole and 1 <= room < limit:
                row["status"] = "whole"
            return None
        send = decision if market or not self.b.spacing else max(decision, self.next_limit)
        if send + self.delay >= deadline:
            row["status"] = "late"
            return None
        row.update(send=send, budget=room)
        if not market:
            self.next_limit = send + self.b.spacing
        self.shadow.append(Lot(arm, s, self.i, self.i, room, 0, 0, 0, 1, 0, 0))
        self.available -= room + sum(self.b.fees(self.day, room, qty, False, self.bp).values())
        return row, qty

    def weekly(self):
        m, i = self.m, self.i
        self.weeks += 1
        if self.case == "miss" and self.weeks % 4 == 0:
            return
        plans = m.weeks[i]
        counts, initial = weights.targets(plans, "graded_move" if self.events else "equal")
        sizes = initial.copy()
        groups = defaultdict(list)
        for k, t in enumerate(plans):
            groups[t.ticker].append(k)
        market = m.feed_checks["sip_ask"] if self.case == "sip" else m.market18
        self.week_reserved = True
        self.reset_shadow()
        resume = 0
        for sec in range(60 + self.offset, 300, 20):
            if sec < resume and not self.events:
                continue
            ready, missing = {}, set()
            for s in groups:
                b = market[i, s]
                q = weights.signal(b, sec)
                if q is None:
                    missing.add(s)
                    continue
                rule = "cap"
                if self.events and counts[s] < 3:
                    rule = sim.first_rule(weights.DESIGNS["B"], b, sec, q[1])
                if rule and b.ratio:
                    ready[s] = rule
            if self.events:
                weights.move_cash(plans, counts, initial, sizes, set(ready), missing)
            spare = 7500 - sum(t.amount for t in self.shadow if t.arm in WEEK | EVENT)
            for s, rule in ready.items():
                b = market[i, s]
                limit = ex.tick(b.reference * 1.01)
                if rule == "patient":
                    bp = prior.prior.discount(counts[s], b.vol, spare)
                    limit = min(limit, ex.tick(b.closes[sec // 60 - 1] * (1 - bp / 10000)))
                batch = []
                for arm, goal, t in weekly_groups(plans, groups.pop(s), sizes, self.pool):
                    request = self.reserve(arm, s, goal, limit, sec, 300)
                    if request:
                        batch.append((*request, t))
                # All sibling orders must fit the consolidated displayed size.
                depth = sum(
                    r["budget"] if self.b.name == "Alpaca" else qty * limit for r, qty, _ in batch
                )
                for row, qty, t in batch:
                    hit = b.book.execute(
                        row["send"] + self.delay, 300, limit, depth, self.case == "strict"
                    )
                    resume = max(resume, hit.second + 0.5 if hit else 300)
                    if hit:
                        exit_min = 0 if t.at_open else m.minutes[t.j] - 5
                        self.buy(
                            row["arm"],
                            s,
                            qty,
                            hit.price,
                            b.ratio,
                            t.j,
                            exit_min,
                            row,
                            hit,
                            row["budget"],
                        )
                    else:
                        row["status"] = "expired"
        for s, indices in groups.items():
            for k in indices:
                self.log(plans[k].arm, s, "no_signal_or_pending")

    def single(self, arm, s, goal, end, minute, exit_minute, limit=None, *, event_window="buy"):
        event = arm == "rotation"
        book = (
            self.m.bidask[self.day, event_window, s]
            if event
            else self.m.extra[self.day, minute, s][0]
        )
        decision = minute * 60 + self.offset
        if limit is None:
            # Market orders in the old portfolio. Size the share-based requests
            # from a fresh observed ask with 1% room for movement.
            q = book.at(self.offset, 5)
            if not q:
                self.log(arm, s, "no_ask")
                return False
            sizing = q[1] * 1.01
        else:
            sizing = limit
        request = self.reserve(
            arm, s, goal, sizing, decision, minute * 60 + 60, market=limit is None
        )
        if not request:
            return False
        row, qty = request
        amount = row["budget"]
        depth = amount if self.b.name == "Alpaca" else qty * sizing
        hit = book.execute(
            row["send"] - minute * 60 + self.delay,
            60,
            limit or np.inf,
            depth,
            self.case == "strict",
        )
        if not hit:
            row["status"] = "expired"
        else:
            # A market order that waits for valid depth still pays the observed
            # offer. Only a resting limit order can be priced at its limit.
            price = hit.price if limit is not None else hit.ask
            assert np.isfinite(price) and price > 0
            self.buy(arm, s, qty, price, self.scale(s), end, exit_minute, row, hit, amount)
        return True

    def shared(self):
        m, i = self.m, self.i
        requests = [self.pending] if self.pending else []
        self.pending = None
        current = sorted(m.events[i], key=lambda v: (v[0] != "recovery", -v[2], v[1]))
        requests.extend((a, s) for a, s, _ in current if a == "recovery")
        requests.extend(("mean", r.symbol) for r in m.legacy[i])
        requests.extend((a, s) for a, s, _ in current if a == "pullback")
        # Size on the shared sleeve reserved before the first weekly poll.
        # Early simultaneous ticker conflicts use the plan, never the later fill.
        self.shadow, self.available = self.pre_week
        reserved_names = {t.ticker for t in m.weeks.get(i, [])} if self.week_reserved else set()
        sequence = []
        for rank, (arm, s) in enumerate(requests):
            if arm == "mean":
                sequence.append((1, rank, arm, s, None))
            elif (i, s) in m.insider:
                minute, limit = m.insider[i, s]
                sequence.append((minute, rank, arm, s, limit))
        for minute, _, arm, s, limit in sorted(sequence):
            if s in reserved_names:
                self.log(arm, s, "weekly_conflict")
                continue
            if self.week_reserved and minute < 5 and limit and self.b.spacing:
                # The single throttled limit route is dedicated to weekly orders
                # until their cutoff. Do not replay an old insider quote at 09:35.
                self.log(arm, s, "route_busy")
                continue
            held = [t for t in self.shadow if t.arm in ref.POOL]
            if any(t.ticker == s for t in held) or s in self.closed:
                continue
            if len(held) >= 3 or sum(t.amount for t in held) > 750:
                if arm != "recovery" or self.pending:
                    continue
                choices = []
                for t in held:
                    if t.arm != "pullback" or i - t.start < 5 or t.end == i:
                        continue
                    a, spy = m.closes[t.ticker], m.closes["SPY"]
                    gap = a[i - 1] / a[i - 4] - spy[i - 1] / spy[i - 4]
                    if gap < 0:
                        choices.append((gap, t.ticker, t))
                if choices:
                    victim = min(choices)[2]
                    victim.end, victim.exit_min = i, m.minutes[i] - 5
                    self.pending = (arm, s)
                    break
                continue
            if arm == "mean":
                r = next(r for r in m.legacy[i] if r.symbol == s)
                j = m.dates.index(r.exit)
                self.single(arm, s, min(300, r.budget / 10), j, minute, m.legacy_exit[i, s])
            elif i + 9 < len(m.dates):
                self.single(
                    arm,
                    s,
                    450 if arm == "recovery" else 300,
                    i + 9,
                    minute,
                    m.minutes[i + 9] - 5,
                    limit,
                )

    def allocate(self):
        m, i = self.m, self.i
        self.reset_shadow()
        sectors = {self.sector(t.ticker) for t in self.live if t.arm == "rotation"}
        occupied = self.closed | {t.ticker for t in self.live}
        if self.pending:
            occupied.add(self.pending[1])
        for r, j, target in prev.rank_plans(m.events24[i], m.events25[i], "BD", set()):
            s = r.symbol
            sector = self.sector(s)
            if s in occupied or sector == "other" or sector in sectors or len(sectors) >= 4:
                continue
            status, _, limit = prior.buy_eligibility(
                m.bidask[self.day, "buy", s], m.raw_open.get((self.day, s)), self.case
            )
            if status != "ready":
                self.log("rotation", s, status)
                continue
            if self.single("rotation", s, target, j, 16, m.minutes[j] - 15, limit):
                sectors.add(sector)
                occupied.add(s)

    def exit(self, lots):
        # Enforce sufficient bid size for the simultaneous exits of all strategies.
        first = lots[0]
        s, minute = first.ticker, first.exit_min
        event = first.arm == "rotation"
        book = self.m.bidask[self.day, "sell", s] if event else self.m.extra[self.day, minute, s][1]
        scale = self.scale(s)
        shares = sum(t.qty for t in lots)
        hit = prior.liquidation(book, shares, self.case)
        if hit:
            bid, second, depth = hit
            assert depth >= shares
        else:
            # Liquidation risk on a missing window stays in the account.
            mark = self.m.opens if minute <= 1 else self.m.closes
            bid = mark[s][self.i] / scale * 0.995
            second, depth = np.nan, 0
        for t in lots:
            # Keep order quantities exact. Isolate the adjusted-series return
            # component from sale proceeds, depth, fees and order quantities.
            assert 0.95 < scale / t.scale < 1.05, "Review split or price discontinuity"
            qty = t.qty
            proceeds = bid * qty
            adjustment = 0 if self.case == "price_only" else bid * (t.units * scale - qty)
            self.cash += proceeds + adjustment
            if self.case == "settled" or minute == 1:
                self.unsettled += proceeds
            cost = self.pay(proceeds, qty, True)
            self.trades.append(
                dict(
                    arm=t.arm,
                    symbol=s,
                    entry=self.m.dates[t.start],
                    exit=self.day,
                    price=t.price,
                    quantity=t.qty,
                    amount=t.amount,
                    exit_min=minute,
                    exit_price=bid,
                    exit_qty=qty,
                    depth=depth,
                    second=second,
                    fallback=not hit,
                    proceeds=proceeds,
                    adjustment=adjustment,
                    cost=t.fees + cost,
                    net=proceeds + adjustment - t.amount - t.fees - cost,
                )
            )
            self.closed.add(s)
            self.live.remove(t)

    def close_due(self, morning):
        groups = defaultdict(list)
        for t in self.live:
            if t.end == self.i and (t.exit_min <= 1) == morning:
                groups[t.exit_min, t.ticker].append(t)
        for _, group in sorted(groups.items()):
            self.exit(group)

    def run(self):
        m = self.m
        for i, day in enumerate(m.dates):
            self.i, self.day = i, day
            self.fees = Counter()
            self.closed = set()
            self.unsettled = self.invested = self.next_limit = 0.0
            self.week_reserved = False
            active = bool(self.live)
            if i == 0:
                self.charge(funding=self.b.funding(self.cash))
            elif self.case == "currency" and self.b.exchange:
                self.charge(currency=self.cash * (1 - m.fx[i] / m.fx[i - 1]))
            if self.month != day[:7]:
                self.month = day[:7]
                self.charge(subscription=self.b.monthly(self.events, self.case))
            self.close_due(True)
            self.pre_week = self.live.copy(), self.cash - self.unsettled
            if i in m.weeks:
                self.weekly()
            self.shared()
            if self.case != "settled":
                self.unsettled = 0
            if self.events:
                self.allocate()
            invested = sum(t.amount for t in self.live)
            assert invested <= 8700.00001
            assert sum(t.amount for t in self.live if t.arm in WEEK | EVENT) <= 7500.00001
            assert sum(t.amount for t in self.live if t.arm in ref.POOL) <= 900.00001
            assert all(t.end >= i for t in self.live)
            self.close_due(False)
            self.reset_shadow()
            for r in m.friday[i]:
                self.single("friday", r.symbol, 100, i + 1, m.minutes[i] - 4, 1)
            if i == len(m.dates) - 1:
                self.charge(funding=self.b.funding(self.cash, withdrawal=True))
            equity = self.cash + sum(
                (t.qty / self.scale(t.ticker) if self.case == "price_only" else t.units)
                * m.closes[t.ticker][i]
                for t in self.live
            )
            assert np.isfinite(equity) and self.cash >= 0
            self.days.append(
                dict(
                    day=day,
                    equity=equity,
                    cash=self.cash,
                    active=int(active or self.invested > 0),
                    invested=invested,
                    overnight=sum(t.amount for t in self.live),
                    purchases=self.invested,
                    **self.fees,
                )
            )
        assert not self.live
        days = pd.DataFrame(self.days).fillna(0).set_index("day")
        trades = pd.DataFrame(self.trades)
        fixed = days.reindex(columns=["funding", "subscription", "currency"], fill_value=0)
        assert abs(self.cash - 10000 - trades.net.sum() + fixed.sum().sum()) < 1e-5
        orders = pd.DataFrame(self.orders)
        fills = orders[orders.status == "filled"]
        assert len(fills) == len(trades) and (fills.price <= fills.limit + 1e-8).all()
        assert (fills.send + self.delay < fills.deadline).all()
        limits = orders[orders.send.notna() & np.isfinite(orders.limit)]
        if self.b.spacing:
            assert (limits.groupby("day").send.diff().dropna() >= self.b.spacing).all()
        assert limits.groupby("day").size().max() < 50
        assert (fills.amount <= fills.budget + 1e-6).all()
        assert abs(fills.amount.sum() - trades.amount.sum()) < 1e-5
        if self.b.whole:
            assert (trades.quantity % 1 == 0).all()
        assert (trades.quantity == trades.exit_qty).all()
        if self.case != "spy":
            assert not (trades.symbol == "SPY").any()
        return days, trades, orders


def metrics(days, trades, orders, period):
    d = days if period == "all" else days[days.index.str.startswith(period)]
    start = days.equity.shift(fill_value=10000.0).loc[d.index[0]]
    eq = np.r_[start, d.equity]
    bought = trades.entry.isin(d.index)
    sold = trades.exit.isin(d.index)
    submitted = orders[orders.day.isin(d.index)]
    fields = [
        "subscription",
        "funding",
        "currency",
        "sec",
        "taf",
        "commission",
        "venue",
        "reporting",
        "fx",
        "friction",
    ]
    costs = d.reindex(columns=fields, fill_value=0).sum().to_dict()
    return dict(
        period=period,
        net=eq[-1] - start,
        drawdown=max(np.maximum.accumulate(eq) - eq),
        utilization=d.invested.mean() / 100,
        overnight=d.overnight.mean() / 100,
        active=d.active.sum(),
        buy_days=(d.purchases > 0).sum(),
        buys=bought.sum(),
        sales=sold.sum(),
        turnover=d.purchases.sum() + trades.loc[sold, "proceeds"].sum(),
        skipped_whole=(submitted.status == "whole").sum(),
        expired=(submitted.status == "expired").sum(),
        late=(submitted.status == "late").sum(),
        fallback=trades.loc[sold, "fallback"].sum(),
        costs=sum(costs.values()),
        **costs,
    )


def report():
    daily = pd.read_csv(OUT / "daily.csv")
    summary = pd.read_csv(OUT / "summary.csv")
    dates = sorted(daily.day.unique())
    paths = {}
    for key, frame in daily.groupby(["portfolio", "case", "broker"]):
        assert frame.day.tolist() == dates
        paths["".join(key)] = frame.equity.round(2).tolist()
    payload = dict(
        dates=dates,
        split=sum(day < "2026" for day in dates),
        summary=summary.to_dict("records"),
        paths=paths,
    )
    html = Path(__file__).with_suffix(".html").read_text(encoding="utf8")
    data = json.dumps(payload, allow_nan=False).replace("<", r"\u003c")
    (OUT / "report.html").write_text(html.replace("/*DATA*/{}", data), encoding="utf8")


def run():
    m, manifest = load()
    tables = defaultdict(list)
    rows = []
    for case in CASES:
        for events in [False, True]:
            for broker in BROKERS:
                tag = dict(portfolio="BD" if events else "fixed", case=case, broker=broker.name)
                d, t, o = Replay(m, broker, events, case).run()
                for period in ("2025", "2026", "all"):
                    rows.append(dict(**tag, **metrics(d, t, o, period)))
                tables["daily"].append(d.reset_index().assign(**tag))
                if case in ("base", "pool"):
                    tables["trades"].append(t.assign(**tag))
                    tables["orders"].append(o.assign(**tag))
        print("Finished", case, flush=True)
    tables["summary"].append(pd.DataFrame(rows))
    old = OUT / "manifest.json"
    if old.exists() and json.loads(old.read_bytes())["extra"] != manifest["extra"]:
        raise ValueError("Check quote cache fingerprint")
    for name, frames in tables.items():
        dest = OUT / (name + ".csv")
        pd.concat(frames, ignore_index=True).to_csv(
            dest, index=False, lineterminator="\n", float_format="%.8f"
        )
        manifest[dest.name] = hashlib.sha256(dest.read_bytes()).hexdigest()
    old.write_text(json.dumps(manifest, indent=2))
    report()
    print(manifest["summary.csv"])


if __name__ == "__main__":
    run()
