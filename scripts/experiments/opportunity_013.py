"""Cycle 013. Offline shared-capital portfolio. No connections to worker or broker."""

from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

import insider_exits_012 as exits
import numpy as np
import pandas as pd
import weekly_peers_002 as weekly

ROOT = exits.OUT.parent
OUT = ROOT / "ql-cycle-013"
SOURCES = {
    "006/trades.csv": "8a7de5cf9129d1a795ccdd9b6ac1178967a5e19b63e0d673e7deb625ca464f87",
    "006/sip25.csv.gz": "53a8c6dfaa1a07fe0925a4c08f0b2c77255ff466833730bf2ed4ec3946eaf926",
    "006/sip26.csv.gz": "eb26e3be06d8b86c75bca32a12ae8d9891cfd85e434d7b51753015f8655c44b7",
    "004/decisions.csv": "a947125ff3e3584456ae6b57c2ab1e02ca648f44c7ce17b06b624ebc04252fd2",
    "003/teams/trades.csv": "f6dd7b90d1939753dcd16cd93c36d327e93f332df32f612f0ff8af02ebb28ed5",
    "003/overlay_trades.csv": "8c7d4f8f17b27d8e0dd57f1a13f350dbc58a990fdbd8f14dc0b95bad83c385f8",
    "011/signals.csv": exits.HASHES["signals.csv"],
    "011/trades.csv": exits.HASHES["trades.csv"],
}
POLICIES = ("hold", "wait", "fade", "oldest", "broad", "lend", "lend_fade", "extend")
CASES = {"base": (1, 1), "double": (2, 1), "slower": (1, 2)}
POOLS = ("legacy", "recovery", "insiders", "shared")
PERIODS = {
    "all": ("2025-01-01", "2026-09-30"),
    "2025": ("2025-01-01", "2025-12-31"),
    "2025_Q1Q3": ("2025-01-01", "2025-09-30"),
    "2026": ("2026-01-01", "2026-09-30"),
}
ORDER = {"recovery": 0, "mean": 1, "pullback": 2}


def source(key, **kwargs):
    return pd.read_csv(weekly.check(ROOT / ("ql-cycle-" + key), SOURCES[key]), **kwargs)


@dataclass(frozen=True)
class Trade:
    uid: str
    arm: str
    ticker: str
    i: int
    j: int
    amount: float
    at_open: bool = False
    legacy: tuple = ()
    gap: float = 0.0
    event: str = ""
    disclosed: float = 0.0


def plan_weekly(px, dollars, members, days):
    records = source("004/decisions.csv")
    flags = (records.vote - records.pairs).shift().rolling(4).sum() > 0
    assert (flags == records.use_vote_recent).all()
    votes = source("003/teams/trades.csv").query("strategy=='two_vote'")
    scheduled = source("003/overlay_trades.csv").query("strategy=='scheduled'")
    orders = defaultdict(list)
    for r in records.itertuples():
        if r.entry > str(days[-1].date()):
            break
        k = px.index.get_loc(pd.Timestamp(r.entry))
        i = days.get_loc(pd.Timestamp(r.entry))
        assert px.index[k - 1] == pd.Timestamp(r.signal)
        history = px.iloc[k - 64 : k]
        pairs, leaders, followers, _ = weekly.choose(history, dollars.iloc[k - 64 : k], members)
        names = [s for a, b, _ in pairs for s in (a, b)]
        assert set(names) == set(scheduled[scheduled.week == r.week].symbol)
        n = len(names)
        selected = votes[votes.week == r.week]
        assert selected.filled.all() and not selected.missing_end.any()
        adaptive = list(selected.symbol) if r.use_vote_recent else names
        last = min(pd.Timestamp(r.week), days[-1])
        j = days.get_loc(last)
        close = px.loc[r.entry : last]
        relative = (close / history.iloc[-1]).sub(close.SPY / history.iloc[-1].SPY, axis=0)
        early = {}
        for a, b, peers in pairs:
            failure = weekly.exit_index(relative, a, peers)
            if failure is not None:
                early[a] = early[b] = i + failure
        for arm, budget, tickers in [
            ("adaptive", 3000, adaptive),
            ("mix", 1800, weekly.independent(leaders, followers, n)),
            ("followers", 1500, followers[:n]),
            ("joint", 1200, names),
        ]:
            assert 4 <= len(set(tickers)) == len(tickers) <= 6
            for t in tickers:
                stop = arm == "joint" and t in early
                orders[i].append(
                    Trade(
                        f"{arm}-{i}-{t}",
                        arm,
                        t,
                        i,
                        early[t] if stop else j,
                        budget / len(tickers),
                        stop,
                    )
                )
    return orders


