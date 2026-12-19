"""Cycle 017. All subsets of four Quiet Continuation changes. Offline only."""

import hashlib
import itertools
import json

import allocation_014 as ref
import conditional_allocation_015 as prior
import independent_016 as original
import numpy as np
import pandas as pd

OUT = ref.OUT.parent / "ql-cycle-017"
SUMMARY = "5a0242d08d6fbd1ada0564fcee086581924b0f42a43ca98b22e7ee54980bc8d7"
CANDIDATES = "29a3406b6217e5af2ee6d4ce34b5b947be9c6950c4427a5b7f3e21971aae8735"
FLAGS = "EMCL"
# Follow-up checks for passive orders. These never enter the original selection screen.
FILL_CHECKS = ("lag1", "through", "through_double", "through_lag1")
RULES = ["fixed", "quiet"] + [
    "".join(v) for n in range(1, 5) for v in itertools.combinations(FLAGS, n)
]


def patient(bars, bp, earliest=16, case="base"):
    if 0 not in bars:
        return None
    opening = bars[0]["o"]
    cap = np.floor(opening * 101 + 1e-8) / 100
    for i in range(earliest, 20):
        if "c" not in bars.get(i - 1, {}):
            continue
        close = bars[i - 1]["c"]
        if not 0.99 * opening <= close * (1 + bp) <= cap:
            continue
        limit = min(cap, np.floor(close * 0.999 * 100 + 1e-8) / 100)
        field = "l" if case.startswith("through") else "o"
        for k in range(i + int(case.endswith("lag1")), 20):
            if k in bars and bars[k][field] * (1 + bp) <= limit:
                return k, limit / opening
        break
    return None


def market_filter(spy):
    """Call only with the trailing completed closes, including 61 for sixty returns."""
    change = spy.pct_change().dropna()
    return bool(
        spy.iloc[-1] > spy.iloc[-20:].mean()
        and change.iloc[-10:].std() <= 1.25 * change.iloc[-60:].std()
    )


def load():
    m = ref.Inputs()
    # Read the frozen signal ranks, then revalidate the exact SIP universe and prices.
    c = pd.read_csv(ref.weekly.check(original.OUT / "candidates.csv", CANDIDATES))
    assert (c["asof"] < c.entry).all()
    index = {day: i for i, day in enumerate(m.dates)}
    m.ranks = {}
    m.week_end = {}
    for start, last in m.ends.items():
        for i in range(start + 1, last):
            m.ranks[i] = {rule: [] for rule in original.RULES[1:]}
            m.week_end[i] = last
    for row in c.itertuples():
        i = index[row.entry]
        assert row.asof == m.dates[i - 1] and row.rank == len(m.ranks[i][row.rule]) + 1
        m.ranks[i][row.rule].append(row.ticker)
    original.tape(m, False)
    m.cache()
    px, _, _, _ = ref.weekly.load(ref.END)
    m.market = {}
    for i in m.ranks:
        k = px.index.get_loc(m.days[i])
        m.market[i] = market_filter(px.SPY.iloc[k - 61 : k])
        if i in m.regime:
            assert m.market[i] == all(m.regime[i])
    return m


class Replay(original.Portfolio):
    def __init__(self, m, code, case):
        self.fill_case = case
        super().__init__(
            m,
            "fixed" if code == "fixed" else "quiet",
            "double" if case == "through_double" else case,
        )
        self.flags = set(code) & set(FLAGS)
        self.decisions = []

    def entry_fill(self, bars):
        if "L" in self.flags:
            return patient(bars, self.bp, 19 if self.case == "later" else 16, self.fill_case)
        return super().entry_fill(bars)

    def excess(self, t):
        """Mark through last close. Match the return of SPY bought at the same clock minute."""
        m = self.m
        day = m.dates[t.start]
        if t.arm in ref.WEEKLY:
            ratio = m.spy[day, t.minute] / m.spy[day, 0]
        else:
            series = m.minute[t.start, "SPY"]
            ratio = series[t.minute]["o"] / series[0]["o"]
        spy_buy = ratio * m.opens["SPY"][t.start] * (1 + self.bp)
        return m.closes[t.ticker][self.i - 1] / t.buy - m.closes["SPY"][self.i - 1] / spy_buy

    def allocate(self):
        i = self.i
        if self.rule == "fixed" or i not in self.m.ranks:
            return
        extended = 0
        # The penultimate day can extend a winner to the final close, never further.
        if "E" in self.flags:
            for t in self.live:
                if (
                    t.arm == "rotation"
                    and t.end == i
                    and t.start == i - 1
                    and i < self.m.week_end[i]
                    and self.m.closes[t.ticker][i - 1] > t.buy
                    and self.excess(t) > 0
                ):
                    t.end = i + 1
                    extended += 1
        weekly = [t for t in self.live if t.arm in ref.WEEKLY]
        used = sum(t.amount for t in weekly)
        spread = sum(t.amount * self.excess(t) for t in weekly) / used if used else 0.0
        market = self.m.market[i]
        allow = ("M" not in self.flags or market) and (
            "C" not in self.flags or not used or spread < 0
        )
        self.decisions.append(
            dict(
                day=self.m.dates[i],
                market=market,
                weekly=used,
                weekly_excess=spread,
                extended=extended,
                allowed=allow,
            )
        )
        if allow:
            super().allocate()


