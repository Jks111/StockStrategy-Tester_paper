"""Build the next session's public filing plan. No access to trading endpoints."""

import argparse
import json
import re
import sys
import time
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent / "experiments"))
import collect_portfolio_insiders as feed
import insider_context_010 as context
import insider_distress_011 as prior
import numpy as np
import pandas as pd
from insider_facts_010 import read_url

from quantlab.calendars import sessions
from quantlab.data.providers import Alpaca, credentials
from quantlab.strategies.insiders import PULLBACK, RECOVERY

OUT = feed.OUTPUT


def read(name):
    file = OUT / (name + ".jsonl")
    return (
        [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        if file.exists()
        else []
    )


def purchase(row):
    x = row["source_record"]
    owners = x["reporting_owners"]
    if x["form"] != "4" or x["transaction_code"] != "P" or x["ownership"] != "D":
        return False
    if len(owners) != 1 or not {"officer", "director"}.intersection(owners[0]["roles"]):
        return False
    if x["filing_indicates_10b5_1_plan"] is not False or x.get("equity_swap") not in ("0", "false"):
        return False
    if not re.search("common|ordinary", x["security"], re.I) or re.search(
        "preferred|option|warrant|unit|phantom", x["security"], re.I
    ):
        return False
    return (
        date.fromisoformat(x["transaction_date"]) <= date.fromisoformat(row["filed"])
        and Decimal(x["reported_value_usd"] or "0") > 0
    )


def candidates(rows, asof):
    grouped = defaultdict(dict)
    for row in rows:
        x = row["source_record"]
        accepted = feed.parse_time(x["accepted_at_utc"])
        seen = feed.parse_time(row["first_observed_at_utc"])
        if accepted <= seen <= asof and purchase(row):
            grouped[x["accession"]].setdefault(row["source_id"], row)
    result = []
    for accession, group in grouped.items():
        row = next(iter(group.values()))
        x = row["source_record"]
        value = sum(Decimal(r["source_record"]["reported_value_usd"]) for r in group.values())
        if value >= 100000:
            result.append(
                dict(
                    ticker=row["ticker"],
                    filed=row["filed"],
                    value=float(value),
                    accession=accession,
                    accepted=x["accepted_at_utc"],
                    seen=max(r["first_observed_at_utc"] for r in group.values()),
                    cik=x["issuer_cik"],
                    source=row["source_url"],
                )
            )
    return sorted(result, key=lambda r: (r["filed"], r["ticker"], -r["value"], r["accession"]))


def financial(cik, signal, agent):
    submissions = read_url(f"submissions/CIK{cik}.json", agent)
    raw = read_url(f"api/xbrl/companyfacts/CIK{cik}.json", agent)
    if int(submissions["cik"]) != int(cik) or int(raw["cik"]) != int(cik):
        raise ValueError("Unexpected financial issuer")
    batch = submissions["filings"]["recent"]
    reports = [
        {
            k: batch[k][i]
            for k in (
                "accessionNumber",
                "form",
                "filingDate",
                "reportDate",
                "acceptanceDateTime",
                "items",
            )
        }
        for i, form in enumerate(batch["form"])
        if form in ("10-K", "10-Q", "8-K")
    ]
    facts = {
        tag: info["units"].get("USD/shares" if tag == "EarningsPerShareDiluted" else "USD", [])
        for tag, info in raw["facts"].get("us-gaap", {}).items()
    }
    stamp = pd.Timestamp(signal)
    score = context.financials(facts, context.public_reports(reports, stamp), stamp)
    row = SimpleNamespace(signal=stamp, ISSUERCIK=cik, financial_id=score.get("financial_id"))
    risk = prior.financial_check(row, {(cik, "submissions"): reports, (cik, "facts"): facts})
    return dict(
        red=int(score["red"]),
        available=int(score["available"]),
        weak=bool(score["weak"]),
        financial_id=row.financial_id,
        report_date=score.get("financial_filed"),
        solvent=bool(risk["solvent_screen"]),
        notice=bool(risk["notice"]),
    )


def classify(row, days, close, dollars, member, history, score):
    t = row["ticker"]
    if t in {"NWS", "FOX", "GOOG"} or member > days[-64]:
        return "Outside eligible universe"
    if not (close[t].iloc[-64:] > 0).all() or not (close.SPY.iloc[-64:] > 0).all():
        return "Incomplete price history"
    if not dollars[t].iloc[-20:].median() > 20e6:
        return "Below liquidity threshold"
    if history:
        return "20-session cooldown"
    relative = float(
        close[t].iloc[-1] / close[t].iloc[-21] - close.SPY.iloc[-1] / close.SPY.iloc[-21]
    )
    row["relative20"] = relative
    if relative > -0.03:
        return "Pullback too small"
    row.update(score())
    if row["notice"]:
        return "Financial filing warning"
    row["strategy"] = RECOVERY if row["weak"] and row["solvent"] else PULLBACK
    return "Eligible"


def market(names, days, now):
    broker = Alpaca()
    idx = pd.to_datetime(days)
    close = pd.DataFrame(index=idx, columns=names, dtype=float)
    opening = close.copy()
    dollars = close.copy()
    for adj in ("all", "split"):
        for i in range(0, len(names), 85):
            bars = broker.history(
                names[i : i + 85],
                days[0],
                days[-1],
                "1Day",
                "sip",
                cutoff=now - timedelta(minutes=16),
                adjustment=adj,
            )
            for b in bars:
                if b.session not in days:
                    continue
                stamp = pd.Timestamp(b.session)
                if adj == "all":
                    close.at[stamp, b.symbol] = b.close
                    opening.at[stamp, b.symbol] = b.open
                else:
                    dollars.at[stamp, b.symbol] = b.close * b.volume
    return close, opening, dollars


def cooldown(rows, days, ticker, first, close, dollars, member):
    last = None
    for r in rows:
        if r["ticker"] != ticker or r["filed"] >= first:
            continue
        i = int(np.searchsorted(days, r["filed"], side="right"))
        if i < 64 or (last is not None and i - last < 20):
            continue
        if (
            member <= days[i - 63]
            and (close[ticker].iloc[i - 63 : i + 1] > 0).all()
            and dollars[ticker].iloc[i - 19 : i + 1].median() > 20e6
        ):
            last = i
    return last is not None and len(days) - 1 - last < 20


def build(entry, now):
    calendar = sessions(
        "XNYS", (date.fromisoformat(entry) - timedelta(days=180)).isoformat(), entry
    )
    if entry not in calendar or now >= calendar[entry][0]:
        raise ValueError("Plan must be ready before entry session")
    days = sorted(calendar)[:-1][-110:]
    signal, first = days[-1], days[-2]
    cutoff = calendar[signal][1] + timedelta(minutes=16)
    if now < cutoff:
        raise ValueError("Waiting for completed SIP session")
    members = json.loads(feed.MEMBERS.read_text(encoding="utf-8"))
    covered = {
        v["ticker"]
        for v in read("coverage")
        if not v["issue"] and cutoff <= feed.parse_time(v["asof"]) <= now
    }
    if not covered or not set(members).issubset(covered):
        raise ValueError("Incomplete SEC scan for this close")
    agent = credentials()["SEC_USER_AGENT"]
    universe = {r["ticker"]: (r["issuer"], r["cik"]) for r in read("issuers")}
    rows = [r for r in candidates(read("transactions"), now) if first <= r["filed"] < signal]
    targets = {r["ticker"] for r in rows}
    previous = []
    for day in days[-21:]:
        path = OUT / (day + ".json")
        if path.exists():
            previous.extend(json.loads(path.read_text(encoding="utf-8"))["picks"])
    names = sorted(targets | {r["ticker"] for r in previous} | {"SPY", "AAPL", "AMZN"})
    close, opening, dollars = market(names, days, now)
    if not (close.SPY.iloc[-64:] > 0).all():
        raise ValueError("SPY history not current")
    history = []
    if targets:

        def request(url, parse):
            time.sleep(0.25)
            return feed.fetch(url, parse, user_agent=agent)[0]

        checked = {r["accession"]: r for r in read("checked")}
        group = [t for t, (_, c) in universe.items() if c in {r["cik"] for r in rows}]
        _, status = feed.scan(group, universe, request, now, 62, checked)
        if any(s["issue"] for s in status):
            raise ValueError("Incomplete cooldown scan")
        history = candidates(read("transactions"), datetime.now(UTC))
    used = set()
    for r in rows:
        t = r["ticker"]
        if t not in members or t in used or r["cik"] != universe[t][1]:
            r["reason"] = "Duplicate or ineligible issuer"
            continue
        used.add(t)
        prior_event = cooldown(history, days, t, first, close, dollars, members[t])
        r["reason"] = classify(
            r,
            days,
            close,
            dollars,
            members[t],
            prior_event,
            lambda: financial(r["cik"], signal, agent),
        )
    picks = sorted(
        [r for r in rows if r.get("strategy")],
        key=lambda r: (r["strategy"] != RECOVERY, -r["value"], r["ticker"]),
    )
    series = {}
    for t in names:
        if (close[t].iloc[-21:] > 0).all() and (opening[t].iloc[-21:] > 0).all():
            series[t] = dict(
                close=close[t].iloc[-21:].tolist(),
                open=opening[t].iloc[-21:].tolist(),
                excess3=float(
                    close[t].iloc[-1] / close[t].iloc[-4] - close.SPY.iloc[-1] / close.SPY.iloc[-4]
                ),
            )
    generated = datetime.now(UTC)
    if generated >= calendar[entry][0]:
        raise ValueError("Opening cutoff missed")
    return dict(
        entry=entry,
        signal=signal,
        generated=feed.utc(generated),
        coverage=len(covered),
        candidates=rows,
        picks=picks,
        prices=series,
        days=days[-21:],
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--entry", required=True)
    opt = parser.parse_args()
    day = date.fromisoformat(opt.entry).isoformat()
    with feed.output_lock(OUT):
        path = OUT / (day + ".json")
        if path.exists():
            print("Already prepared", day)
            return
        plan = build(day, datetime.now(UTC))
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps(plan, allow_nan=False), encoding="utf-8")
        temp.replace(path)
        print(
            day,
            plan["coverage"],
            "symbols",
            len(plan["candidates"]),
            "qualifying purchases",
            len(plan["picks"]),
            "picks",
        )


if __name__ == "__main__":
    main()
