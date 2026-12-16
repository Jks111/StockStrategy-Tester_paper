"""Cycle 011. Offline chronological replay of public insider purchases."""

import hashlib
import json
import zipfile
from pathlib import Path

import insider_combinations_009 as prev
import insider_context_010 as context
import insider_recovery_008 as old
import insider_short_011 as source
import numpy as np
import pandas as pd

OUT = source.OUT
SHORT_SHA = "caf61eda9c0a1d033bd98500842125bcc004ee1ae275cd48acc250c95d5e81da"
CASES = {"base": (1, 0), "double": (2, 0), "delay": (1, 1)}
JOINT = ("reserve", "priority", "tilt", "extend", "persistent_extend")
SOLO = (
    "weak",
    "recovery",
    "severe",
    "officer",
    "strict",
    "volume",
    "short",
    "five",
    "twenty",
    "persistent_hold",
)
RULES = ("original", *SOLO, *JOINT)


def ownership(signals):
    # The role belongs to this buyer, not a trailing cluster of reports.
    roles = {}
    for q in old.HASHES:
        with zipfile.ZipFile(old.archive(q, False)) as z:
            owners = old.read_table(z, "REPORTINGOWNER", "RPTOWNER_RELATIONSHIP")
        for r in owners[owners.ACCESSION_NUMBER.isin(signals.accession)].itertuples():
            assert r.ACCESSION_NUMBER not in roles
            roles[r.ACCESSION_NUMBER] = r.RPTOWNER_RELATIONSHIP
    return roles


def safeguards(equity, cash, ratio, notice):
    return equity > 0 and (cash > 0 or ratio >= 1) and not notice


def financial_check(r, cache):
    facts = cache[r.ISSUERCIK, "facts"]
    known = context.public_reports(cache[r.ISSUERCIK, "submissions"], r.signal)
    notice = any(
        x["form"] == "8-K"
        and context.gap(str(r.signal.date()), x["filingDate"]) <= 365
        and ({"1.03", "4.02"} & set(x["items"].replace(" ", "").split(",")))
        for x in known
    )
    equity = cash = ratio = np.nan
    if pd.notna(r.financial_id):
        report = next(x for x in known if x["accessionNumber"] == r.financial_id)
        equity, assets, liabilities, current, due = [
            context.balance(facts, report, tag)
            for tag in (
                "StockholdersEquity",
                "Assets",
                "Liabilities",
                "AssetsCurrent",
                "LiabilitiesCurrent",
            )
        ]
        if not np.isfinite(equity):
            equity = assets - liabilities
        if due > 0:
            ratio = current / due
        cash = context.flows(facts, report, context.FLOW["cash"], True)[0]
    return dict(
        equity=equity,
        operating_cash=cash,
        current_ratio=ratio,
        notice=notice,
        solvent_screen=safeguards(equity, cash, ratio, notice),
    )


