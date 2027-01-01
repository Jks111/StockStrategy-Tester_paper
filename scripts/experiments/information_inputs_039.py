"""039. Build dated EPS signals and cache historical market data only."""

import argparse
import json
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import calendar_025 as cal
import numpy as np
import pandas as pd
import quotes_024 as tape

events = cal.events
OUT = cal.OUT.parent / "ql-cycle-039"
CACHE = OUT / "quotes"
# Named commercial links documented before 2025. Also test reverse propagation.
CUSTOMERS = {"AAPL": ("AVGO",), "AMZN": ("NVDA",), "WMT": ("PG", "PEP")}
LINKS = defaultdict(dict)
for customer, suppliers in CUSTOMERS.items():
    for supplier in suppliers:
        LINKS[customer][supplier] = "supplier"
        LINKS[supplier][customer] = "customer"


def eps(value):
    clean = str(value).strip().replace("$", "").replace(",", "")
    try:
        return (
            -float(clean[1:-1]) if clean.startswith("(") and clean.endswith(")") else float(clean)
        )
    except ValueError:
        return np.nan


def vintages(days):
    history = subprocess.check_output(
        cal.GIT + ["log", "--first-parent", "--format=%ct %H", cal.TIP], text=True
    )
    commits = sorted((int(t), h) for t, h in (line.split() for line in history.splitlines()))

    def snapshot(date, cutoff):
        selected = cal.select(commits, cutoff)
        if selected is None:
            return {}, None
        ts, sha = selected
        name = f"storedData/{date[:4]}/{date[5:7]}/{date}.json"
        proc.stdin.write(f"{sha}:{name}\n".encode())
        proc.stdin.flush()
        head = proc.stdout.readline().split()
        if head[-1] == b"missing":
            return {}, None
        assert head[1] == b"blob" and ts <= cutoff.timestamp()
        obj = json.loads(proc.stdout.read(int(head[2])))
        assert proc.stdout.read(1) == b"\n"
        rows = obj.get("data") or [] if obj.get("date") == date else []
        return {r["symbol"].replace(".", "-"): r for r in rows}, (
            sha,
            pd.Timestamp(ts, unit="s", tz="UTC").isoformat(),
        )

    with subprocess.Popen(
        cal.GIT + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for i, t in enumerate(days[:-1]):
            date = str(t.date())
            before, scheduled = snapshot(date, events.session(date)[0] - timedelta(minutes=15))
            seen = set()
            for j in range(i + 1, min(i + 4, len(days))):
                day = str(days[j].date())
                after, actual = snapshot(date, events.session(day)[0] - timedelta(minutes=15))
                for s in sorted(before.keys() & after.keys() - seen):
                    a, b = before[s], after[s]
                    if (
                        "eps" in a
                        or "eps" not in b
                        or a.get("fiscalQuarterEnding") != b.get("fiscalQuarterEnding")
                    ):
                        continue
                    timing = a.get("time")
                    if timing not in ("time-after-hours", "time-pre-market"):
                        continue
                    if j <= i + int(timing == "time-after-hours"):
                        continue
                    fc, reported = eps(a.get("epsForecast")), eps(b["eps"])
                    if not (fc > 0 and np.isfinite(reported)):
                        continue
                    seen.add(s)
                    yield dict(
                        day=day,
                        symbol=s,
                        date=date,
                        timing=timing,
                        forecast=fc,
                        reported=reported,
                        surprise=reported / fc - 1,
                        plan=scheduled[0],
                        forecast_time=scheduled[1],
                        actual=actual[0],
                        asof=actual[1],
                    )
        proc.stdin.close()
        assert proc.wait() == 0


def related(source, target, industry):
    if target in LINKS.get(source, {}):
        return LINKS[source][target]
    if source != target and source in industry and industry[source] == industry.get(target):
        return "peer"
    return None


def candidates():
    px, _, dollars, members = events.ref.weekly.load(events.ref.END)
    days = px.loc["2025-01-02":].index
    f = OUT / "earnings.csv"
    if not f.exists():
        tab = pd.DataFrame(vintages(days))
        events.store(f, tab.to_csv(index=False, lineterminator="\n").encode())
    data = pd.read_csv(f)
    print("dated results", len(data), data.day.max(), flush=True)
    groups = {}
    for year, sha in events.ref.SECTORS.items():
        tab = pd.read_csv(events.ref.weekly.check(events.sec.old.PREV / f"{year}-sectors.csv", sha))
        groups[year] = dict(
            zip(tab.Symbol.str.replace(".", "-", regex=False), tab["GICS Sub-Industry"])
        )
    liquid = dollars.rolling(20).median().shift()
    records = []
    for day, rows in data.groupby("day"):
        today = pd.Timestamp(day)
        i = days.get_loc(today)
        active = members[
            (members.start <= days[i - 1]) & (members.end.isna() | (members.end > days[i - 1]))
        ]
        industry = groups[today.year]
        allowed = sorted(
            (set(active.ticker) & set(industry) & set(px)) - {"GOOG", "FOX", "NWS", "SPY"}
        )
        allowed = [s for s in allowed if liquid.at[today, s] >= 1e8]
        picks = defaultdict(list)
        for r in rows.itertuples():
            s = r.symbol
            if s not in allowed or r.surprise < 0.03 - 1e-10:
                continue
            assert pd.Timestamp(r.asof) <= events.session(day)[0] - timedelta(minutes=15)
            k = px.index.get_loc(pd.Timestamp(r.date)) - int(r.timing == "time-pre-market")
            assert px.index[k] < days[i - 1] < today
            perf = px.loc[days[i - 1]] / px.iloc[k]
            rel = perf - perf.SPY
            if rel[s] < 0:
                picks["A"].append((-min(r.surprise, 1.0), s, "issuer", s))
            elif rel[s] > 0:
                for other in allowed:
                    kind = related(s, other, industry)
                    if kind and -0.02 <= rel[other] < rel[s] and other not in set(rows.symbol):
                        picks["B"].append(
                            (int(kind == "peer") - min(rel[s] - rel[other], 0.5), other, kind, s)
                        )
        for rule, options in picks.items():
            score, s, kind, source = min(options)
            records.append(
                dict(
                    day=day,
                    symbol=s,
                    rule=rule,
                    kind=kind,
                    source=source,
                    exit=str(days[events.end_index(days, i, "R")].date()),
                )
            )
    old = pd.read_csv(events.OUT / "signals.csv")
    for day, rows in old[old.rule == "D"].groupby("day"):
        r = rows.sort_values("rank").iloc[0]
        records.append(
            dict(day=day, symbol=r.symbol, rule="C", kind="removal", source=r.symbol, exit=day)
        )
    frame = pd.DataFrame(records).sort_values(["day", "rule"])
    events.store(OUT / "picks.csv", frame.to_csv(index=False, lineterminator="\n").encode())
    print(frame.groupby([frame.day.str[:4], "kind"]).size(), flush=True)
    return frame


def jobs(frame):
    for side, key in (("refresh", "day"), ("sell", "exit")):
        for day, g in frame.groupby(key):
            opening, closing = events.session(day)
            anchor = (
                opening + timedelta(minutes=30)
                if side == "refresh"
                else closing - timedelta(minutes=15)
            )
            yield day, side, anchor, sorted({s.replace("-", ".") for s in g.symbol})


def quotes():
    frame = pd.read_csv(OUT / "picks.csv")
    CACHE.mkdir(exist_ok=True)
    tape.CACHE = CACHE
    client = tape.source.Download()
    tape.opens(client, frame)
    todo = [j for j in jobs(frame) if not (CACHE / f"{j[0]}-{j[1]}.json.gz").exists()]
    print("windows", len(todo), flush=True)
    errors = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(tape.fetch, client, j) for j in todo]
        for n, f in enumerate(as_completed(futures), 1):
            if f.exception():
                errors.append(type(f.exception()).__name__)
            if n % 100 == 0:
                print(n, len(errors), flush=True)
    if errors:
        raise RuntimeError(len(errors), errors[0])


