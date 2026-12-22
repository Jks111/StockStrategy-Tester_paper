"""030. Freeze reserve nominations, cache read-only historical SIP quotes."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

import pandas as pd
import quotes_024 as tape
import signals_025 as prev

ref, events = prev.ref, prev.events
OUT = prev.OUT.parent / "ql-cycle-030"
CACHE = OUT / "quotes"


def reserve():
    check = ref.weekly.check
    calendar = pd.read_csv(check(prev.OUT / "calendar.csv", prev.CALENDAR))
    excluded = calendar.groupby("day").symbol.agg(set).to_dict()
    px, _, dollars, members = ref.weekly.load(ref.END)
    filings, digest = events.overnight(px.index)
    assert digest == prev.SEC
    sectors = {}
    for year, sha in ref.SECTORS.items():
        tab = pd.read_csv(check(events.sec.old.PREV / f"{year}-sectors.csv", sha))
        sectors[year] = {
            s.replace(".", "-"): (int(cik), sector)
            for s, cik, sector in tab[["Symbol", "CIK", "GICS Sector"]].itertuples(
                index=False, name=None
            )
        }
    # Two-session market-relative pullback in a previously rising liquid stock.
    trend = px.pct_change(40, fill_method=None).shift(3)
    rel = px.pct_change(2, fill_method=None).shift()
    rel = rel.sub(rel.SPY, axis=0)
    vol = px.pct_change(fill_method=None).rolling(20).std().shift(3)
    liquid = dollars.rolling(20).median().shift()
    eligible = (trend > 0) & (liquid >= 1e8) & (vol > 0) & (rel < 0) & (rel >= -0.04)
    scores = (-rel / vol).where(eligible)
    rows = []
    for today in px.loc["2025-01-02":].index:
        day = str(today.date())
        i = px.index.get_loc(today)
        active = members[
            (members.start <= px.index[i - 62]) & (members.end.isna() | (members.end > today))
        ]
        allowed = set(active.ticker) - excluded.get(day, set()) - {"SPY", "GOOG", "FOX", "NWS"}
        info = sectors[today.year]
        seen = set()
        for s, score in (
            scores.loc[today]
            .dropna()
            .sort_index()
            .sort_values(ascending=False, kind="stable")
            .items()
        ):
            if s not in info or s not in allowed:
                continue
            cik, sector = info[s]
            if sector in seen or "earn" in filings.get((today, cik), {}):
                continue
            seen.add(sector)
            j = events.end_index(px.index, i, "R")
            rows.append(
                dict(
                    day=day,
                    symbol=s,
                    sector=sector,
                    score=score,
                    rank=len(seen),
                    exit=str(px.index[j].date()),
                )
            )
            if len(seen) == 6:
                break
    return pd.DataFrame(rows)


def jobs(frame):
    for side, key in (("refresh", "day"), ("sell", "exit")):
        subset = frame if side == "refresh" else frame[frame.rule == "R"]
        for day, g in subset.groupby(key):
            a, b = events.session(day)
            anchor = a + timedelta(minutes=30) if side == "refresh" else b - timedelta(minutes=15)
            yield day, side, anchor, sorted({s.replace("-", ".") for s in g.symbol})


def universe():
    return pd.concat(
        [
            pd.read_csv(OUT / "reserve.csv").assign(rule="R"),
            pd.read_csv(events.OUT / "signals.csv").query("rule in ['A','B','C','D','E']"),
            pd.read_csv(prev.OUT / "signals.csv").query("rule in ['A','B','C','D']"),
        ],
        ignore_index=True,
    )


def run():
    CACHE.mkdir(exist_ok=True, parents=True)
    tape.CACHE = CACHE
    frame = reserve()
    raw = frame.to_csv(index=False, float_format="%.10f", lineterminator="\n").encode()
    events.store(OUT / "reserve.csv", raw)
    pending = [j for j in jobs(universe()) if not (CACHE / f"{j[0]}-{j[1]}.json.gz").exists()]
    print(len(frame), len(pending), flush=True)
    client = tape.source.Download()
    tape.opens(client, frame)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for i, future in enumerate(
            as_completed([pool.submit(tape.fetch, client, j) for j in pending]), 1
        ):
            future.result()
            if i % 100 == 0:
                print(i, client.count, flush=True)


if __name__ == "__main__":
    run()
