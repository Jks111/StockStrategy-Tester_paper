"""Cycle 012. Offline exit comparison for frozen insider strategies."""

import hashlib
from functools import lru_cache
from pathlib import Path

import insider_distress_011 as prior
import numpy as np
import pandas as pd

prev = prior.prev
old = prior.old
OUT = prior.OUT.parent / "ql-cycle-012"
HASHES = {
    "signals.csv": "80c59ae1867bbeb4fa9ea76e53b8613e3743ebcf85d06df666fa77e1fccd0692",
    "trades.csv": "8939aa6d8dbc76640737c2106f397c4651ad037e35418c2025bc8bee230059a7",
}
CASES = {"base": (1, 0, 0), "double": (2, 0, 0), "late_entry": (1, 1, 0), "late_exit": (1, 0, 1)}
ADAPTIVE = ("relative", "price", "two_days", "gap", "failure", "extend")
FOLLOWUP = ("continue", "incomplete", "mature")
RULES = ("fixed", *ADAPTIVE, "eight", "twelve")
PORTFOLIOS = ("recovery", "tilt")
SCOPES = ("recovery", "all")


def exit_plan(rule, stock, market, sigma, price_sigma, gap, lag=0):
    """Return one-based holding sessions, fill type, reason and decision session.
    Inputs are cumulative unhedged returns from entry open. Only inspect closes in order.
    """
    cap = {"eight": 8, "twelve": 12}.get(rule, 10)
    if rule in ("fixed", "eight", "twelve"):
        return cap, False, "scheduled", 0
    if rule in FOLLOWUP:
        excess = np.asarray(stock[:9]) - np.asarray(market[:9])
        if not np.isfinite(excess).all():
            raise ValueError("Missing signal price")
        kind = "incomplete" if excess[-1] < gap / 2 else "mature"
        if excess[-1] > excess[-4] and rule in ("continue", kind):
            return 12, False, "extra_two", 9
        return 10, False, "scheduled", 9
    if rule not in ADAPTIVE:
        raise ValueError(rule)
    peak = 0.0
    excess = []
    extended = False
    for n, (s, m) in enumerate(zip(stock, market, strict=True), start=1):
        if n >= cap:
            break
        if not np.isfinite(s + m):
            raise ValueError("Missing signal price")
        excess.append(s - m)
        x = s if rule == "price" else excess[-1]
        scale = price_sigma if rule == "price" else sigma
        peak = max(peak, x)
        armed = peak >= 2 * scale
        reason = None
        if rule in ("relative", "price", "extend") and armed and peak - x >= scale:
            reason = "giveback"
        if rule == "two_days" and armed and n >= 3 and excess[-1] < excess[-2] < excess[-3]:
            reason = "two_losses"
        if rule == "gap" and peak >= gap / 2 and n >= 2 and x < excess[-2]:
            reason = "gap_fade"
        if rule == "failure" and n == 5 and s < 0 and x < 0:
            reason = "failed_bounce"
        if reason and n + 1 + lag <= cap:
            return n + 1 + lag, True, reason, n
        if rule == "extend" and n == 9 and x >= 2 * sigma and x > excess[-3] and s > 0:
            cap = 15
            extended = True
    return cap, False, "extended" if extended else "scheduled", 9 if rule == "extend" else 0