def contracts(day, spot):
    # First Friday at least seven calendar days forward, no hindsight roll.
    when = pd.Timestamp(day)
    expiry = when + pd.Timedelta(days=7 + (4 - when.weekday()) % 7)
    center = round(spot / 5) * 5
    return [
        f"SPY{expiry:%y%m%d}{side}{strike * 1000:08d}"
        for side in "PC"
        for strike in (center - 5, center, center + 5)
    ]


def options():
    source = OUT / "options"
    source.mkdir(exist_ok=True)
    for symbol in ("VIX", "VIX9D"):
        path = source / f"{symbol}.csv"
        if not path.exists():
            with urlopen(
                f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{symbol}_History.csv",
                timeout=30,
            ) as reply:
                raw = reply.read()
            assert raw.startswith(b"DATE,OPEN,HIGH,LOW,CLOSE")
            events.store(path, raw)
    client = tape.source.Download()

    def bars(names, start, end, filename, stock=False):
        path = source / filename
        if not path.exists():
            route = "v2/stocks" if stock else "v1beta1/options"
            params = dict(
                symbols=",".join(names), timeframe="1Day", start=start, end=end, limit=10000
            )
            if stock:
                params.update(feed="sip", adjustment="raw")
            time.sleep(0.65)
            data = tape.request_json(
                "https://data.alpaca.markets/" + route + "/bars?" + urlencode(params),
                client.headers,
            )
            assert not data.get("next_page_token")
            events.store(path, json.dumps(data["bars"] or {}, sort_keys=True).encode())
        return json.loads(path.read_bytes())

    spy = bars(["SPY"], "2024-12-30", "2026-12-11", "spot.json", True)["SPY"]
    contracts_by_day = {b["t"][:10]: contracts(b["t"][:10], b["c"]) for b in spy}
    lookup = {}
    dates = sorted(contracts_by_day)
    for i in range(0, len(dates), 15):
        group = dates[i : i + 15]
        names = sorted({s for d in group for s in contracts_by_day[d]})
        stop = str((pd.Timestamp(group[-1]) + pd.Timedelta(days=1)).date())
        data = bars(names, group[0], stop, group[0] + ".json")
        for s, rows in data.items():
            for r in rows:
                lookup[r["t"][:10], s] = r["v"]
    vix = {}
    for symbol in ("VIX", "VIX9D"):
        tab = pd.read_csv(source / f"{symbol}.csv")
        vix[symbol] = dict(zip(pd.to_datetime(tab.DATE).dt.strftime("%Y-%m-%d"), tab.CLOSE))
    out = []
    for d, names in contracts_by_day.items():
        values = [lookup.get((d, s), np.nan) for s in names]
        out.append(
            dict(
                date=d,
                puts=sum(values[:3]),
                calls=sum(values[3:]),
                vix=vix["VIX"].get(d),
                short_iv=vix["VIX9D"].get(d),
            )
        )
    data = pd.DataFrame(out)
    print("option coverage", len(data.dropna()), len(data), data.date.max(), flush=True)
    events.store(OUT / "fear.csv", data.to_csv(index=False, lineterminator="\n").encode())


