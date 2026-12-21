"""Scheduled earnings signals. Only past responses, prior filings and archived schedules."""

import hashlib
from collections import defaultdict

import calendar_025 as cal
import numpy as np
import pandas as pd
import peer_network_003 as links

events, OUT = cal.events, cal.OUT
ref = events.ref
CALENDAR = "668c7379b132dae865d6f584d59c66c1523565726d3e5171e0d2d78c7583ed77"
SEC = "be6c467530b9df81f005d368ebaca4288e5f2197b9b9420f1a0d8cc59cb91286"


def vote(reactions):
    good = [s for s, r in reactions.items() if r >= 0.01]
    bad = sum(r <= -0.01 for r in reactions.values())
    return len(good) if len(good) >= 2 and len(good) > bad else 0


def insiders(purchases, s, today):
    # The 008 Form 4 history stops in September. Do not treat later gaps as new signals.
    if today > pd.Timestamp("2026-09-30"):
        return 0
    return sum(v for d, v in purchases.get(s, []) if today - pd.Timedelta(days=90) <= d < today)


def order(day, symbol):
    return hashlib.sha256(f"025:{day}:{symbol}".encode()).hexdigest()


def generate():
    check = ref.weekly.check
    calendar = pd.read_csv(check(OUT / "calendar.csv", CALENDAR))
    px, _, dollars, members = ref.weekly.load(ref.END)
    rel = px.pct_change(fill_method=None)
    rel = rel.sub(rel.SPY, axis=0)
    liquid = dollars.rolling(20).median().shift()
    filings, digest = events.overnight(px.index)
    assert digest == SEC
    sec = {}
    for year, sha in ref.SECTORS.items():
        tab = pd.read_csv(check(events.sec.old.PREV / f"{year}-sectors.csv", sha))
        sec[year] = {
            s.replace(".", "-"): (int(cik), sector)
            for s, cik, sector in tab[["Symbol", "CIK", "GICS Sector"]].itertuples(
                index=False, name=None
            )
        }
    panel = links.links()
    purchases = defaultdict(list)
    for r in pd.read_csv(
        check(OUT.parent / "ql-cycle-008/purchases.csv", events.PURCHASES)
    ).itertuples():
        purchases[r.ticker].append((pd.Timestamp(r.filed), r.value))
    reports = defaultdict(list)
    for (date, cik), items in filings.items():
        if "earn" in items:
            reports[cik].append(px.index.get_loc(date))
    rows = []
    for day, group in calendar.groupby("day"):
        today = pd.Timestamp(day)
        i = px.index.get_loc(today)
        info = sec[today.year]
        active = members[
            (members.start <= px.index[i - 62]) & (members.end.isna() | (members.end > today))
        ]
        names = sorted((set(active.ticker) & set(info) & set(px)) - {"SPY", "GOOG", "FOX", "NWS"})
        names = [s for s in names if liquid.at[today, s] >= 2e7]
        targets = sorted(set(group.symbol) & set(names))
        if not targets:
            continue
        past = {}
        for peer in names:
            cik = info[peer][0]
            dates = [j for j in reports[cik] if i - 40 <= j < i]
            if dates:
                j = max(dates)
                past[peer] = (j, rel.at[px.index[j], peer])
        network = defaultdict(list)
        for link in links.network(panel, today, names).itertuples():
            network[link.reporter].append((link.counterparty_ticker, link.share, link.filed))
            network[link.counterparty_ticker].append((link.reporter, link.share, link.filed))
        picks = defaultdict(list)
        for s in targets:
            cik, sector = info[s]
            # Do not enter if known overnight results already arrived.
            if "earn" in filings.get((today, cik), {}):
                continue
            schedule = group[group.symbol == s].iloc[0]

            def offer(rule, score, evidence):
                picks[rule].append(
                    dict(
                        day=day,
                        symbol=s,
                        rule=rule,
                        score=score,
                        source=evidence,
                        exit=str(px.index[i + 1].date()),
                        scheduled=schedule.scheduled,
                        timing=schedule.timing,
                        commit=schedule.commit,
                        asof=schedule["asof"],
                    )
                )

            offer("P", 0, "calendar")
            peers = {
                x: r
                for x, (j, r) in past.items()
                if i - j <= 10 and info[x][0] != cik and info[x][1] == sector
            }
            positive = sorted(x for x, r in peers.items() if r >= 0.01)
            scores = []
            for x in positive:
                if peers[x] < 0.02:
                    continue
                j = past[x][0]
                h = rel.iloc[j - 60 : j][[s, x]]
                corr = h[s].corr(h[x], min_periods=60)
                if corr >= 0.25:
                    scores.append((peers[x] * corr, x))
            if scores:
                score, x = max(scores)
                offer("A", score, x)
            n = vote(peers)
            if n:
                offer("B", n + np.mean([peers[x] for x in positive]), ",".join(positive))
            customers = [
                (past[x][1] * share, x, filed)
                for x, share, filed in network[s]
                if x in past and past[x][1] >= 0.01 and info[x][0] != cik
            ]
            if customers:
                score, x, filed = max(customers)
                offer("C", score, x + " " + filed)
            value = insiders(purchases, s, today)
            if positive and value >= 100000:
                offer("D", value, ",".join(positive))
        if len(picks) < 2:
            continue
        for rule, choices in picks.items():
            choices.sort(key=lambda r: (-r["score"], order(day, r["symbol"])))
            for rank, row in enumerate(choices[:2], 1):
                rows.append(dict(**row, rank=rank))
    return pd.DataFrame(rows).sort_values(["day", "rank", "rule", "symbol"])


if __name__ == "__main__":
    frame = generate()
    print(frame.groupby([frame.day.str[:4], "rule"]).size())
    print(frame.day.nunique(), len(frame), frame.symbol.nunique())
    content = frame.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode()
    events.store(OUT / "signals.csv", content)
    print(hashlib.sha256(content).hexdigest())