class Market:
    def __init__(self):
        px, op, dollars, members = weekly.load("2026-12-11")
        self.days = px.loc["2025-01-01":"2026-09-30"].index
        self.weeks = plan_weekly(px, dollars, members, self.days)
        self.close = {s: px.loc[self.days, s].to_numpy() for s in px}
        self.open = {s: op.loc[self.days, s].to_numpy() for s in op}
        self.events = defaultdict(list)
        self.weekends = defaultdict(list)
        daily = []
        for year in ("25", "26"):
            data = source(
                "006/sip" + year + ".csv.gz", usecols=["symbol", "time", "session", "close", "open"]
            )
            group = data.sort_values("time").groupby(["session", "symbol"])
            daily.append(pd.concat([group.close.last(), group.open.first()], axis=1))
        self.raw = pd.concat(daily).sort_index()
        tape = source("006/trades.csv")
        for r in tape.query(
            "case=='base' and strategy in ['mean_reversion','overnight_weekend']"
        ).itertuples():
            if r.entry > "2026-09-30":
                continue
            i, j = [self.days.get_loc(pd.Timestamp(v)) for v in (r.entry, r.exit)]
            mean = r.strategy == "mean_reversion"
            arm = "mean" if mean else "friday"
            # Frozen 006 risk cap used ten times the account size. Entry and stop
            # prices do not depend on allocation for either of these two arms.
            amount = min(300, np.floor(r.budget * 10 + 1e-6) / 100) if mean else 100
            t = Trade(f"{arm}-{i}-{r.symbol}", arm, r.symbol, i, j, amount, legacy=(r.buy, r.sell))
            (self.events if mean else self.weekends)[i].append(t)
        for r in source("011/signals.csv").itertuples():
            i = self.days.get_loc(pd.Timestamp(r.signal)) + 1
            assert r.filed < r.signal and i + 11 < len(self.days)
            arm = "recovery" if r.recovery else "pullback"
            self.events[i].append(
                Trade(
                    r.accession,
                    arm,
                    r.ticker,
                    i,
                    i + 9,
                    450 if r.recovery else 300,
                    gap=-r.relative20,
                    disclosed=r.value,
                )
            )
        amounts = source("011/signals.csv").set_index("accession").value.to_dict()
        for rows in self.events.values():
            rows.sort(key=lambda t: (ORDER[t.arm], -amounts.get(t.uid, 0), t.ticker))
        self.saved = source("011/trades.csv").query("case=='base'")
        self.cache = {}

    def performance(self, t, mult):
        key = (t.uid, t.i, t.j, t.amount, t.at_open, mult)
        if key in self.cache:
            return self.cache[key]
        dates = self.days[t.i : t.j + 1]
        if t.legacy:
            buy, sell = t.legacy
            marks = self.raw.xs(t.ticker, level="symbol").loc[
                str(dates[0].date()) : str(dates[-1].date())
            ]
            prices = marks.close.to_numpy(copy=True)
            prices[-1] = marks.open.iloc[-1] if t.at_open else sell
        else:
            buy = self.open[t.ticker][t.i]
            prices = self.close[t.ticker][t.i : t.j + 1].copy()
            if t.at_open:
                prices[-1] = self.open[t.ticker][t.j]
        assert (
            len(prices) == len(dates)
            and np.isfinite(prices).all()
            and (prices > 0).all()
            and buy > 0
        ), t
        rate = mult * 0.0008
        qty = t.amount / (buy * (1 + rate))
        profit = qty * prices - t.amount - 0.01 * mult
        profit[-1] -= rate * qty * prices[-1] + 0.01 * mult
        cost = qty * (buy + prices[-1]) * rate + 0.02 * mult
        self.cache[key] = (np.diff(profit, prepend=0.0), float(profit[-1]), float(cost))
        return self.cache[key]

    def relative(self, t, k, lookback):
        start = k - lookback
        assert start >= t.i

        def gain(s):
            return self.close[s][k] / self.close[s][start]

        return gain(t.ticker) - gain("SPY")

    def extend(self, t):
        k = t.i + 8

        def gain(s):
            return self.close[s][k] / self.open[s][t.i]

        return self.relative(t, k, 3) > 0 and gain(t.ticker) - gain("SPY") < t.gap / 2


