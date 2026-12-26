"""Prior-session inputs and public event nominations for the 031 shadow."""

import csv
import hashlib
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

import pandas as pd

from .ac_calendar import cutoff
from .domain import instant
from .worker_weekly import week_dates, weekly_members


def lines(path):
    if path.exists():
        with path.open(encoding="utf8") as f:
            for line in f:
                yield json.loads(line)


def universe(root):
    members = weekly_members(root / "weekly-paper/members.json")
    source = root / "experiments/ql-cycle-009/2026-sectors.csv"
    sectors = {}
    if source.is_file():
        with source.open(encoding="utf-8-sig") as file:
            sectors = {int(r["CIK"]): r["GICS Sector"] for r in csv.DictReader(file)}
    issuers = {
        r["ticker"].replace("-", "."): int(r["cik"])
        for r in lines(root / "portfolio-insiders/issuers.jsonl")
    }
    return {
        s: [start, issuers.get(s), sectors.get(issuers.get(s), "other")]
        for s, start in members.items()
    }


def insider_votes(root, day, days):
    values = defaultdict(float)
    seen = set()
    today = date.fromisoformat(day)
    for r in lines(root / "portfolio-insiders/transactions.jsonl"):
        if r["event_type"] != "insider_purchase" or r["source_id"] in seen:
            continue
        filed = date.fromisoformat(r["filed"])
        if not today - timedelta(days=120) <= filed < today:
            continue
        info = r["source_record"]
        owners = info["reporting_owners"]
        security = info["security"].lower()
        if (
            len(owners) != 1
            or not {"officer", "director"}.intersection(owners[0]["roles"])
            or info["form"] != "4"
            or info["ownership"] != "D"
            or info["transaction_code"] != "P"
            or info["filing_indicates_10b5_1_plan"] is not False
            or str(info["equity_swap"]).lower() not in ("0", "false")
            or not re.search("common|ordinary", security)
            or re.search("preferred|option|warrant|unit|phantom", security)
            or info["transaction_date"] > r["filed"]
            or not instant(info["accepted_at_utc"])
            <= instant(r["first_observed_at_utc"])
            <= cutoff(day)
        ):
            continue
        seen.add(r["source_id"])
        key = (r["ticker"].replace("-", "."), filed, owners[0]["name"], info["accession"])
        values[key] += float(info["reported_value_usd"])
    by_symbol = defaultdict(list)
    for (s, filed, owner, _), value in values.items():
        if value >= 100000:
            by_symbol[s].append((filed, owner, value))
    totals = {}
    clusters = {}
    for s, records in by_symbol.items():
        totals[s] = sum(v for d, _, v in records if d >= today - timedelta(days=90))
        last = -100
        for filed in sorted({d for d, _, _ in records}):
            k = sum(d <= filed.isoformat() for d in days)
            group = [(o, v) for d, o, v in records if filed - timedelta(days=30) <= d <= filed]
            if k - last >= 20 and len({o for o, v in group}) >= 2:
                last = k
                if k == len(days):
                    clusters[s] = sum(v for _, v in group)
    return totals, clusters


