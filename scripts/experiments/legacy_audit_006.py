"""Audit existing paper rules with fixed, historical snapshots only. No broker or app writes."""

import hashlib
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from quantlab.calendars import sessions
from quantlab.domain import Context
from quantlab.paper_basket import SYMBOLS, D, shared_budget, shared_entry_sizing
from quantlab.storage import read_bars
from quantlab.strategies import definition, load, range_leaders
from quantlab.worker_performance import performance

OUT = ROOT / "var/experiments/ql-cycle-006"
HASHES = {
    "iex": "0b3980216fa2d7a84bf3631cd34df6345a3b0fb1166959d24db2747390183f48",
    "sip25": "53a8c6dfaa1a07fe0925a4c08f0b2c77255ff466833730bf2ed4ec3946eaf926",
    "sip26": "eb26e3be06d8b86c75bca32a12ae8d9891cfd85e434d7b51753015f8655c44b7",
}
# Frozen reproduction of the pre-migration worker only. New studies use the $10k budget.
FUND = shared_budget(dict(equity="100000", cash="100000"), 10, D(0), capital_limit=D(100000))
CAL = sessions("XNYS", "2025-01-01", "2026-12-11")
DATES = sorted(CAL)
INDEX = {d: i for i, d in enumerate(DATES)}
CASES = [("base", 8, 1), ("tight", 1, 1), ("double", 16, 1), ("later", 8, 3)]
CASES.extend([("two_bp", 2, 1), ("four_bp", 4, 1), ("first_print", 8, 0)])
DAILY = ("mean_reversion", "profit_target")