def total(rows):
    return sum(t.amount for t in rows)


def eligible(t, pool):
    if pool == "legacy":
        return t.arm == "mean"
    if pool == "recovery":
        return t.arm == "recovery"
    return pool == "shared" or t.arm != "mean"


def choose_sale(market, active, i, policy, target):
    # i is the intended execution session. No prices after close i-1 enter the choice.
    if policy not in ("fade", "oldest", "broad", "lend_fade"):
        return None
    if target.arm != "recovery" and not (policy == "broad" and target.arm == "pullback"):
        return None
    options = []
    for t in active:
        peer_upgrade = (
            policy == "broad"
            and t.arm == target.arm
            and target.disclosed >= max(500000, 2 * t.disclosed)
        )
        if (ORDER[t.arm] <= ORDER[target.arm] and not peer_upgrade) or i - t.i < 5:
            continue
        if not t.legacy and t.j == i:
            continue  # Known scheduled exit. Do not inspect future stop times.
        momentum = market.relative(t, i - 1, 3)
        if policy == "oldest" or momentum < 0:
            options.append((t.i if policy == "oldest" else momentum, t.uid, t))
    return min(options)[2] if options else None


def replay(market, pool, policy, case, choices=None, veto=None, protect_mean=False):
    mult, wait = CASES[case]
    days = market.days
    holdings = {}
    active = []
    weekly_open = []
    weekend = []
    realized = 0.0
    released = 0.0
    pending = None
    log = []
    for i, day in enumerate(days):
        rule = choices.get(day.to_period("Q"), "hold") if choices is not None else policy
        for t in active + weekly_open + weekend:
            if t.j < i:
                realized += market.performance(t, mult)[1]
                if t.arm == "joint" and t.at_open:
                    released += t.amount
        weekend = [t for t in weekend if t.j >= i]
        active = [t for t in active if t.j >= i]
        weekly_open = [t for t in weekly_open if t.j >= i]
        # Leave $300 for Friday, $300 for manual, $1,000 reserve and $1 for entry fees.
        limit = min(8400, np.floor((8399 + realized) * 100) / 100)
        if i in market.weeks:
            assert not weekly_open
            released = 0.0
            scale = min(1.0, (limit - max(900, total(active))) / 7500)
            for pick in market.weeks[i]:
                t = replace(
                    pick,
                    amount=round(scale * pick.amount, 2)
                    if scale == 1
                    else np.floor(scale * pick.amount * 100) / 100,
                )
                weekly_open.append(t)
                holdings[t.uid] = t
        friday = market.weekends.get(i, [])
        free = max(0.0, limit + 300 - total(weekly_open) - total(active))
        for t in friday:
            if free < len(friday) * 100:
                t = replace(t, amount=np.floor(free / len(friday) * 100) / 100)
                if t.amount < 1:
                    continue
            weekend.append(t)
            holdings[t.uid] = t
        room = min(900, round(limit - total(weekly_open), 2))
        if pending and pending[0] == i:
            _, request, record = pending
            amount = min(request.amount, round(room - total(active), 2))
            if pool == "recovery":
                amount = min(amount, 300)
            if amount >= 150 and len(active) < 3:
                # Any queued candidate is an insider. Mean signals expire at their original entry.
                t = replace(request, i=i, j=i + 9, amount=amount, event=record["action"])
                holdings[t.uid] = t
                active.append(t)
                record["filled"] = True
            pending = None
        for request in market.events.get(i, []):
            if not eligible(request, pool):
                continue
            if any(t.ticker == request.ticker for t in active):
                continue
            available = round(room - total(active), 2)
            amount = min(request.amount, available)
            if pending is None and len(active) < 3 and amount >= 150:
                if pool == "recovery":
                    amount = min(300, amount)
                t = replace(request, amount=amount)
                holdings[t.uid] = t
                active.append(t)
                continue
            if pending or (
                request.arm != "recovery" and not (rule == "broad" and request.arm == "pullback")
            ):
                continue
            record = dict(
                signal=days[i - 1],
                wanted=request.ticker,
                target=request.uid,
                action="blocked",
                filled=False,
                sold="",
                old_uid="",
                old_amount=0.0,
                old_net=0.0,
                release_net=0.0,
            )
            log.append(record)
            if rule in ("lend", "lend_fade") and len(active) < 4 and i not in market.weeks:
                extra = round(
                    min(
                        300 if pool == "recovery" else 450,
                        limit - total(weekly_open) - total(active),
                        900 + min(450, released) - total(active),
                    ),
                    2,
                )
                if extra >= 150:
                    t = replace(request, amount=extra, event="loan")
                    holdings[t.uid] = t
                    active.append(t)
                    record.update(action="loan", filled=True)
                    continue
            if total(active) > 900 or len(active) > 3:
                continue
            victim = choose_sale(market, active, i, rule, request)
            if request.uid == veto or (protect_mean and victim and victim.arm == "mean"):
                victim = None
            if victim:
                sale = replace(victim, j=i, at_open=True)
                active[active.index(victim)] = sale
                holdings[sale.uid] = sale
                record.update(
                    action="switch",
                    sold=victim.ticker,
                    old_uid=victim.uid,
                    target_arm=request.arm,
                    disclosure=request.disclosed,
                    original_disclosure=victim.disclosed,
                    age=i - victim.i,
                    recent_excess=market.relative(victim, i - 1, 3),
                    old_arm=victim.arm,
                    old_amount=victim.amount,
                    sale=day,
                    scheduled=days[victim.j],
                    old_net=market.performance(victim, mult)[1],
                    release_net=market.performance(sale, mult)[1],
                )
                pending = (i + wait, request, record)
            elif rule == "wait":
                record.update(action="wait")
                pending = (i + wait, request, record)
        # Decide extensions after the ninth close, without consulting tomorrow's signals.
        if rule == "extend":
            still = [t for t in active if t.j > i]
            if len(still) < 3 and total(still) <= 600:
                for t in still:
                    if t.arm == "recovery" and i == t.i + 8 and market.extend(t):
                        ext = replace(t, j=t.i + 11, event="extension")
                        holdings[t.uid] = ext
                        active[active.index(t)] = ext
        assert total(active) + total(weekly_open) <= 8400.001
    assert pending is None
    for row in log:
        target = holdings.get(row["target"])
        row["incoming_net"] = market.performance(target, mult)[1] if target else 0
        row["incoming_amount"] = target.amount if target else 0
        row["entered"] = days[target.i] if target else pd.NaT
        row["direct"] = row["release_net"] - row["old_net"] + row["incoming_net"]
    return list(holdings.values()), log


