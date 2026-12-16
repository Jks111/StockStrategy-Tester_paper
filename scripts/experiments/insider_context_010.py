"""Offline test of financial and sector context for the original Form 4 pullbacks."""

import gzip
import hashlib
import json
import zipfile
from datetime import date
from pathlib import Path

import insider_combinations_009 as prev
import insider_recovery_008 as old
import numpy as np
import pandas as pd
from insider_facts_010 import CACHE, OUT, PREV, SOURCE, issuers

MANIFEST = "4498a6420ad0df8f2d5d9f4b7e8f720f27a5ce759a78c0d8a3b92275c2f4f243"
FLOW = {
    "sales": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "SalesRevenueNet",
        "Revenues",
        "RevenueFromContractWithCustomerIncludingAssessedTax",
    ),
    "income": ("OperatingIncomeLoss",),
    "eps": ("EarningsPerShareDiluted",),
    "cash": ("NetCashProvidedByUsedInOperatingActivities",),
}
DEBT = ("LongTermDebtNoncurrent", "LongTermDebtAndFinanceLeaseObligationsNoncurrent")
FACTORS = ("sales", "margin", "eps", "cash", "debt")


def load_cache():
    issuers()
    raw = (OUT / "manifest.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != MANIFEST:
        raise ValueError("Check SEC snapshot version")
    extra = (OUT / "early_manifest.json").read_bytes()
    if (
        hashlib.sha256(extra).hexdigest()
        != "f8ea9260b71c754b30f569b8c662b6a3414ae315f13c1b8e2a5f86b1fc86544d"
    ):
        raise ValueError("Check early cohort")
    records = {}
    for name, digest in (json.loads(raw) | json.loads(extra)).items():
        content = (CACHE / name).read_bytes()
        if hashlib.sha256(content).hexdigest() != digest:
            raise ValueError(name)
        cik, kind = name.split(".")[0].split("-")
        records[int(cik), kind] = json.loads(gzip.decompress(content))
    return records


def gap(a, b):
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def valid_rows(facts, tag, report):
    return [
        v
        for v in facts.get(tag, [])
        if v["accn"] == report["accessionNumber"]
        and v["filed"] == report["filingDate"]
        and v["form"] == report["form"]
    ]


def flows(facts, report, tags, ytd=False):
    """Match the two comparative periods inside a single as-filed document."""
    end = report["reportDate"]
    for tag in tags:
        rows = [v for v in valid_rows(facts, tag, report) if "start" in v]
        current = [v for v in rows if v["end"] == end]
        for r in sorted(current, key=lambda x: x["start"]):
            days = gap(end, r["start"]) + 1
            if report["form"] == "10-K":
                if not 330 <= days <= 400:
                    continue
            elif not 75 <= days <= (290 if ytd else 110):
                continue
            comparison = [
                v
                for v in rows
                if 350 <= gap(end, v["end"]) <= 380
                and 350 <= gap(r["start"], v["start"]) <= 380
                and abs(gap(v["end"], v["start"]) + 1 - days) <= 10
            ]
            if comparison:
                return r["val"], comparison[0]["val"], tag, days
    return np.nan, np.nan, "", 0


def balance(facts, report, tag):
    values = {
        r["val"]
        for r in valid_rows(facts, tag, report)
        if r["end"] == report["reportDate"] and "start" not in r
    }
    return values.pop() if len(values) == 1 else np.nan


def score_report(facts, report, reports):
    values = {k: flows(facts, report, tags, k == "cash") for k, tags in FLOW.items()}
    sales, old_sales, _, _ = values["sales"]
    income, old_income, _, _ = values["income"]
    changes = {k: values[k][0] - values[k][1] for k in ("eps", "cash")}
    changes["sales"] = sales / old_sales - 1 if old_sales > 0 else np.nan
    changes["margin"] = (
        income / sales - old_income / old_sales if sales > 0 and old_sales > 0 else np.nan
    )
    changes["debt"] = np.nan
    prior = next(
        (
            x
            for x in reports
            if x["form"] == report["form"]
            and x["filingDate"] < report["filingDate"]
            and 350 <= gap(report["reportDate"], x["reportDate"]) <= 380
        ),
        None,
    )
    if prior:
        assets, old_assets = [balance(facts, r, "Assets") for r in (report, prior)]
        if assets > 0 and old_assets > 0:
            for tag in DEBT:
                current, previous = [balance(facts, r, tag) for r in (report, prior)]
                if np.isfinite(current) and np.isfinite(previous):
                    changes["debt"] = current / assets - previous / old_assets
                    break
    flags = {
        k: (int(v >= 0.02) if k == "debt" else int(v <= -0.01) if k == "margin" else int(v < 0))
        if np.isfinite(v)
        else np.nan
        for k, v in changes.items()
    }
    available = sum(np.isfinite(v) for v in flags.values())
    red = int(np.nansum(list(flags.values())))
    return dict(
        financial_filed=report["filingDate"],
        financial_id=report["accessionNumber"],
        period_end=report["reportDate"],
        form=report["form"],
        available=available,
        red=red,
        healthy=available >= 4 and available - red >= 3,
        weak=available >= 4 and red >= 3,
        debt_comparator=prior["accessionNumber"] if prior else "",
        **{f"flag_{k}": v for k, v in flags.items()},
        **{f"change_{k}": v for k, v in changes.items()},
        **{f"{k}_period_days": v[3] for k, v in values.items()},
        **{f"{k}_tag": v[2] for k, v in values.items()},
    )


def public_reports(submissions, signal):
    # The entire filing date must be in the past, even for morning announcements.
    cutoff = signal.strftime("%Y-%m-%d")
    return [
        r
        for r in submissions
        if r["filingDate"] < cutoff
        and r["acceptanceDateTime"]
        and pd.Timestamp(r["acceptanceDateTime"]).tz_convert("America/New_York").date()
        < signal.date()
    ]


def financials(facts, known, signal):
    reports = sorted(
        (r for r in known if r["form"] in ("10-K", "10-Q") and r["reportDate"]),
        key=lambda r: (r["reportDate"], r["filingDate"]),
        reverse=True,
    )
    if not reports or gap(str(signal.date()), reports[0]["reportDate"]) > 190:
        return dict(
            available=0,
            red=0,
            healthy=False,
            weak=False,
            persistent=False,
            **{f"flag_{k}": np.nan for k in FACTORS},
        )
    result = score_report(facts, reports[0], reports)
    if len(reports) > 1 and 65 <= gap(reports[0]["reportDate"], reports[1]["reportDate"]) <= 115:
        prior = score_report(facts, reports[1], reports)
        result.update(
            previous_id=prior["financial_id"],
            previous_red=prior["red"],
            previous_available=prior["available"],
            persistent=result["weak"] and prior["weak"],
        )
    else:
        result["persistent"] = False
    return result


def reaction(px, signal, ticker, known):
    days = px.index
    i = days.get_loc(signal)
    releases = [r for r in known if r["form"] == "8-K" and "2.02" in r["items"].split(",")]
    if releases:
        latest = max(releases, key=lambda r: r["filingDate"])
        first = days.searchsorted(latest["filingDate"])
        last = days.searchsorted(latest["filingDate"], side="right")
        if 0 < first and i - 19 <= last <= i:
            rel = (
                px[ticker].iat[last] / px[ticker].iat[first - 1]
                - px.SPY.iat[last] / px.SPY.iat[first - 1]
            )
            return dict(
                results_id=latest["accessionNumber"],
                results_date=latest["filingDate"],
                reaction=rel,
                drop=rel <= -0.03,
            )
    return dict(results_id="", results_date="", reaction=np.nan, drop=False)


def executives(events, days):
    officers = set()
    for path in [PREV / "2024q4_form345.zip", *(old.archive(q, False) for q in old.HASHES)]:
        with zipfile.ZipFile(path) as z:
            own = old.read_table(z, "REPORTINGOWNER", "RPTOWNER_RELATIONSHIP")
        officers.update(
            own[own.RPTOWNER_RELATIONSHIP.str.contains("Officer", case=False)].ACCESSION_NUMBER
        )
    frame = events[events.accession.isin(officers)].copy()
    frame["observable"] = days.searchsorted(frame.filed, side="right")
    return {int(c): group for c, group in frame.groupby("ISSUERCIK")}


def enrich(data, px, records, officers):
    result = []
    for r in data.itertuples(index=False):
        known = public_reports(records[r.ISSUERCIK, "submissions"], r.signal)
        score = financials(records[r.ISSUERCIK, "facts"], known, r.signal)
        news = reaction(px, r.signal, r.ticker, known)
        # An early order is prepared overnight after the filing day.
        eligible = px.index.get_loc(r.signal) + int(getattr(r, "early", False))
        n = prev.buyers(officers[r.ISSUERCIK], eligible) if r.ISSUERCIK in officers else 0
        result.append(
            dict(
                **r._asdict(),
                **score,
                **news,
                officers=n,
                team=n >= 2,
                company_drop=bool(news["drop"] and r.clear),
            )
        )
    return pd.DataFrame(result)


def events():
    data = pd.read_csv(old.OUT / "purchases.csv", parse_dates=["filed"])
    warm = old.original_purchases(PREV / "2024q4_form345.zip")
    data = pd.concat([warm[warm.filed < "2025-01-01"], data], ignore_index=True)
    for col in ["RPTOWNERCIK", "ISSUERCIK"]:
        data[col] = data[col].astype(int)
    return data


def prepare():
    prev.setup(False)
    px, opens, dollars, members = old.load("2026-12-11")
    records = load_cache()
    candidates = pd.read_csv(SOURCE, parse_dates=["filed", "signal"]).query("source=='base'")
    filings = events()
    officers = executives(filings, px.index)
    enriched = enrich(candidates, px, records, officers)
    enriched.to_csv(OUT / "signals.csv", index=False)
    print(enriched.groupby("available").size())
    print(
        enriched.groupby(enriched.filed.dt.year)[
            ["weak", "persistent", "healthy", "team", "drop", "company_drop"]
        ].sum()
    )
    fast = faster(px, dollars, members, filings, enriched)
    fast = enrich(fast, px, records, officers)
    return px, opens, enriched, fast


def faster(px, dollars, members, filings, base):
    # Rebuild from purchase filings, without conditioning on a future
    # pullback still being there at the next close.
    days = px.index
    maps = {year: prev.sectors(year) for year in (2025, 2026)}
    rel = px.pct_change(20, fill_method=None)
    rel = rel.sub(rel.SPY, axis=0)
    rel3 = px.pct_change(3, fill_method=None)
    rel3 = rel3.sub(rel3.SPY, axis=0)
    vol = px.pct_change(fill_method=None).rolling(20).std()
    work = filings[filings.filed >= "2025-01-01"].copy()
    work["day"] = days.searchsorted(work.filed, side="right") - 1
    early = []
    for j, batch in work.groupby("day"):
        pool = None
        for r in batch.sort_values(["value", "accession"], ascending=[False, True]).itertuples():
            t = r.ticker
            if t not in px or not rel[t].iat[j] <= -0.03:
                continue
            if pool is None:
                pool = old.universe(px, dollars, members, j)
            if t not in pool:
                continue
            if r.ISSUERCIK not in maps[r.filed.year][0] and t != "EXE":
                continue
            sector, breadth, peer_list = prev.sector_group(r, px, members, maps, j)
            peers = peer_list.split()
            earlier = px.iloc[j - 5][peers] / px.iloc[j - 10][peers] - 1
            if earlier.isna().any() or breadth >= 0.5 or breadth >= (earlier < 0).mean():
                continue
            known = set(work[work.day.between(j - 19, j)].ticker)
            names = [s for s in pool if s not in known and s != t]
            distance = sum(
                ((f.iloc[j][names] - f.iloc[j][t]) / scale) ** 2
                for f, scale in [(rel, 0.05), (rel3, 0.02), (vol, 0.01)]
            )
            early.append(
                dict(
                    accession=r.accession,
                    ticker=t,
                    signal=days[j],
                    filed=r.filed,
                    value=r.value,
                    sector=sector,
                    breadth=breadth,
                    clear=True,
                    early=True,
                    ISSUERCIK=r.ISSUERCIK,
                    RPTOWNERCIK=r.RPTOWNERCIK,
                    relative20=rel[t].iat[j],
                    sector_names=peer_list,
                    matches=" ".join(distance.sort_values(kind="stable").index[:12]),
                )
            )
    fresh = pd.DataFrame(early)
    merged = pd.concat([base.assign(early=False)[fresh.columns], fresh], ignore_index=True)
    keep = []
    last = {}
    for r in merged.sort_values(
        ["signal", "filed", "value", "accession"], ascending=[True, True, False, True]
    ).itertuples():
        i = days.get_loc(r.signal)
        if i - last.get(r.ticker, -100) >= 20:
            keep.append(r.Index)
            last[r.ticker] = i
    return merged.loc[keep]


def variants(data, early):
    yield "original", data
    for factor in FACTORS:
        yield factor, data[data["flag_" + factor] != 1]
    yield "healthy", data[data.healthy]
    yield "avoid_weak", data[~data.weak]
    yield "persistent", data[~data.persistent]
    yield "results", data[~data.company_drop | data.healthy]
    yield "sector_hold", data
    yield "officers", data
    yield "improving_early", early
    yield "combined", data[(~data.company_drop | data.healthy) & ~data.persistent]
    current = pd.to_datetime(data.financial_filed) >= pd.to_datetime(data.results_date)
    yield "fresh_results", data[~data.company_drop | (data.healthy & current)]
    yield "full", early[(~early.company_drop | early.healthy) & ~early.persistent]


def entry_capacity(active, controls, ticker, entry):
    """The historical $900 portfolio holds positions through their exit session."""
    active = {t: v for t, v in active.items() if v[0] >= entry}
    controls = {t: j for t, j in controls.items() if j >= entry}
    room = 900 - sum(v[1] for v in active.values())
    if len(active) >= 3 or ticker in active or room < 150:
        room = 0
    return active, controls, room


def allocate(signals, rule, days, delay):
    priority = rule in ("combined", "officers", "full")
    keys = ["signal"] + (["team"] if priority else []) + ["value", "ticker"]
    order = signals.sort_values(keys, ascending=[True] + [False] * (len(keys) - 2) + [True])
    active = {}
    controls = {}
    trades = []
    for r in order.itertuples(index=False):
        i = days.get_loc(r.signal) + 1 + delay
        active, controls, room = entry_capacity(active, controls, r.ticker, i)
        if not room:
            continue
        slot = min(room, 450 if priority and r.team else 300)
        j = i + (19 if rule in ("combined", "sector_hold", "full") and r.breadth >= 0.60 else 9)
        match = next(s for s in r.matches.split() if s not in controls)
        active[r.ticker] = (j, slot)
        controls[match] = j
        trades.append(
            dict(
                rule=rule,
                ticker=r.ticker,
                accession=r.accession,
                signal=r.signal,
                filed=r.filed,
                entry=days[i],
                exit=days[j],
                start=i,
                end=j,
                slot=slot,
                match=match,
                early=getattr(r, "early", False),
                sector=r.sector,
            )
        )
    return trades


def simulate(px, opens, signals, rule, mult, delay):
    records = allocate(signals, rule, px.index, delay)
    for r in records:
        i, j, slot = r["start"], r["end"], r["slot"]
        for field, symbol in (("net", r["ticker"]), ("matched", r["match"]), ("spy", "SPY")):
            changes = prev.path(px, opens, symbol, i, j, mult, False, slot)
            r[field] = changes.sum()
            if field == "net":
                r["delta"] = changes
        r["costs"] = slot * (px[r["ticker"]].iat[j] / opens[r["ticker"]].iat[i] - 1) - r["net"]
    return records


def evaluate(px, opens, data, early):
    tables = []
    results = []
    for rule, pool in variants(data, early):
        for case, mult, delay in [("base", 1, 0), ("double", 2, 0), ("delay", 1, 1)]:
            records = simulate(px, opens, pool, rule, mult, delay)
            if rule == "original" and case == "base":
                prev.baseline_check(records)
            for period in prev.PERIODS:
                results.append(
                    dict(rule=rule, case=case, **prev.summarize(records, px.index, period))
                )
            tables.extend(
                dict(case=case, **{k: v for k, v in r.items() if k != "delta"}) for r in records
            )
    trades = pd.DataFrame(tables)
    report = pd.DataFrame(results)
    trades.to_csv(OUT / "trades.csv", index=False)
    report.to_csv(OUT / "summary.csv", index=False)
    bydate = trades[trades.case == "base"]
    robustness = []
    for period, (a, b) in prev.PERIODS.items():
        subset = bydate[bydate.filed.between(a, b)]
        reference = set(subset[subset.rule == "original"].accession)
        months = subset.pivot_table(
            index=subset.filed.dt.to_period("M"),
            columns="rule",
            values="net",
            aggfunc="sum",
            fill_value=0,
        )
        for rule, rows in subset.groupby("rule"):
            gap = months[rule] - months.original
            robustness.append(
                dict(
                    rule=rule,
                    period=period,
                    added=len(set(rows.accession) - reference),
                    dropped=len(reference - set(rows.accession)),
                    advantage=gap.sum(),
                    without_top_month=gap.sum() - gap.max(),
                    changed_months=(gap.abs() > 0.001).sum(),
                )
            )
    pd.DataFrame(robustness).to_csv(OUT / "sensitivity.csv", index=False)
    main = report[report.case == "base"]
    print(
        main.pivot(index="rule", columns="period", values="net")
        .join(
            main[main.period == "all"].set_index("rule")[["trades", "drawdown", "spy", "matched"]]
        )
        .round(2)
        .to_string()
    )
    return report, trades


def audit(px, opens, data, trades):
    original = trades[(trades.case == "base") & (trades.rule == "original")].set_index("accession")
    all_signals = prev.execute(px, opens, data, "all", 10, unlimited=True)
    sample = data.set_index("accession")
    events = []
    for r in all_signals:
        key = r["accession"]
        row = sample.loc[key]
        taken = key in original.index
        if taken:
            np.testing.assert_allclose(original.loc[key, "net"], r["net"])
        grade = (
            "weak"
            if row.weak
            else "healthy"
            if row.healthy
            else "unclassified"
            if row.available < 4
            else "mixed"
        )
        events.append(
            dict(
                accession=key,
                year=row.filed.year,
                filing=row.filed,
                signal=row.signal,
                entry=r["entry"],
                exit=r["exit"],
                ticker=r["ticker"],
                cik=row.ISSUERCIK,
                taken=taken,
                grade=grade,
                red=row.red,
                available=row.available,
                financial=row.financial_id,
                statement_date=row.financial_filed,
                results=row.results_id,
                sector=row.sector,
                persistent=row.persistent,
                net=r["net"],
                spy=r["spy"],
                match=original.loc[key, "match"] if taken else r["match"],
                matched=original.loc[key, "matched"] if taken else r["matched"],
            )
        )
    frame = pd.DataFrame(events)
    assert len(frame) == len(data) and frame.taken.sum() == 81
    frame.to_csv(OUT / "opportunities.csv", index=False)
    tab = frame.groupby(["year", "grade", "taken"]).agg(
        count=("ticker", "size"),
        net=("net", "sum"),
        mean=("net", "mean"),
        spy=("spy", "sum"),
        matched=("matched", "sum"),
    )
    tab.to_csv(OUT / "groups.csv")
    return frame


def attribution(px, opens, trades):
    rows = []
    for case, mult in [("base", 1), ("double", 2), ("delay", 1)]:
        for period, (a, b) in prev.PERIODS.items():
            subset = trades[(trades.case == case) & trades.filed.between(a, b)]
            reference = subset[subset.rule == "original"].net.sum()
            routed = subset[subset.rule == "sector_hold"]
            constant = sum(
                prev.path(px, opens, r.ticker, r.start, r.start + 9, mult, False).sum()
                for r in routed.itertuples()
            )
            total = routed.net.sum()
            rows.append(
                dict(
                    period=period,
                    case=case,
                    baseline=reference,
                    selected_at_ten=constant,
                    selection=constant - reference,
                    extension=total - constant,
                    total=total,
                    extended=(routed.end - routed.start == 19).sum(),
                )
            )
    result = pd.DataFrame(rows)
    result.to_csv(OUT / "attribution.csv", index=False)
    print(result[result.case == "base"].round(2).to_string(index=False))


if __name__ == "__main__":
    px, opens, data, early = prepare()
    early.to_csv(OUT / "fast_signals.csv", index=False)
    report, trades = evaluate(px, opens, data, early)
    attribution(px, opens, trades)
    evidence = audit(px, opens, data, trades)
    template = Path(__file__).with_name("insider_context_010.html").read_text(encoding="utf-8")
    for key, table in (("__SUMMARY__", report), ("__EVENTS__", evidence)):
        template = template.replace(
            key, table.to_json(orient="records", date_format="iso").replace("<", r"\u003c")
        )
    (OUT / "report.html").write_text(template, encoding="utf-8")