def short_data():
    raw = (OUT / "short.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHORT_SHA:
        raise ValueError("Check FINRA snapshot")
    data = pd.DataFrame(json.loads(raw))
    data["settlementDate"] = pd.to_datetime(data.settlementDate)
    assert not data.duplicated(["symbolCode", "settlementDate"]).any()
    return data.sort_values("settlementDate")


def lagged_short(data, ticker, days, k):
    # Ten complete exchange sessions after settlement, plus a session for release.
    rows = data[
        (data.symbolCode == ticker)
        & (data.settlementDate <= days[k - 11])
        & (data.settlementDate >= days[k - 30])
        & data.revisionFlag.isna()
    ]
    if rows.empty:
        return dict(settlement=pd.NaT, days_to_cover=np.nan)
    last = rows.iloc[-1]
    return dict(settlement=last.settlementDate, days_to_cover=float(last.daysToCoverQuantity))


def selloff(price, dollars, k):
    history = price.iloc[k - 39 : k + 1]
    flow = dollars.iloc[k - 39 : k + 1]
    multiple = flow / flow.shift().rolling(20).median()
    peak = multiple.where(history.diff() < 0).tail(20).max()
    return history.iloc[-1] / history.iloc[-21] - 1, peak


def enrich(px, dollars):
    signals = source.load()
    cache = context.load_cache()
    roles = ownership(signals)
    short = short_data()
    fields = []
    for r in signals.itertuples():
        k = px.index.get_loc(r.signal)
        assert r.filed < r.signal
        ret, volume = selloff(px[r.ticker], dollars[r.ticker], k)
        fields.append(
            dict(
                **financial_check(r, cache),
                **lagged_short(short, r.ticker, px.index, k),
                role=roles[r.accession],
                return20=ret,
                down_volume=volume,
            )
        )
    d = signals.join(pd.DataFrame(fields))
    d["recovery"] = d.weak & d.solvent_screen
    d["officer"] = d.role.str.contains("Officer", case=False)
    d["severe"] = (d.return20 <= -0.10) | (d.relative20 <= -0.10)
    d["strict"] = d.officer & d.severe
    d["volume"] = d.down_volume >= 2
    d["short"] = d.days_to_cover >= 3
    return d


def pool(data, rule):
    if rule == "weak":
        return data[data.weak]
    if rule in SOLO:
        mask = data.recovery
        if rule in ("severe", "officer", "strict", "volume", "short"):
            mask = mask & data[rule]
        return data[mask]
    return data


def hold(rule, r):
    if rule == "five":
        return 5
    if rule == "twenty" or (rule == "extend" and r.recovery):
        return 20
    if rule in ("persistent_hold", "persistent_extend") and r.recovery and r.persistent:
        return 20
    return 10


def allocate(data, rule, days, delay=0, policies=None):
    eligible = pool(data, rule).copy()
    eligible["policy"] = (
        eligible.signal.dt.to_period("Q").map(policies).fillna("original") if policies else rule
    )
    eligible["priority"] = eligible.policy.isin(JOINT) & eligible.recovery
    keys = ["signal", "priority", "value", "ticker"]
    order = eligible.sort_values(keys, ascending=[True, False, False, True])
    active = {}
    controls = {}
    trades = []
    for r in order.itertuples(index=False):
        i = days.get_loc(r.signal) + 1 + delay
        active, controls, room = context.entry_capacity(active, controls, r.ticker, i)
        if not room:
            continue
        if r.policy == "reserve" and not r.recovery and sum(not v[2] for v in active.values()) >= 2:
            continue
        slot = min(room, 450 if r.policy == "tilt" and r.recovery else 300)
        j = i + hold(r.policy, r) - 1
        match = next(t for t in r.matches.split() if t not in controls)
        active[r.ticker] = (j, slot, r.recovery)
        controls[match] = j
        trades.append(
            dict(
                rule=rule,
                policy=r.policy,
                ticker=r.ticker,
                accession=r.accession,
                filed=r.filed,
                signal=r.signal,
                entry=days[i],
                exit=days[j],
                start=i,
                end=j,
                slot=slot,
                match=match,
                recovery=r.recovery,
                persistent=r.persistent,
            )
        )
    return trades


def replay(px, opens, data, rule, mult, delay, policies=None):
    trades = allocate(data, rule, px.index, delay, policies)
    for t in trades:
        i, j, slot = t["start"], t["end"], t["slot"]
        for field, symbol in (("net", t["ticker"]), ("matched", t["match"]), ("spy", "SPY")):
            delta = prev.path(px, opens, symbol, i, j, mult, False, slot)
            t[field] = delta.sum()
            if field == "net":
                t["delta"] = delta
        t["costs"] = slot * (px[t["ticker"]].iat[j] / opens[t["ticker"]].iat[i] - 1) - t["net"]
    return trades


def compare(trades, original, days, period):
    a, b = map(pd.Timestamp, prev.PERIODS[period])

    def monthly(rows):
        totals = pd.Series(0.0, index=pd.period_range(a, b, freq="M"))
        for t in rows:
            if a <= t["filed"] <= b:
                totals[t["filed"].to_period("M")] += t["net"]
        return totals

    values = monthly(trades)
    diff = values - monthly(original)
    # Omit each filing month in turn without recycling its capital.
    return dict(
        **prev.summarize(trades, days, period),
        without_best_month=values.sum() - values.max(),
        gain=diff.sum(),
        gain_ex_best_month=diff.sum() - diff.max(),
        months_ahead=(diff > 1e-8).sum(),
        months_behind=(diff < -1e-8).sum(),
    )


def paired_exits(px, opens, trades):
    rows = []
    for t in trades:
        i = t["start"]
        values = {
            f"net{n}": prev.path(px, opens, t["ticker"], i, i + n - 1, 1, False).sum()
            for n in (5, 10, 20)
        }
        rows.append(
            dict(
                ticker=t["ticker"],
                filed=t["filed"],
                entry=t["entry"],
                persistent=t["persistent"],
                **values,
                extra=values["net20"] - values["net10"],
            )
        )
    return pd.DataFrame(rows)


def placebo(px, opens, data, expected):
    order = data.sort_values(
        ["signal", "value", "ticker"], ascending=[True, False, True]
    ).reset_index(drop=True)
    groups = list(order.groupby(order.filed.dt.to_period("Q")).indices.values())
    labels = order.recovery.to_numpy()
    starts = [px.index.get_loc(day) + 1 for day in order.signal]
    opportunities = []
    for row, i in zip(order.itertuples(), starts, strict=True):
        pnl = prev.path(px, opens, row.ticker, i, i + 9, 1, False).sum()
        opportunities.append((i, row.ticker, float(pnl) + 0.02))

    def score(flags):
        # The $0.02 round trip fee is fixed, other costs scale with size.
        active = {}
        total = 0.0
        for key in sorted(range(len(flags)), key=lambda k: (starts[k], not flags[k])):
            i, ticker, pnl = opportunities[key]
            active = {t: v for t, v in active.items() if v[0] >= i}
            room = 900 - sum(v[1] for v in active.values())
            if room < 150 or len(active) >= 3 or ticker in active:
                continue
            size = min(room, 450 if flags[key] else 300)
            active[ticker] = (i + 9, size)
            total += pnl * size / 300 - 0.02
        return total

    actual = score(labels)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-8)
    rng = np.random.default_rng(11011)
    totals = []
    for _ in range(5000):
        random_flags = labels.copy()
        for g in groups:
            random_flags[g] = rng.permutation(labels[g])
        totals.append(score(random_flags))
    pd.DataFrame({"net": totals}).to_csv(OUT / "placebo.csv", index=False)
    return dict(
        observed=actual,
        draws=len(totals),
        median=float(np.median(totals)),
        at_least_observed=sum(x >= actual - 1e-8 for x in totals),
    )