def ledger(market, trades, case):
    days = market.days
    steps = np.zeros(len(days))
    busy = steps.copy()
    spy = steps.copy()
    arms = defaultdict(lambda: np.zeros(len(days)))
    tickers = defaultdict(lambda: np.zeros(len(days)))
    realized = steps.copy()
    fees = steps.copy()
    costs = steps.copy()
    rows = []
    for t in trades:
        mult = CASES[case][0]
        delta, net, cost = market.performance(t, mult)
        sl = slice(t.i, t.j + 1)
        steps[sl] += delta
        arms[t.arm][sl] += delta
        busy[sl] += t.amount
        tickers[t.ticker][sl] += t.amount
        realized[t.j] += net
        fees[sl] += 0.01 * mult
        costs[t.j] += cost
        # Same session count and notional. Legacy slots use the daily open/close proxy.
        ref = replace(t, uid="ref-" + t.uid, ticker="SPY", legacy=())
        spy[sl] += market.performance(ref, mult)[0]
        rows.append(
            dict(
                uid=t.uid,
                arm=t.arm,
                ticker=t.ticker,
                entry=days[t.i],
                exit=days[t.j],
                amount=t.amount,
                net=net,
                cost=cost,
                event=t.event,
            )
        )
    assert busy.max() <= 8700.01 and max(v.max() for v in tickers.values()) <= 2000.01
    cash = 10000 + np.r_[0.0, realized.cumsum()[:-1]] - busy - fees
    assert cash.min() >= 1300, cash.min()
    assert abs(steps.sum() - realized.sum()) < 1e-6
    frame = pd.DataFrame(
        dict(net=steps, invested=busy, cash=cash, spy=spy, cost=costs, **arms), index=days
    )
    frame.index.name = "date"
    return frame, pd.DataFrame(rows)


