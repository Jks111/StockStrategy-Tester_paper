"""Construct dated event plans using prior returns, public filings and opening gaps."""

import hashlib
import json
from collections import defaultdict
from datetime import timedelta

import allocation_014 as ref
import filings_024 as sec
import pandas as pd

from quantlab.calendars import schedule

OUT = sec.OUT
PURCHASES = "b983b0514de03b709ef7be958c6182e13c6ab43b013cd59ec04d119715636db6"


def session(day):
    return schedule("XNYS", int(day[:4]))[day]


def overnight(days):
    digest = hashlib.sha256()
    events = defaultdict(dict)
    clocks = [session(str(day.date())) for day in days]
    cutoffs = pd.DatetimeIndex([a - timedelta(minutes=15) for a, b in clocks])
    for cik in sec.issuers():
        raw = (sec.CACHE / f"{cik:010d}.json").read_bytes()
        digest.update(str(cik).encode() + raw)
        for row in json.loads(raw):
            when = pd.Timestamp(row["acceptanceDateTime"])
            j = cutoffs.searchsorted(when)
            if j == len(days) or not j or when < clocks[j - 1][1]:
                continue
            items = set(row["items"].replace(" ", "").split(","))
            key = (days[j], cik)
            if "2.02" in items:
                events[key]["earn"] = row["accessionNumber"]
            elif items & {"1.01", "2.01", "7.01", "8.01"}:
                events[key]["other"] = row["accessionNumber"]
    return events, digest.hexdigest()


def clusters(days, filings):
    for ticker, group in filings.groupby("ticker"):
        last = -100
        for day in sorted(group.filed.unique()):
            i = days.searchsorted(day, side="right")
            if i >= len(days) or i - last < 20:
                continue
            recent = group[group.filed.between(pd.Timestamp(day) - pd.Timedelta(days=30), day)]
            if recent.RPTOWNERCIK.nunique() >= 2:
                yield days[i], ticker, recent.value.sum(), ",".join(sorted(recent.accession))
                last = i


def end_index(days, i, rule):
    end = i
    if rule != "E":
        while end < min(i + 2, len(days) - 1) and days[end + 1].to_period("W") == days[i].to_period(
            "W"
        ):
            end += 1
    return end


def generate():
    px, op, dollars, members = ref.weekly.load(ref.END)
    events, digest = overnight(px.index)
    sectors = {}
    for year, sha in ref.SECTORS.items():
        tab = pd.read_csv(ref.weekly.check(sec.old.PREV / f"{year}-sectors.csv", sha))
        sectors[year] = {
            s.replace(".", "-"): (int(cik), sector)
            for s, cik, sector in tab[["Symbol", "CIK", "GICS Sector"]].itertuples(
                index=False, name=None
            )
        }
    filings = pd.read_csv(
        ref.weekly.check(OUT.parent / "ql-cycle-008/purchases.csv", PURCHASES),
        parse_dates=["filed"],
    )
    insiders = defaultdict(list)
    for day, s, value, source in clusters(px.index, filings):
        insiders[day].append((s, value, source))
    days = px.index
    ret = px.pct_change(fill_method=None)
    rel = ret.sub(ret.SPY, axis=0)
    vol = dollars.rolling(20).median().shift()
    gap = op / px.shift() - 1
    gap = gap.sub(gap.SPY, axis=0)
    records = []
    for i in range(days.searchsorted("2025-01-01"), len(days)):
        today, yesterday = days[i], days[i - 1]
        info = sectors[today.year]
        active = members[
            (members.start <= days[i - 62]) & (members.end.isna() | (members.end > today))
        ]
        names = sorted((set(active.ticker) & set(info) & set(px)) - {"GOOG", "FOX", "NWS", "SPY"})
        liquid = vol.iloc[i - 1]
        names = [s for s in names if liquid[s] >= 2e7]
        picks = defaultdict(list)
        for s, value, source in insiders[today]:
            if s in names:
                picks["C"].append((value, s, source))
        for s in members.loc[members.end == today, "ticker"]:
            if s in px and liquid[s] >= 2e7:
                loss = (
                    px.SPY.iloc[i - 1] / px.SPY.iloc[i - 6] - px[s].iloc[i - 1] / px[s].iloc[i - 6]
                )
                if loss > 0:
                    picks["D"].append((loss, s, "index-removal"))
        for s in names:
            cik, sector = info[s]
            news = events.get((today, cik), {})
            if "other" in news and "earn" not in news and 0.0075 <= gap.at[today, s] <= 0.06:
                picks["E"].append((gap.at[today, s], s, news["other"]))
            earn = events.get((yesterday, cik), {}).get("earn")
            if not earn or not (
                rel.at[yesterday, s] >= 0.03
                and px.at[yesterday, s] > op.at[yesterday, s]
                and dollars.at[yesterday, s] >= 1.5 * liquid[s]
            ):
                continue
            surprise = rel.at[yesterday, s]
            picks["A"].append((surprise, s, earn))
            peers = [
                x
                for x in names
                if info[x][1] == sector
                and info[x][0] != cik
                and -0.02 <= rel.at[yesterday, x] <= 0.01
                and "earn" not in events.get((yesterday, info[x][0]), {})
            ]
            if peers:
                h = rel.iloc[i - 61 : i - 1]
                corr = h[peers].dropna(axis=1).corrwith(h[s])
                if corr.max() > 0.30:
                    picks["B"].append((surprise * corr.max(), corr.idxmax(), s + " " + earn))
        for rule, choices in picks.items():
            seen = set()
            for score, s, source in sorted(choices, key=lambda x: (-x[0], x[1])):
                if s in seen:
                    continue
                seen.add(s)
                records.append(
                    dict(
                        day=today.date().isoformat(),
                        symbol=s,
                        rule=rule,
                        rank=len(seen),
                        score=score,
                        source=source,
                        exit=days[end_index(days, i, rule)].date().isoformat(),
                    )
                )
                if len(seen) == 2:
                    break
    frame = (
        pd.DataFrame(records).sort_values(["day", "rank", "rule", "symbol"]).reset_index(drop=True)
    )
    return frame, digest


def store(path, data):
    if path.exists() and path.read_bytes() != data:
        raise ValueError(f"Changed frozen input {path.name}")
    if not path.exists():
        path.write_bytes(data)


if __name__ == "__main__":
    frame, digest = generate()
    print(frame.groupby([frame.day.str[:4], "rule"]).size(), digest, flush=True)
    store(
        OUT / "signals.csv",
        frame.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode(),
    )
    store(OUT / "filings.sha256", digest.encode())