class Replay:
    def __init__(self, px, opens, data):
        self.days = px.index
        self.px, self.opens = px, opens
        self.rows = list(
            data.sort_values(
                ["signal", "recovery", "value", "ticker"], ascending=[True, False, False, True]
            ).itertuples(index=False)
        )
        self.by_id = {r.accession: r for r in self.rows}
        assert len(self.rows) == len(self.by_id)
        self.starts = {}
        self.vol = {}
        for r in self.rows:
            k = self.days.get_loc(r.signal)
            self.starts[r.accession] = k + 1
            ret = px[[r.ticker, "SPY"]].iloc[k - 20 : k + 1].pct_change(fill_method=None).iloc[1:]
            assert ret.notna().all().all() and r.filed < r.signal and r.relative20 <= -0.03
            self.vol[r.accession] = ((ret[r.ticker] - ret.SPY).std(), ret[r.ticker].std())
            assert min(self.vol[r.accession]) > 0

    @lru_cache(maxsize=30000)
    def plan(self, accession, rule, delay, lag):
        r = self.by_id[accession]
        i = self.starts[accession] + delay

        def gains(t):
            return self.px[t].iloc[i : i + 15].to_numpy() / self.opens[t].iat[i] - 1

        n, at_open, reason, decision = exit_plan(
            rule, gains(r.ticker), gains("SPY"), *self.vol[accession], -r.relative20, lag
        )
        return i, i + n - 1, at_open, reason, decision

    @lru_cache(maxsize=60000)
    def path(self, ticker, i, j, mult, at_open, slot):
        # Use the same price and fee convention as cycle 011.
        prices = self.px[ticker].iloc[i : j + 1].to_numpy(copy=True)
        if at_open:
            prices[-1] = self.opens[ticker].iat[j]
        buy = self.opens[ticker].iat[i]
        if not (np.isfinite(buy) and buy > 0 and np.isfinite(prices).all() and (prices > 0).all()):
            raise ValueError((ticker, i, j))
        rate = mult * 0.0008
        qty = slot / (buy * (1 + rate))
        gross = slot * (prices[-1] / buy - 1)
        values = qty * prices - slot - 0.01 * mult
        values[-1] -= qty * prices[-1] * rate + 0.01 * mult
        return np.diff(np.r_[0.0, values]), float(gross - values[-1])

    def execute(self, portfolio, scope, rule, case, choices=None):
        mult, delay, lag = CASES[case]
        active = {}
        controls = {}
        trades = []
        for r in self.rows:
            if portfolio == "recovery" and not r.recovery:
                continue
            i = self.starts[r.accession] + delay
            active = {t: v for t, v in active.items() if v[0] >= i}
            controls = {t: j for t, j in controls.items() if j >= i}
            room = 900 - sum(v[1] for v in active.values())
            if room < 150 or len(active) >= 3 or r.ticker in active:
                continue
            slot = min(room, 450 if portfolio == "tilt" and r.recovery else 300)
            match = next(t for t in r.matches.split() if t not in controls)
            policy, target = rule, scope
            if choices is not None:
                policy, target = choices.get(r.signal.to_period("Q"), ("fixed", "recovery"))
            used = policy if r.recovery or target == "all" else "fixed"
            i, j, at_open, reason, n = self.plan(r.accession, used, delay, lag)
            active[r.ticker] = (j, slot)
            controls[match] = j
            delta, costs = self.path(r.ticker, i, j, mult, at_open, slot)
            spy = self.path("SPY", i, j, mult, at_open, slot)[0].sum()
            matched = self.path(match, i, j, mult, at_open, slot)[0].sum()
            trades.append(
                dict(
                    accession=r.accession,
                    filed=r.filed,
                    signal=r.signal,
                    ticker=r.ticker,
                    recovery=r.recovery,
                    start=i,
                    end=j,
                    entry=self.days[i],
                    exit=self.days[j],
                    decision=self.days[i + n - 1] if n else pd.NaT,
                    fill="open" if at_open else "close",
                    policy=used,
                    reason=reason,
                    slot=slot,
                    match=match,
                    delta=delta,
                    net=delta.sum(),
                    matched=matched,
                    spy=spy,
                    costs=costs,
                )
            )
        return trades

    def paired(self, baseline, scope, rule, case, choices=None):
        mult, delay, lag = CASES[case]
        for t in baseline:
            policy, target = rule, scope
            if choices is not None:
                policy, target = choices.get(t["signal"].to_period("Q"), ("fixed", "recovery"))
            used = policy if t["recovery"] or target == "all" else "fixed"
            i, j, at_open, reason, _ = self.plan(t["accession"], used, delay, lag)
            net = self.path(t["ticker"], i, j, mult, at_open, t["slot"])[0].sum()
            yield dict(
                accession=t["accession"],
                filed=t["filed"],
                ticker=t["ticker"],
                entry=t["entry"],
                slot=t["slot"],
                baseline_exit=t["exit"],
                exit=self.days[j],
                fill="open" if at_open else "close",
                reason=reason,
                baseline_net=t["net"],
                net=net,
                change=net - t["net"],
                changed=j != t["end"] or at_open,
            )


def validate(rows, saved, portfolio):
    frozen = saved[(saved.rule == portfolio) & (saved.case == "base")]
    actual = pd.DataFrame(rows)
    for k in ("accession", "slot", "match", "entry", "exit"):
        assert list(actual[k]) == list(frozen[k]), k
    for k in ("net", "matched", "spy", "costs"):
        np.testing.assert_allclose(actual[k], frozen[k], rtol=0, atol=1e-8)