def walk_forward(px, opens, data, ledger):
    choices = {}
    diagnostics = []
    for quarter in pd.period_range("2026Q1", "2026Q3", freq="Q"):
        history = ledger[
            (ledger.case == "base")
            & (ledger.exit < quarter.start_time)
            & ledger.rule.isin(("original", *JOINT))
        ]
        totals = history.groupby("rule").net.sum()
        choices[quarter] = totals.idxmax()
        diagnostics.append(
            dict(quarter=str(quarter), selected=choices[quarter], **totals.to_dict())
        )
    pd.DataFrame(diagnostics).to_csv(OUT / "selection.csv", index=False)
    executed = replay(px, opens, data, "quarterly", 1, 0, choices)
    pd.DataFrame([{k: v for k, v in x.items() if k != "delta"} for x in executed]).to_csv(
        OUT / "quarterly.csv", index=False
    )
    return prev.summarize(executed, px.index, "2026")


def attribution(ledger):
    def subset(rule):
        return ledger[(ledger.rule == rule) & (ledger.case == "base")][
            ["accession", "ticker", "filed", "slot", "net", "matched"]
        ]

    diff = (
        subset("original")
        .merge(
            subset("tilt"),
            on=["accession", "ticker", "filed"],
            how="outer",
            suffixes=("_original", "_tilt"),
        )
        .fillna(0)
    )
    diff["gain"] = diff.net_tilt - diff.net_original
    diff["matched_gain"] = diff.matched_tilt - diff.matched_original
    diff.sort_values("filed").to_csv(OUT / "changes.csv", index=False)


def run():
    assert prev.CAPITAL_USD == 10000 and old.SLOT * old.CAPACITY == 900
    prev.setup(False)
    px, opens, dollars, _ = old.load("2026-12-11")
    data = enrich(px, dollars)
    data.to_csv(OUT / "signals.csv", index=False)
    print(data[data.weak].groupby(data.filed.dt.year)[["weak", "solvent_screen", "notice"]].sum())
    tables = []
    results = []
    for case, (mult, delay) in CASES.items():
        for rule in RULES:
            trades = replay(px, opens, data, rule, mult, delay)
            if rule == "original":
                original = trades
                if case == "base":
                    prev.baseline_check(trades)
            if rule == "recovery" and case == "base":
                paired_exits(px, opens, trades).to_csv(OUT / "paired_exits.csv", index=False)
            for period in prev.PERIODS:
                results.append(
                    dict(rule=rule, case=case, **compare(trades, original, px.index, period))
                )
            tables.extend(
                dict(case=case, **{k: v for k, v in t.items() if k != "delta"}) for t in trades
            )
    report = pd.DataFrame(results)
    ledger = pd.DataFrame(tables)
    report.to_csv(OUT / "summary.csv", index=False)
    ledger.to_csv(OUT / "trades.csv", index=False)
    base = report[report.case == "base"]
    print(
        base.pivot(index="rule", columns="period", values="net")
        .join(
            base[base.period == "all"].set_index("rule")[
                ["trades", "drawdown", "matched", "gain_ex_best_month"]
            ]
        )
        .round(2)
        .to_string()
    )
    attribution(ledger)
    stats = dict(
        placebo=placebo(px, opens, data, base.query("rule=='tilt' and period=='all'").net.item()),
        quarterly=walk_forward(px, opens, data, ledger),
    )
    print(stats)
    (OUT / "diagnostics.json").write_text(json.dumps(stats, default=lambda x: x.item(), indent=2))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    page = template.replace("__SUMMARY__", report.to_json(orient="records")).replace(
        "__LEDGER__",
        ledger[
            [
                "case",
                "rule",
                "filed",
                "ticker",
                "entry",
                "exit",
                "slot",
                "recovery",
                "net",
                "matched",
                "spy",
            ]
        ]
        .to_json(orient="records", date_format="iso")
        .replace("</", "<\\/"),
    )
    (OUT / "report.html").write_text(page, encoding="utf-8")
    return report, ledger


if __name__ == "__main__":
    run()