def verify(market, pool, trades):
    frozen = market.saved[market.saved.rule == ("tilt" if pool == "insiders" else "recovery")]
    actual = trades[trades.arm.isin(["pullback", "recovery"])]
    reference = frozen.set_index("accession")
    common = actual[actual.uid.isin(reference.index)].set_index("uid")
    baseline = reference.loc[common.index]
    normalized = (common.net + 0.02) * baseline.slot / common.amount - 0.02
    np.testing.assert_allclose(normalized, baseline.net, atol=1e-8, rtol=0)
    print(
        pool,
        "original entries reproduced",
        len(common),
        len(reference),
        "resized",
        sum(common.amount != baseline.slot),
    )


def metrics(frame, trades, control, period):
    a, b = PERIODS[period]
    part = frame.loc[a:b]
    diff = part.net - control.net.loc[a:b]
    monthly = diff.groupby(diff.index.to_period("M")).sum()
    path = np.r_[0.0, part.net.cumsum().to_numpy()]
    exits_in = trades[trades.exit.between(a, b)]
    return dict(
        period=period,
        net=part.net.sum(),
        gain=diff.sum(),
        dd=(np.maximum.accumulate(path) - path).max(),
        trades=len(exits_in),
        active=(part.invested > 0).sum(),
        average=part.invested.mean(),
        peak=part.invested.max(),
        min_cash=part.cash.min(),
        spy=part.spy.sum(),
        costs=part.cost.sum(),
        best_removed=monthly.sum() - monthly.max(),
        ahead=(monthly > 1e-7).sum(),
        behind=(monthly < -1e-7).sum(),
        weekly=part[["adaptive", "mix", "joint", "followers"]].sum().sum(),
        friday=part.friday.sum(),
        insiders=part.reindex(columns=["pullback", "recovery"]).sum().sum(),
        mean_net=part.reindex(columns=["mean"]).sum().sum(),
    )


def select(book):
    choices = {}
    for q in pd.period_range("2026Q1", "2026Q3", freq="Q"):
        scores = {p: f.net[f.index < q.start_time].sum() for p, f in book.items()}
        choices[q] = max(scores, key=scores.get)
    return choices