def select(history, portfolio):
    choices = {}
    diagnostics = []
    for q in pd.period_range("2026Q1", "2026Q3", freq="Q"):
        scores = {
            key: sum(t["net"] for t in trades if t["exit"] < q.start_time)
            for key, trades in history.items()
            if key[0] in (*ADAPTIVE, "fixed")
        }
        best = max(scores, key=scores.get)
        choices[q] = best
        for key, score in scores.items():
            diagnostics.append(
                dict(
                    portfolio=portfolio,
                    quarter=str(q),
                    rule=key[0],
                    scope=key[1],
                    net=score,
                    selected=key == best,
                )
            )
    return choices, diagnostics


def evaluate(engine, saved):
    summaries = []
    ledger = []
    exits = []
    decisions = []
    for portfolio in PORTFOLIOS:
        for case in CASES:
            history = {}
            variants = [
                (rule, scope)
                for scope in SCOPES
                for rule in RULES
                if scope == "recovery" or (portfolio == "tilt" and rule != "fixed")
            ]
            variants.extend((r, "recovery") for r in FOLLOWUP)
            for rule, scope in [*variants, ("quarterly", "auto")]:
                choices = None
                if rule == "quarterly":
                    # Freeze base-case choices even when stressing executions.
                    if case == "base":
                        walk, info = select(history, portfolio)
                        decisions.extend(info)
                    choices = walk
                meta = dict(portfolio=portfolio, scope=scope, rule=rule, case=case)
                trades = engine.execute(portfolio, scope, rule, case, choices)
                history[rule, scope] = trades
                if rule == "fixed":
                    baseline = trades
                    if case == "base":
                        validate(trades, saved, portfolio)
                pairs = list(engine.paired(baseline, scope, rule, case, choices))
                ledger.extend(
                    {**meta, **{k: v for k, v in t.items() if k != "delta"}} for t in trades
                )
                exits.extend({**meta, **t} for t in pairs)
                for period in prev.PERIODS:
                    if rule == "quarterly" and period != "2026":
                        continue
                    a, b = map(pd.Timestamp, prev.PERIODS[period])
                    details = prior.compare(trades, baseline, engine.days, period)
                    cohort = [p for p in pairs if a <= p["filed"] <= b]
                    timing = sum(p["change"] for p in cohort)
                    hold = [t["end"] - t["start"] + 1 for t in trades if a <= t["filed"] <= b]
                    summaries.append(
                        dict(
                            **meta,
                            **details,
                            timing=timing,
                            reallocation=details["gain"] - timing,
                            changed=sum(p["changed"] for p in cohort),
                            helped=sum(p["change"] > 1e-8 for p in cohort),
                            average_sessions=np.mean(hold),
                            ex_top_exit=timing - max([0] + [p["change"] for p in cohort]),
                        )
                    )
    return tuple(map(pd.DataFrame, (summaries, ledger, exits, decisions)))


def run():
    assert prev.CAPITAL_USD == 10000
    for name, digest in HASHES.items():
        if hashlib.sha256((prior.OUT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Check cycle 011 {name}")
    data = pd.read_csv(prior.OUT / "signals.csv", parse_dates=["filed", "signal"])
    saved = pd.read_csv(prior.OUT / "trades.csv", parse_dates=["entry", "exit"])
    px, opens, _, _ = old.load("2026-12-11")
    tables = evaluate(Replay(px, opens, data), saved)
    OUT.mkdir(exist_ok=True)
    for name, frame in zip(["summary", "trades", "paired", "selection"], tables, strict=True):
        frame.to_csv(OUT / (name + ".csv"), index=False)
    report = tables[0]
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    paired = tables[2].query("changed").copy()
    paired["filed"] = paired.filed.dt.strftime("%Y-%m-%d")
    for field in ("entry", "exit", "baseline_exit"):
        paired[field] = paired[field].dt.strftime("%Y-%m-%d")
    page = template.replace("__RESULTS__", report.to_json(orient="records"))
    page = page.replace("__PAIRS__", paired.to_json(orient="records").replace("</", "<\\/"))
    (OUT / "report.html").write_text(page, encoding="utf-8")
    base = report[report.case == "base"]
    keys = ["portfolio", "scope", "rule"]
    print(
        base.pivot(index=keys, columns="period", values="net")
        .join(
            base[base.period == "all"].set_index(keys)[
                ["trades", "drawdown", "timing", "reallocation", "gain_ex_best_month"]
            ]
        )
        .round(2)
        .to_string()
    )
    print(tables[-1].query("selected").to_string(index=False))
    return tables


if __name__ == "__main__":
    run()