def network(root, day):
    path = root / "experiments/ql-cycle-003"
    links = defaultdict(list)
    if not (path / "reports_panel.csv").exists():
        return links
    latest = {}
    for name in ("reports", "customers"):
        with (path / f"{name}_panel.csv").open(encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if not 0 < (date.fromisoformat(day) - date.fromisoformat(r["filed"])).days <= 450:
                    continue
                key = r["reporter_cik"]
                stamp = r["filed"], r["accession"]
                if name == "reports":
                    latest[key] = max(stamp, latest.get(key, stamp))
                elif (
                    latest.get(key) == stamp
                    and r["kind"] == "listed"
                    and r["basis"] == "revenue"
                    and r["side"] == "customer"
                    and 0 < float(r["share"]) <= 1
                ):
                    a, b = [r[k].replace("-", ".") for k in ("reporter", "counterparty_ticker")]
                    links[a].append((b, float(r["share"])))
                    links[b].append((a, float(r["share"])))
    return links


def prices(bars, days):
    def data(k):
        return pd.DataFrame(
            {s: {day: r[k] for day, r in records.items()} for s, records in bars.items()}
        ).reindex(days)

    px = data("c")
    if len(days) < 71 or px.SPY.isna().any() or px.SPY.min() <= 0:
        raise ValueError("Missing daily history")
    return px, data("o"), data("v") * px


def market(px):
    vol = px.pct_change(fill_method=None).iloc[-20:].std().dropna()
    return bool(px.SPY.iloc[-1] > px.SPY.iloc[-20:].mean()), vol.to_dict()


def generate(day, info, prices, filings, calendar, purchases, weekly, network, removed, raw_opens):
    px, op, dollars = prices
    days = list(px.index)
    ret = px.pct_change(fill_method=None)
    rel = ret.sub(ret.SPY, axis=0)
    gap = op / px.shift()
    gap = gap.sub(gap.SPY, axis=0)
    recent = dollars.iloc[-20:].median()
    liquid = dollars.iloc[-21:-1].median()
    names = sorted(
        s
        for s, (start, cik, sector) in info.items()
        if s in px
        and start <= days[-62]
        and cik
        and sector != "other"
        and s not in {"GOOG", "FOX", "NWS", "SPY"}
        and recent[s] >= 2e7
    )

    def earn(s, d):
        return "earn" in filings.get(d, {}).get(str(info[s][1]), [])

    def peer(a, b):
        return info[a][1] != info[b][1] and info[a][2] == info[b][2]

    totals, clusters = purchases
    due = {s for s, _, _ in calendar["rows"]}
    observed = [
        gap.at[d, s] for d in days[-20:] for s in names if earn(s, d) and pd.notna(gap.at[d, s])
    ]
    env = median(observed) if len(observed) >= 10 else 0
    picks = defaultdict(list)
    past = {}
    yesterday = days[-1]
    reserve = []
    for s in names:
        for i in range(1, 41):
            if earn(s, days[-i]):
                past[s] = (i, rel[s].iloc[-i])
                break
        if s in clusters and liquid[s] >= 2e7:
            picks["C"].append((clusters[s], s))
        if (
            earn(s, yesterday)
            and rel[s].iloc[-1] >= 0.03
            and px[s].iloc[-1] > op[s].iloc[-1]
            and dollars[s].iloc[-1] >= 1.5 * liquid[s]
        ):
            surprise = rel[s].iloc[-1]
            picks["A"].append((surprise, s))
            peers = [
                x
                for x in names
                if peer(s, x)
                and not earn(x, yesterday)
                and -0.02 <= rel[x].iloc[-1] <= 0.01
                and liquid[x] >= 2e7
            ]
            if peers:
                h = rel.iloc[-61:-1]
                corr = h[peers].dropna(axis=1).corrwith(h[s])
                if corr.max() > 0.30:
                    picks["B"].append((surprise * corr.max(), corr.idxmax()))
        news = filings.get(day, {}).get(str(info[s][1]), [])
        if "other" in news and "earn" not in news and s in raw_opens and "SPY" in raw_opens:
            move = raw_opens[s] / px[s].iloc[-1] - raw_opens["SPY"] / px.SPY.iloc[-1]
            if 0.0075 <= move <= 0.06:
                picks["E"].append((move, s))
        if (
            s not in due
            and not earn(s, day)
            and recent[s] >= 1e8
            and px[s].iloc[-3] > px[s].iloc[-43]
        ):
            move = px[s].iloc[-1] / px[s].iloc[-3] - px.SPY.iloc[-1] / px.SPY.iloc[-3]
            vol = ret[s].iloc[-22:-2].std()
            if vol > 0 and -0.04 <= move < 0:
                reserve.append((move / vol, s))
    for s in removed:
        if s in px and liquid[s] >= 2e7:
            loss = px.SPY.iloc[-1] / px.SPY.iloc[-6] - px[s].iloc[-1] / px[s].iloc[-6]
            if loss > 0:
                picks["D"].append((loss, s))
    for s in sorted(due.intersection(names)):
        if earn(s, day):
            continue
        peers = {x: r for x, (i, r) in past.items() if i <= 10 and peer(x, s)}
        positive = {x: r for x, r in peers.items() if r >= 0.01}
        if len(positive) >= 2 and len(positive) > sum(r <= -0.01 for r in peers.values()):
            picks["new_B"].append((len(positive) + sum(positive.values()) / len(positive), s))
        if positive and totals.get(s, 0) >= 100000:
            picks["new_D"].append((totals[s], s))
        for x, r in positive.items():
            i = past[x][0]
            h = rel.iloc[-i - 60 : -i]
            if not (h[s].std() > 0 and h[x].std() > 0):
                continue
            corr = h[s].corr(h[x], min_periods=60)
            if r >= 0.02 and corr >= 0.25:
                picks["new_A"].append((r * corr, s))
        for x, share in network.get(s, []):
            if x in past and past[x][1] >= 0.01 and info[s][1] != info[x][1]:
                picks["new_C"].append((past[x][1] * share, s))
    families = defaultdict(set)
    for s in weekly:
        families[s].add("weekly")
    sectors = set()
    for _, s in sorted(reserve):
        sector = info[s][2]
        if sector not in sectors and len(sectors) < 6:
            families[s].add("reserve")
            sectors.add(sector)
    rules = dict(
        A="drift",
        B="peer",
        C="insider",
        D="index",
        E="news",
        new_A="peer",
        new_B="peer",
        new_C="network",
        new_D="insider",
    )
    ordered = []
    for rule, choices in picks.items():
        scheduled = rule.startswith("new_")

        def key(pair):
            value, s = pair
            return (
                -value,
                hashlib.sha256(f"025:{day}:{s.replace('.', '-')}".encode()).hexdigest()
                if scheduled
                else s,
            )

        unique = list(dict.fromkeys(s for _, s in sorted(choices, key=key)))
        for rank, s in enumerate(unique[:2]):
            families[s].add(rules[rule])
            if rule in ("B", "C", "D", "new_B", "new_D"):
                ordered.append((scheduled, rank, rule, s))
    week = week_dates(day)
    remaining = week[week.index(day) :]
    events = {}
    for scheduled, _, rule, s in sorted(ordered):
        events.setdefault(
            s,
            dict(
                symbol=s,
                sector=info[s][2],
                arm="scheduled" if scheduled else "older",
                rule=rule,
                families=sorted(families[s]),
                exit=remaining[1] if scheduled else remaining[min(2, len(remaining) - 1)],
            ),
        )
    return dict(
        events=list(events.values()),
        environment=int(env > 0) - int(env < 0),
        gaps=len(observed),
        eligible=len(names),
    )