def checked(p, digest):
    if hashlib.sha256(p.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Different snapshot {p}")
    return p


def ledger():
    db = sqlite3.connect((ROOT / "var/research.sqlite").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    aid = db.execute(
        "select account from paper_basket_orders where day<='2026-12-11' order by rowid desc limit 1"
    ).fetchone()[0]
    # Isolate the historical ledger so later trades cannot change the measured period.
    snap = sqlite3.connect(":memory:")
    snap.row_factory = sqlite3.Row
    for table, stmt in [
        (
            "paper_basket_orders",
            "select * from paper_basket_orders where day<='2026-12-11' and account=? order by rowid",
        ),
        (
            "worker_journal",
            "select id,kind,context,time,symbol from worker_journal where kind='broker' and substr(time,1,10)<='2026-12-11'",
        ),
    ]:
        data = pd.read_sql_query(stmt, db, params=(aid,) if table == "paper_basket_orders" else ())
        data.to_sql(table, snap, index=False)
    db.close()
    orders = snap.execute(
        "select * from paper_basket_orders where cast(qty as real)>0 order by rowid"
    ).fetchall()
    arms = sorted({r["strategy"] for r in orders})
    sums, profits = performance(snap, aid, arms, [])
    result = []
    lots = {}
    closed = []
    for r in orders:
        k = r["strategy"], r["symbol"]
        if r["side"] == "buy":
            assert k not in lots
            lots[k] = r
        else:
            buy = lots.pop(k)
            assert D(r["qty"]) == D(buy["qty"])
            closed.append(
                dict(
                    strategy=k[0],
                    symbol=k[1],
                    entry=buy["day"],
                    exit=r["day"],
                    gross=float(profits[r["cid"]]),
                    cost=float(D(buy["avg"]) * D(buy["qty"])),
                )
            )
    for row in sums:
        s = row["strategy"]
        sold = [x for x in closed if x["strategy"] == s]
        result.append(
            dict(
                strategy=s,
                closed=len(sold),
                winners=sum(x["gross"] > 0 for x in sold),
                entry_dates=len({x["entry"] for x in sold}),
                fees=row["fees"],
                realized=row["realized"] - row["fees"],
                open_cost=sum(
                    float(D(buy["avg"]) * D(buy["qty"])) for k, buy in lots.items() if k[0] == s
                ),
            )
        )
    pd.DataFrame(closed).to_csv(OUT / "paper_closed.csv", index=False)
    paper = pd.DataFrame(result)
    paper.round(2).to_csv(OUT / "paper.csv", index=False)
    print(paper.round(2).to_string(index=False), flush=True)


def amount(ask, dist):
    return float(shared_entry_sizing(FUND, D(0), ask=D(str(ask)), distance=dist)["budget"])


def signals(iex):
    table = {}
    for s in DAILY:
        p = definition(s)["defaults"]
        for symbol in SYMBOLS:
            bars = iex[symbol]
            for i, bar in enumerate(bars):
                if bar.session not in INDEX:
                    continue
                prev = bars[max(0, i - 75) : i]
                idx = INDEX[bar.session]
                if idx and prev[-1].session != DATES[idx - 1]:
                    raise ValueError("Missing signal")
                entry = load(s)(Context(prev, len(prev) - 1, [], p))
                recovery = s == "mean_reversion" and bool(
                    load(s)(Context(prev, len(prev) - 1, [], p, position=True))
                )
                table[s, symbol, idx] = (
                    entry.stop_distance if entry else 0,
                    recovery,
                    p["hold_bars"],
                )
    return table


def minute_tape():
    tape = {}
    coverage = []
    for key in ["sip25", "sip26"]:
        df = pd.read_csv(checked(OUT / (key + ".csv.gz"), HASHES[key]))
        stamps = pd.to_datetime(df.time, utc=True)
        df["minute"] = (
            (
                stamps - pd.to_datetime(df.session.map({d: v[0] for d, v in CAL.items()}), utc=True)
            ).dt.total_seconds()
            / 60
        ).astype(int)
        for (symbol, day), bars in df.groupby(["symbol", "session"]):
            n = int((CAL[day][1] - CAL[day][0]).total_seconds() / 60)
            aligned = bars.set_index("minute").reindex(range(n))
            o = aligned.open.to_numpy()
            c = aligned.close.to_numpy()
            if np.isnan(o[[1, 3, n - 4, n - 2]]).any() or np.isnan(c[-1]):
                raise ValueError((symbol, day, "missing executable print"))
            tape[symbol, INDEX[day]] = o, c
            coverage.append(dict(symbol=symbol, day=day, minutes=n, missing=int(np.isnan(o).sum())))
    assert len(tape) == len(DATES) * len(SYMBOLS)
    pd.DataFrame(coverage).to_csv(OUT / "coverage.csv", index=False)
    return tape


class Book:
    def __init__(self, name, case, bp):
        self.name = name
        self.case = case
        self.slip = bp / 10000
        self.fee = 0.02 if case == "double" else 0.01
        self.trades = []
        self.steps = np.zeros(len(DATES))
        self.held = np.zeros(len(DATES))
        self.active = np.zeros(len(DATES), bool)

    def record(self, symbol, i, j, buy, sell, budget, marks, reason, reference, **extra):
        qty = budget / (buy * (1 + self.slip))

        def net(exit_px):
            return qty * exit_px * (1 - self.slip) - budget - 2 * self.fee

        path = np.array([qty * m - budget - self.fee for m in marks] + [net(sell)])
        assert np.isfinite(path).all() and len(path) == j - i + 1
        self.steps[i : j + 1] += np.diff(path, prepend=0.0)
        self.held[i : max(j, i + 1)] += budget
        self.active[i : j + 1] = True
        self.trades.append(
            dict(
                case=self.case,
                strategy=self.name,
                symbol=symbol,
                entry=DATES[i],
                exit=DATES[j],
                reason=reason,
                budget=budget,
                buy=buy,
                sell=sell,
                net=net(sell),
                control=net(reference),
                cost=qty * (buy + sell) * self.slip + 2 * self.fee,
                **extra,
            )
        )

    def summary(self, end):
        result = []
        for period in ("2025", "2026", "pooled", "Jun26+"):
            idx = np.array(
                [
                    i
                    for i, d in enumerate(DATES)
                    if d <= end
                    and (
                        period == "pooled"
                        or d.startswith(period)
                        or period == "Jun26+"
                        and d >= "2026-06-01"
                    )
                ]
            )
            steps = self.steps[idx]
            path = np.r_[0.0, steps.cumsum()]
            t = [x for x in self.trades if DATES[idx[0]] <= x["exit"] <= DATES[idx[-1]]]
            gains = np.array([x["net"] for x in t])
            result.append(
                dict(
                    strategy=self.name,
                    case=self.case,
                    period=period,
                    net=steps.sum(),
                    dd=(np.maximum.accumulate(path) - path).max(),
                    exits=len(t),
                    active=self.active[idx].sum(),
                    avg_capital=self.held[idx].mean(),
                    max_capital=self.held[idx].max(),
                    wins=(gains > 0).sum(),
                    costs=sum(x["cost"] for x in t),
                    control=sum(x["control"] for x in t),
                    drop5=steps.sum() - sum(sorted(gains, reverse=True)[:5]),
                    worst=min(gains, default=0),
                )
            )
        np.testing.assert_allclose(
            self.steps.sum(), sum(x["net"] for x in self.trades), atol=0.00001
        )
        return result


def replay(book, tape, signal, offset):
    name = book.name
    for s in SYMBOLS:
        if name == "passive":
            book.record(
                s,
                0,
                len(DATES) - 1,
                tape[s, 0][0][offset],
                tape[s, len(DATES) - 1][1][-1],
                10000,
                [tape[s, i][1][-1] for i in range(len(DATES) - 1)],
                "end",
                tape[s, len(DATES) - 1][1][-1],
            )
            continue
        if name in ("overnight", "overnight_weekend", "nonfriday"):
            for i, day in enumerate(DATES[:-1]):
                friday = CAL[day][0].weekday() == 4
                if name == "overnight_weekend" and not friday or name == "nonfriday" and friday:
                    continue
                op, cl = tape[s, i]
                buy = op[-5 + offset]
                sell = tape[s, i + 1][0][offset]
                book.record(s, i, i + 1, buy, sell, 10000, [cl[-1]], "next open", cl[-1])
            continue
        pos = None
        for j in range(len(DATES)):
            op, cl = tape[s, j]
            distance, recovery, limit = signal[name, s, j]
            k = offset
            opened = False
            while k < len(op):
                if pos is None:
                    if opened or k >= 5 or not distance:
                        break
                    buy = op[k]
                    if not np.isfinite(buy):
                        break
                    cash = amount(buy, distance)
                    price = buy * (1 + book.slip)
                    pos = (j, buy, cash, price, distance, [], cl[-1])
                    opened = True
                i, buy, cash, price, width, marks, ref = pos
                bid = cl[k:-1] * (1 - book.slip)
                stop = price - width
                target = price + 5 * price / cash if name == "profit_target" else np.inf
                if not opened and (
                    recovery
                    or j - i >= limit
                    or op[k] * (1 - book.slip) <= stop
                    or op[k] * (1 - book.slip) >= target
                ):
                    reason = (
                        "recovery"
                        if recovery
                        else "time"
                        if j - i >= limit
                        else "stop"
                        if op[k] * (1 - book.slip) <= stop
                        else "target"
                    )
                    sell = op[k]
                else:
                    triggers = np.flatnonzero((bid <= stop) | (bid >= target))
                    if len(triggers):
                        t = triggers[0]
                        reason = "stop" if bid[t] <= stop else "target"
                        k += t + 1
                        while k < len(op) and not np.isfinite(op[k]):
                            k += 1
                        if k >= len(op):
                            marks.append(cl[-1])
                            break
                        sell = op[k]
                    elif j == len(DATES) - 1:
                        reason = "end"
                        sell = cl[-1]
                        k = len(op)
                    else:
                        marks.append(cl[-1])
                        break
                book.record(s, i, j, buy, sell, cash, marks, reason, ref)
                pos = None
                k += 1
        assert pos is None


def monthly(books):
    digest = "509ea40b6d31b32c74f2942adcc1d63d71cf63674ef286935b0c9b6c8a5296a7"
    data = read_bars(checked(ROOT / "var/market/58cf7a806d0b86ca.csv.gz", digest))
    data = {s: seq for s, seq in data.items() if s in range_leaders.WATCHLIST}
    ends = range_leaders.month_ends("2024-12-01", "2026-11-30")
    picks = range_leaders.select(data, ends, 10)
    dates = sorted(ends)
    by_day = {s: {r.session: r for r in seq} for s, seq in data.items()}
    for previous, end in zip(dates, dates[1:]):
        if not "2025-01" <= end[:7] <= "2026-11":
            continue
        days = [d for d in DATES if previous < d <= end]
        universe = [
            seq[end].close / seq[days[0]].open
            for seq in by_day.values()
            if end in seq and days[0] in seq
        ]
        for s, table in picks.items():
            if previous not in table:
                continue
            bars = [by_day[s][d] for d in days]
            for book in books:
                buy = bars[0].open
                cash = min(100, amount(buy, table[previous]))
                stop = buy * (1 + book.slip) - table[previous]
                target = buy * (1 + book.slip) + table[previous]
                reason = "month"
                sell = bars[-1].close
                for j, bar in enumerate(bars):
                    if book.name == "range_hold":
                        continue
                    if book.case == "later":
                        if j + 1 < len(bars) and (bar.close <= stop or bar.close >= target):
                            reason = "stop" if bar.close <= stop else "target"
                            j += 1
                            sell = bars[j].open
                            break
                    elif bar.low <= stop or bar.high >= target:
                        if bar.open <= stop or bar.open >= target:
                            sell = bar.open
                            reason = "stop" if sell <= stop else "target"
                        else:
                            sell = stop if bar.low <= stop else target
                            reason = "stop" if bar.low <= stop else "target"
                        break
                book.record(
                    s,
                    INDEX[days[0]],
                    INDEX[days[j]],
                    buy,
                    sell,
                    cash,
                    [r.close for r in bars[:j]],
                    reason,
                    buy * np.mean(universe),
                )


def diagnostics(frame, steps):
    base = frame[frame.case == "base"]
    out = []
    for arm, group in base.groupby("strategy"):
        x = steps[arm].dropna()
        series = x.groupby(pd.to_datetime(x.index).to_period("W-FRI")).sum().values
        rng = np.random.default_rng(20261214)
        starts = rng.integers(len(series), size=(10000, (len(series) + 3) // 4))
        idx = ((starts[:, :, None] + np.arange(4)) % len(series)).reshape(10000, -1)[
            :, : len(series)
        ]
        lower, upper = np.quantile(series[idx].sum(axis=1), [0.025, 0.975])
        gross = (group.sell / group.buy * group.budget).sum()
        cost = group.budget.sum() + len(group) * 0.02
        by_entry = group.groupby("entry").net.sum()
        out.append(
            dict(
                strategy=arm,
                lower=lower,
                upper=upper,
                break_even_bps=10000 * (gross - cost) / (gross + cost)
                if arm in ("overnight", "overnight_weekend", "nonfriday")
                else np.nan,
                mean_win=group.loc[group.net > 0, "net"].mean(),
                mean_loss=group.loc[group.net < 0, "net"].mean(),
                entry_days=len(by_entry),
                without_best_entry=x.sum() - by_entry.max(),
            )
        )
    pd.DataFrame(out).round(3).to_csv(OUT / "diagnostics.csv", index=False)


def run():
    ledger()
    iex = read_bars(checked(OUT / "iex.csv.gz", HASHES["iex"]))
    signal = signals(iex)
    tape = minute_tape()
    summary = []
    trades = []
    steps = pd.DataFrame(index=DATES)
    for case, bp, offset in CASES:
        books = [
            Book(key, case, bp)
            for key in [
                "overnight",
                "overnight_weekend",
                "nonfriday",
                *DAILY,
                "passive",
                "range_leaders",
                "range_hold",
            ]
        ]
        for b in books[:-2]:
            replay(b, tape, signal, offset)
        monthly(books[-2:])
        np.testing.assert_allclose(books[0].steps, books[1].steps + books[2].steps, atol=0.000001)
        for book in books:
            end = "2026-11-30" if book.name.startswith("range") else DATES[-1]
            summary.extend(book.summary(end))
            trades.extend(book.trades)
            if case == "base":
                steps[book.name] = book.steps
                steps.loc[steps.index > end, book.name] = np.nan
    steps.to_csv(OUT / "daily.csv", index_label="session")
    frame = pd.DataFrame(trades)
    frame.to_csv(OUT / "trades.csv", index=False)
    diagnostics(frame, steps)
    report = pd.DataFrame(summary).round(2)
    report.to_csv(OUT / "summary.csv", index=False)
    print(report.query("case=='base' and period!='Jun26+'").to_string(index=False))
    print(report.query("period=='pooled'").pivot(index="strategy", columns="case", values="net"))


if __name__ == "__main__":
    run()