def screen(summary):
    lookup = summary.set_index(["rule", "case", "period"]).to_dict("index")
    rows = []
    for rule in RULES[2:]:

        def check(period, stress):
            r = lookup[rule, "base", period]
            fixed = lookup["fixed", "base", period]
            quiet = lookup["quiet", "base", period]
            ordinary = (
                r["net"] > max(fixed["net"], quiet["net"])
                and r["drawdown"] <= 1.10 * fixed["drawdown"]
                and r["entry_dates"] >= 20
                and r["utilization"] > fixed["utilization"]
            )
            return ordinary and (
                not stress
                or (
                    r["extra"] > r["matched"]
                    and r["no_best"] > 0
                    and lookup[rule, "double", period]["delta"] > 0
                )
            )

        rows.append(
            dict(
                rule=rule,
                train=check("2025", True),
                gain_2025=lookup[rule, "base", "2025"]["delta"],
                passed=check("2025", False) and check("2026", False) and check("all", True),
            )
        )
    frame = pd.DataFrame(rows)
    train = frame[frame.train].sort_values("gain_2025", ascending=False, kind="stable")
    frame["walk_forward"] = frame.index.isin(train.index[:1])
    return frame


def audit_screen(paths):
    """Common four-week resamples for all alternatives, including the unmodified rule."""
    weeks = pd.DataFrame(paths)
    effects = weeks.drop(columns="fixed").sub(weeks.fixed, axis=0)
    n = len(weeks)
    rng = np.random.default_rng(17017)
    idx = (rng.integers(0, n, (5000, (n + 3) // 4, 1)) + np.arange(4)) % n
    draws = effects.to_numpy()[idx.reshape(5000, -1)[:, :n]].sum(axis=1)
    centered = draws - effects.sum().to_numpy()
    low, high = np.quantile(draws, [0.025, 0.975], axis=0)
    return pd.DataFrame(
        dict(
            rule=effects.columns,
            low95=low,
            high95=high,
            simultaneous_low=effects.sum().to_numpy() - np.quantile(centered.max(axis=1), 0.95),
        )
    )


def evaluate(m):
    OUT.mkdir(parents=True, exist_ok=True)
    old = pd.read_csv(ref.weekly.check(original.OUT / "summary.csv", SUMMARY)).set_index(
        ["rule", "case", "period"]
    )
    rows = []
    frames = {key: [] for key in ("daily", "trades", "picks", "decisions")}
    paths = {}
    for case in (*original.CASES, *FILL_CHECKS):
        for rule in RULES:
            run = Replay(m, rule, case)
            daily, trades = run.run()
            trades["matched"] = list(original.matched(m, run, trades))
            tag = dict(rule=rule, case=case)
            weekly = prior.week_profit(daily)
            if rule == "fixed":
                benchmark = weekly
            if case == "base":
                paths[rule] = weekly
            frames["daily"].append(daily.reset_index().assign(**tag))
            frames["trades"].append(trades.assign(**tag))
            if run.orders:
                frames["picks"].append(pd.DataFrame(run.orders).assign(**tag))
            if run.decisions:
                frames["decisions"].append(pd.DataFrame(run.decisions).assign(**tag))
            extra = trades[trades.arm == "independent"]
            for period, (start, end) in ref.PERIODS.items():
                values = ref.metrics(daily, trades, start, end)
                if period in ("2025", "2026", "all"):
                    values.update(prior.compare(weekly, benchmark, period))
                buys = extra[extra.entry.between(start, end)]
                closed = extra[extra.exit.between(start, end)]
                values.update(
                    extra=closed.net.sum(),
                    extra_cost=closed.cost.sum(),
                    entry_dates=buys.entry.nunique(),
                    extra_entries=len(buys),
                    symbols=buys.ticker.nunique(),
                )
                if rule in ("fixed", "quiet"):
                    control = "base" if run.case in FILL_CHECKS else run.case
                    stored = old.loc[rule, control, period]
                    np.testing.assert_allclose(
                        [stored[k] for k in values], list(values.values()), rtol=0, atol=1e-6
                    )
                rows.append(dict(**tag, period=period, **values))
        print(case, "complete", flush=True)
    results = pd.DataFrame(rows)
    frames["summary"] = [results]
    frames["screen"] = [screen(results)]
    frames["intervals"] = [audit_screen(paths)]
    manifest = dict(iex=m.digest, sip=m.minute_digest, summary016=SUMMARY, candidates016=CANDIDATES)
    for name, pieces in frames.items():
        path = OUT / (name + ".csv")
        pd.concat(pieces, ignore_index=True).to_csv(
            path, index=False, float_format="%.8f", lineterminator="\n"
        )
        manifest[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf8")
    print(frames["screen"][0].to_string(index=False))


if __name__ == "__main__":
    evaluate(load())
