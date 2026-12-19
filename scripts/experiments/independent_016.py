"""Cycle 016. Standalone signals and a shared-capital, simulation-only replay."""

import argparse
import hashlib
import json
import time
from datetime import timedelta
from urllib.parse import urlencode

import allocation_014 as ref
import conditional_allocation_015 as prior
import numpy as np
import pandas as pd

from quantlab.calendars import schedule
from quantlab.domain import instant

OUT = ref.OUT.parent / "ql-cycle-016"
CACHE = OUT / "sip"
SIP_SHA = "9b875e8ec7c51e551d17ad71551fa3ee79436cac82b5b6ef42305d7b3a34a909"
RULES = ("fixed", "gap", "rebound", "recovery", "quiet", "blend")
CASES = ("base", "double", "later", "partial", "miss4", "idle50")


def signals(prices, opens, dollars, members, sectors, exclude):
    """The last row is the previous session. Normalize using historical sector peers."""
    valid = members[
        (members.start <= prices.index[0]) & (members.end.isna() | (members.end > prices.index[-1]))
    ]
    names = sorted((set(valid.ticker) & set(prices) & set(sectors)) - {"FOX", "NWS", "GOOG", "SPY"})
    p = prices[names]
    dollar = dollars[names]
    med = dollar.iloc[:-1].median()
    op = opens.iloc[-1][names]
    keep = (p > 0).all() & (dollar > 0).all() & (med >= 1e8) & (op > 0)
    group = pd.Series({s: sectors[s] for s in names if keep[s]}, dtype="object")
    gap = (op / p.iloc[-2] - 1)[keep]
    day = (p.iloc[-1] / op - 1)[keep]
    gap = gap - gap.groupby(group).transform("median")
    day = day - day.groupby(group).transform("median")
    ratio = (dollar.iloc[-1] / med)[keep]
    frame = pd.DataFrame(dict(gap=gap, day=day, ratio=ratio, sector=group))
    frame = frame.loc[~frame.index.isin(set(exclude) | {"AAPL", "AMZN"})]
    return frame


def select(frame):
    drop = frame.gap.between(-0.08, -0.01)
    rebound = drop & (frame.day >= -0.5 * frame.gap)
    recovered = np.minimum(-frame.gap, frame.day)
    quiet = frame.gap.between(0.01, 0.08) & (frame.day > 0) & (frame.ratio <= 1.2)

    def rank(mask, score):
        return list(score[mask].sort_values(ascending=False, kind="stable").index[:12])

    ranks = dict(
        gap=rank(drop, -frame.gap),
        rebound=rank(rebound, recovered),
        recovery=rank(rebound & (frame.ratio >= 1.5), recovered * np.log1p(frame.ratio)),
        quiet=rank(quiet, frame.gap + frame.day),
    )
    # Alternate the two lists, recovery first. A sparse leg leaves room for the other.
    ranks["blend"] = [
        names[k]
        for k in range(12)
        for names in (ranks["recovery"], ranks["quiet"])
        if k < len(names)
    ]
    return ranks


def prepare(m):
    px, op, dollars, members = ref.weekly.load(ref.END)
    m.ranks = {}
    snapshots = []
    for start, picks in m.weeks.items():
        excluded = {t.ticker for t in picks}
        for i in range(start + 1, m.ends[start]):
            k = px.index.get_loc(m.days[i])
            h = slice(k - 21, k)
            f = signals(
                px.iloc[h],
                op.iloc[h],
                dollars.iloc[h],
                members,
                m.sectors[m.days[i - 1].year],
                excluded,
            )
            m.ranks[i] = select(f)
            for rule, names in m.ranks[i].items():
                assert not set(names) & excluded
                for rank, s in enumerate(names):
                    snapshots.append(
                        dict(
                            entry=m.dates[i],
                            asof=m.dates[i - 1],
                            ticker=s,
                            rule=rule,
                            rank=rank + 1,
                            **f.loc[s].to_dict(),
                        )
                    )
    return pd.DataFrame(snapshots)