def audit(m, tables):
    results = []
    base = (
        tables["summary"]
        .query("pool=='shared' and case=='base' and period=='all'")
        .set_index("policy")
    )
    for mode in ("fade", "broad"):
        trades, _ = replay(m, "shared", mode, "base", protect_mean=True)
        assert abs(sum(m.performance(t, 1)[1] for t in trades) - base.at[mode, "net"]) < 1e-6
        mask = tables["events"].query(
            "pool=='shared' and policy==@mode and case=='base' and action=='switch'"
        )
        for r in mask.itertuples():
            alternate, _ = replay(m, "shared", mode, "base", veto=r.target)
            daily, _ = ledger(m, alternate, "base")
            value = daily.net.sum()
            results.append(
                dict(
                    policy=mode,
                    signal=r.signal,
                    sold=r.sold,
                    wanted=r.wanted,
                    without=value,
                    gain_without=value - base.at["hold", "net"],
                    marginal=base.at[mode, "net"] - value,
                )
            )
    tables["veto"] = pd.DataFrame(results)
    ref = Trade("passive", "spy", "SPY", 0, len(m.days) - 1, 8699.0)
    steps = m.performance(ref, 1)[0]
    reference = pd.DataFrame({"date": m.days, "net": steps, "equity": 10000 + steps.cumsum()})
    tables["passive"] = reference


def render(tables):
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    for key in ["summary", "daily", "veto", "events"]:
        data = tables[key]
        if key == "daily":
            data = data.query("pool=='shared'")[["date", "policy", "net"]]
        if key == "events":
            data = data.query("pool=='shared' and case=='base' and action=='switch'")
        text = data.to_json(orient="records", date_format="iso").replace("</", "<\\/")
        template = template.replace("__" + key.upper() + "__", text)
    (OUT / "report.html").write_text(template, encoding="utf-8")


def run():
    assert exits.prev.CAPITAL_USD == 10000
    m = Market()
    summary = []
    all_trades = []
    days = []
    events = []
    selection = []
    for pool in POOLS:
        for case in CASES:
            history = {}
            rules = {"legacy": ["hold"], "recovery": ["hold", "broad", "lend", "extend"]}.get(
                pool, [*POLICIES, "quarterly"]
            )
            for policy in rules:
                if policy == "quarterly" and case == "base":
                    choices = select(history)
                    selection.extend(
                        dict(pool=pool, quarter=str(q), policy=v) for q, v in choices.items()
                    )
                meta = dict(pool=pool, policy=policy, case=case)
                rows, records = replay(
                    m, pool, policy, case, choices if policy == "quarterly" else None
                )
                daily, trades = ledger(m, rows, case)
                if case == "base" and policy == "hold" and pool in ("recovery", "insiders"):
                    verify(m, pool, trades)
                history[policy] = daily
                for period in PERIODS:
                    if policy == "quarterly" and period != "2026":
                        continue
                    summary.append({**meta, **metrics(daily, trades, history["hold"], period)})
                if case == "base":
                    all_trades.append(trades.assign(**meta))
                    days.append(daily.reset_index().assign(**meta))
                events.extend({**meta, **v} for v in records)
    tables = {
        "summary": pd.DataFrame(summary),
        "trades": pd.concat(all_trades),
        "daily": pd.concat(days),
        "events": pd.DataFrame(events),
        "selection": pd.DataFrame(selection),
    }
    audit(m, tables)
    OUT.mkdir(exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(OUT / (name + ".csv"), index=False)
    render(tables)
    base = tables["summary"].query("case=='base'")
    print(
        base.pivot(index=["pool", "policy"], columns="period", values="net")
        .join(
            base.query("period=='all'").set_index(["pool", "policy"])[
                ["gain", "dd", "trades", "average", "best_removed"]
            ]
        )
        .round(2)
        .to_string()
    )
    print(tables["selection"])
    return tables


if __name__ == "__main__":
    run()