def confirmed(row):
    # Interim Nasdaq rows can display the previous year's EPS as the actual.
    surprise = eps(row.get("surprise"))
    forecast = eps(row.get("epsForecast"))
    reported = eps(row.get("eps"))
    return bool(
        row.get("time") == "time-not-supplied"
        and forecast > 0
        and surprise >= 3
        and np.isfinite([forecast, reported, surprise]).all()
        and abs(100 * (reported / forecast - 1) - surprise) <= 0.011
    )


def verify():
    # Keep the original ranking and suppress unconfirmed winners without backfilling.
    frame = pd.read_csv(OUT / "picks.csv")
    lookup = {(r.day, r.symbol): r for r in pd.read_csv(OUT / "earnings.csv").itertuples()}
    checks = []
    with subprocess.Popen(
        cal.GIT + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for pick in frame[frame.rule.isin(["A", "B"])].itertuples():
            r = lookup[pick.day, pick.source]
            name = f"storedData/{r.date[:4]}/{r.date[5:7]}/{r.date}.json"
            proc.stdin.write(f"{r.actual}:{name}\n".encode())
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            assert header[1] == b"blob"
            obj = json.loads(proc.stdout.read(int(header[2])))
            assert proc.stdout.read(1) == b"\n" and obj["date"] == r.date
            (row,) = [b for b in obj["data"] if b["symbol"].replace(".", "-") == pick.source]
            assert eps(row["eps"]) == r.reported
            checks.append(
                dict(
                    day=pick.day,
                    rule=pick.rule,
                    source=pick.source,
                    confirmed=confirmed(row),
                    published=row["surprise"],
                    vintage=r.actual,
                )
            )
        proc.stdin.close()
        assert proc.wait() == 0
    data = pd.DataFrame(checks)
    print(data.groupby(["rule", "confirmed"]).size())
    events.store(OUT / "verification.csv", data.to_csv(index=False, lineterminator="\n").encode())


def main():
    assert __debug__ and (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    OUT.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["signals", "quotes", "options", "verify"])
    step = parser.parse_args().step
    if step == "signals":
        candidates()
    elif step == "verify":
        verify()
    elif step == "quotes":
        quotes()
    else:
        options()


if __name__ == "__main__":
    main()