def tape(m, fetch):
    if fetch:
        from quantlab.data.providers import Alpaca, request_json

        client = Alpaca()
        CACHE.mkdir(parents=True, exist_ok=True)
    m.minute = {}
    digest = hashlib.sha256()
    for n, (i, ranks) in enumerate(sorted(m.ranks.items())):
        symbols = sorted({s.replace("-", ".") for names in ranks.values() for s in names} | {"SPY"})
        day = m.dates[i]
        path = CACHE / f"{day}.json"
        opening = schedule("XNYS", int(day[:4]))[day][0]
        if fetch and not path.exists():
            params = dict(
                symbols=",".join(symbols),
                start=opening.isoformat(),
                end=(opening + timedelta(minutes=20, seconds=-1)).isoformat(),
                timeframe="1Min",
                feed="sip",
                adjustment="raw",
                limit=10000,
            )
            response = request_json(
                "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params), client.headers
            )
            if response.get("next_page_token") or not isinstance(response.get("bars"), dict):
                raise ValueError(day)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(dict(symbols=symbols, bars=response["bars"]), sort_keys=True),
                encoding="utf8",
            )
            tmp.replace(path)
            if n % 50 == 0:
                print(n + 1, "of", len(m.ranks), day, flush=True)
            time.sleep(0.31)
        blob = path.read_bytes()
        digest.update(blob)
        data = json.loads(blob)
        assert data["symbols"] == symbols
        for symbol, bars in data["bars"].items():
            m.minute[i, symbol.replace(".", "-")] = {
                int((instant(b["t"]) - opening).total_seconds() // 60): b for b in bars
            }
    m.minute_digest = digest.hexdigest()
    if m.minute_digest != SIP_SHA:
        raise ValueError(f"Opening tape changed ({m.minute_digest}). Review before scoring.")
    print(len(m.ranks), len(m.minute), m.minute_digest, flush=True)


class Portfolio(ref.Replay):
    """Reuse the 014 accounting rules. No signals from any other portfolio enter the ranking."""

    def __init__(self, m, rule, case):
        super().__init__(m, "A", 5, case)
        self.rule = rule
        self.orders = []

    def sell(self, t, price, why):
        # The 014 rotation slot supplies the existing supplementary cash limits.
        # Record these orders separately and keep them out of weekly score histories.
        if t.arm == "rotation":
            t.arm = "independent"
        super().sell(t, price, why)

    def shared(self):
        super().shared()
        self.allocate()

    def entry_fill(self, bars):
        return ref.limit_fill(bars, 20, self.bp, earliest=19 if self.case == "later" else 16)

    def candidate_fill(self, symbol, size, bars):
        return self.entry_fill(bars)

    def candidate_limit(self):
        return 750

    def allocate(self):
        if self.rule == "fixed" or self.i not in self.m.ranks:
            return
        # Post-hoc diagnostic only. Use this account's actual holdings before new orders.
        if self.case == "idle50" and sum(t.amount for t in self.live) >= 5000:
            return
        positions = [t for t in self.live if t.arm == "rotation"]
        held = {t.ticker for t in self.live} | self.closed
        if self.pending:
            held.add(self.pending[1])
        sectors = {self.sector(t.ticker) for t in positions}
        budget = min(
            3000 - self.used(ref.EXTRA),
            7500 - self.used(ref.WEEKLY | ref.EXTRA),
            self.cash - 1300 - (900 - self.used(ref.POOL)) - 300 - 4 * self.fee,
        )
        slots = min(4 - len(positions), int(budget // 150))
        if slots < 1:
            return
        chosen = []
        for s in self.m.ranks[self.i][self.rule]:
            sec = self.sector(s)
            if s in held or sec in sectors or sec == "other":
                continue
            existing = sum(t.amount for t in self.live if self.sector(t.ticker) == sec)
            if existing > 2350:
                continue
            chosen.append((s, sec, 2500 - existing))
            sectors.add(sec)
            if len(chosen) == slots:
                break
        for s, sec, sector_room in chosen:
            size = min(self.candidate_limit(), budget / len(chosen), sector_room)
            bars = self.m.minute.get((self.i, s), {})
            hit = self.candidate_fill(s, size, bars)
            submitted = False
            if hit is not None:
                minute, ratio = hit
                price = ratio * self.m.opens[s][self.i]
                submitted = self.book(
                    "rotation", s, price, size, self.i + 1, minute, source=self.rule
                )
            self.orders.append(
                dict(
                    day=self.m.dates[self.i],
                    ticker=s,
                    sector=sec,
                    intended=size,
                    filled=submitted,
                    opening=0 in bars,
                )
            )
        live = [t for t in self.live if t.arm == "rotation"]
        assert len(live) == len({self.sector(t.ticker) for t in live}) <= 4
        assert self.used(ref.EXTRA) <= 3000.00001
        assert self.cash >= 1299.9999


def matched(m, run, trades):
    index = {d: i for i, d in enumerate(m.dates)}
    for t in trades.itertuples():
        if t.arm != "independent":
            yield 0.0
            continue
        i = index[t.entry]
        spy = m.minute[i, "SPY"]
        buy = m.opens["SPY"][i] * spy[t.minute]["o"] / spy[0]["o"]
        sell = m.closes["SPY"][index[t.exit]]
        yield t.amount * (sell * (1 - run.bp) / (buy * (1 + run.bp)) - 1) - 2 * run.fee


def screen(results):
    lookup = results.set_index(["rule", "case", "period"]).to_dict("index")
    rows = []
    for rule in RULES[1:]:

        def check(period, strict):
            row = lookup[rule, "base", period]
            fixed = lookup["fixed", "base", period]
            ok = (
                row["delta"] > 0
                and row["utilization"] > fixed["utilization"]
                and row["drawdown"] <= 1.1 * fixed["drawdown"]
                and row["entry_dates"] >= 20
            )
            return ok and (
                not strict
                or (
                    row["no_best"] > 0
                    and lookup[rule, "double", period]["delta"] > 0
                    and row["extra"] > row["matched"]
                )
            )

        rows.append(
            dict(
                rule=rule,
                train=check("2025", True),
                passed=check("2025", False) and check("2026", False) and check("all", True),
                train_gain=lookup[rule, "base", "2025"]["delta"],
            )
        )
    screen = pd.DataFrame(rows)
    passing = screen[screen.train].sort_values("train_gain", ascending=False, kind="stable")
    screen["walk_forward"] = screen.index.isin(passing.index[:1])
    return screen


def diagnostics(m, frames):
    """Descriptive only. Compare the same dates to fixed budgets without feeding them to the rule."""
    data = pd.concat(frames["daily"], ignore_index=True)
    tape = pd.concat(frames["trades"], ignore_index=True)
    tape = tape[(tape.case == "base") & (tape.arm == "independent")]
    fixed = data[(data.rule == "fixed") & (data.case == "base")].set_index("day")
    eligible = [m.dates[i] for i in sorted(m.ranks) if fixed.loc[m.dates[i], "invested"] < 5000]
    weeks = prior.week_profit(fixed)
    rng = np.random.default_rng(16016)
    n = len(weeks)
    blocks = (rng.integers(0, n, (5000, (n + 3) // 4, 1)) + np.arange(4)) % n
    draws = blocks.reshape(5000, -1)[:, :n]
    rows = []
    for rule in RULES[1:]:
        daily = data[(data.rule == rule) & (data.case == "base")].set_index("day")
        trades = tape[tape.rule == rule]
        selected = trades[trades.entry.isin(eligible)]
        delta = prior.week_profit(daily) - weeks
        low, high = np.quantile(delta.to_numpy()[draws].sum(axis=1), [0.025, 0.975])
        rows.append(
            dict(
                rule=rule,
                low95=low,
                high95=high,
                incremental_correlation=delta.corr(weeks),
                weak_days=len(eligible),
                weak_fixed=fixed.loc[eligible, "invested"].mean(),
                weak_total=daily.loc[eligible, "invested"].mean(),
                weak_buys=len(selected),
                weak_extra=selected.net.sum(),
                weak_spy=selected.matched.sum(),
                best_ticker=trades.groupby("ticker").net.sum().max(),
                net_win_pct=100 * (trades.net > 0).mean(),
            )
        )
    return pd.DataFrame(rows)


def evaluate(m, signals):
    ref.weekly.check(ref.OUT / "summary.csv", prior.SOURCE)
    previous = (
        pd.read_csv(ref.OUT / "summary.csv")
        .query("config=='A' and window==5")
        .set_index(["case", "period"])
    )
    outputs = {"candidates": [signals], "daily": [], "trades": [], "picks": []}
    rows = []
    for case in CASES:
        for rule in RULES:
            run = Portfolio(m, rule, case)
            daily, trades = run.run()
            trades["matched"] = list(matched(m, run, trades))
            tag = dict(case=case, rule=rule)
            if run.orders:
                outputs["picks"].append(pd.DataFrame(run.orders).assign(**tag))
            outputs["daily"].append(daily.reset_index().assign(**tag))
            outputs["trades"].append(trades.assign(**tag))
            weekly = prior.week_profit(daily)
            if rule == "fixed":
                benchmark = weekly
            for period, (start, end) in ref.PERIODS.items():
                values = ref.metrics(daily, trades, start, end)
                if rule == "fixed":
                    stored = previous.loc["base" if case in {"later", "idle50"} else case, period]
                    np.testing.assert_allclose(
                        [stored[k] for k in values], list(values.values()), rtol=0, atol=1e-6
                    )
                if period in ("all", "2025", "2026"):
                    values.update(prior.compare(weekly, benchmark, period))
                added = trades[(trades.arm == "independent") & trades.entry.between(start, end)]
                closed = trades[(trades.arm == "independent") & trades.exit.between(start, end)]
                values.update(
                    extra=closed.net.sum(),
                    extra_cost=closed.cost.sum(),
                    entry_dates=added.entry.nunique(),
                    extra_entries=len(added),
                    symbols=added.ticker.nunique(),
                )
                rows.append(dict(**tag, period=period, **values))
        print(case, "complete", flush=True)
    results = pd.DataFrame(rows)
    outputs["summary"] = [results]
    outputs["screen"] = [screen(results)]
    outputs["diagnostics"] = [diagnostics(m, outputs)]
    manifest = dict(iex=m.digest, sip=m.minute_digest, baseline=prior.SOURCE)
    for name, frames in outputs.items():
        path = OUT / (name + ".csv")
        pd.concat(frames, ignore_index=True).to_csv(
            path, index=False, float_format="%.8f", lineterminator="\n"
        )
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(outputs["screen"][0].to_string(index=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    market = ref.Inputs()
    candidates = prepare(market)
    tape(market, args.fetch)
    if not args.fetch:
        market.cache()
        evaluate(market, candidates)
