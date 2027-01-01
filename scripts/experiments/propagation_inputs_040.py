"""040. Dated earnings propagation candidates and read-only historical inputs."""

import argparse
import hashlib
import json
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from pathlib import Path
from urllib.parse import urlencode

import information_039 as old
import numpy as np
import pandas as pd

src = old.inputs
events, tape = src.events, src.tape
OUT = src.OUT.parent / "ql-cycle-040"
CACHE = OUT / "quotes"


def save(name, tab):
    events.store(
        OUT / name, tab.to_csv(index=False, lineterminator="\n", float_format="%.10f").encode()
    )


def results():
    path = src.OUT / "earnings.csv"
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == "35b30a5bf35a33f1883892c6e8ec323f14d2add7639737472cb4c1c6cb2e2bd4"
    )
    table = pd.read_csv(path)
    passed = []
    with subprocess.Popen(
        src.cal.GIT + ["cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as proc:
        for (sha, date), rows in table.groupby(["actual", "date"]):
            filename = f"storedData/{date[:4]}/{date[5:7]}/{date}.json"
            proc.stdin.write(f"{sha}:{filename}\n".encode())
            proc.stdin.flush()
            head = proc.stdout.readline().split()
            assert head[1] == b"blob"
            obj = json.loads(proc.stdout.read(int(head[2])))
            assert proc.stdout.read(1) == b"\n" and obj["date"] == date
            items = {r["symbol"].replace(".", "-"): r for r in obj["data"]}
            for r in rows.itertuples():
                raw = items[r.symbol]
                assert src.eps(raw["eps"]) == r.reported
                assert pd.Timestamp(r.asof) <= events.session(r.day)[0] - timedelta(minutes=15)
                if old.early_forecast(r) and src.confirmed(raw) and r.surprise >= 0.03 - 1e-10:
                    passed.append(r.Index)
        proc.stdin.close()
        assert proc.wait() == 0
    return table, table.loc[sorted(passed)]


def response(source, targets):
    """Past shock at t and peer return at t+1. Both must precede the current event."""
    hit = source[:-1] > 0.01
    sample = targets[1:][hit]
    n = np.isfinite(sample).sum(axis=0)
    avg = np.nansum(np.clip(sample, -0.05, 0.05), axis=0) / (n + 6)
    return np.where(n >= 4, avg, 0), n


def breadth(recent, industry, group, i):
    return {s for s, j in recent.items() if 0 <= i - j < 5 and industry.get(s) == group}


def signals():
    table, beats = results()
    save("beats.csv", beats)
    px, _, dollars, members = events.ref.weekly.load(events.ref.END)
    days = px.index
    returns = px.pct_change(fill_method=None)
    rel = returns.sub(returns.SPY, axis=0)
    liquid = dollars.rolling(20).median().shift()
    info = {}
    for year, h in events.ref.SECTORS.items():
        tab = pd.read_csv(events.ref.weekly.check(events.sec.old.PREV / f"{year}-sectors.csv", h))
        info[year] = {
            s.replace(".", "-"): (g, sector)
            for s, g, sector in tab[["Symbol", "GICS Sub-Industry", "GICS Sector"]].itertuples(
                index=False, name=None
            )
        }
    blocked = table.groupby("day").symbol.agg(set).to_dict()
    recent = {}
    records = []
    for day, rows in beats.groupby("day"):
        today = pd.Timestamp(day)
        i = days.get_loc(today)
        groups = info[today.year]
        industry = {s: v[0] for s, v in groups.items()}
        active = members[
            (members.start <= days[i - 1]) & (members.end.isna() | (members.end > days[i - 1]))
        ]
        names = sorted((set(active.ticker) & set(groups) & set(px)) - {"SPY", "GOOG", "FOX", "NWS"})
        names = [s for s in names if liquid.at[today, s] >= 1e8]
        candidates = []
        for r in rows.itertuples():
            s = r.symbol
            if s not in names:
                continue
            k = days.get_loc(pd.Timestamp(r.date)) - int(r.timing == "time-pre-market")
            assert 126 <= k < i - 1
            perf = px.iloc[i - 1] / px.iloc[k]
            lag = perf - perf.SPY
            if not lag[s] > 0:
                continue
            recent[s] = i
            choices = [u for u in names if u not in blocked[day] and -0.02 <= lag[u] < lag[s]]
            if not choices:
                continue
            hist = rel.iloc[k - 125 : k + 1]
            link, n = response(hist[s].to_numpy(), hist[choices].to_numpy())
            corr = hist[choices].corrwith(hist[s])
            for z, u in enumerate(choices):
                same = industry[s] == industry[u]
                if not same and not (
                    groups[s][1] != groups[u][1] and corr[u] > 0.2 and link[z] > 0
                ):
                    continue
                candidates.append(
                    dict(
                        day=day,
                        source=s,
                        symbol=u,
                        industry=industry[s],
                        sector=groups[s][1],
                        same=same,
                        gap=lag[s] - lag[u],
                        link=link[z],
                        n=n[z],
                        corr=corr[u],
                        history_end=str(days[k].date()),
                        release=r.asof,
                        exit=str(days[events.end_index(days, i, "R")].date()),
                    )
                )
        for c in candidates:
            c["confirmations"] = len(breadth(recent, industry, c["industry"], i))
        peers = sorted(
            (c for c in candidates if c["same"]),
            key=lambda c: (-c["gap"], c["symbol"], c["source"]),
        )
        cross = [c for c in candidates if not c["same"]]
        for rule, options in [
            ("A", [c for c in peers if c["link"] > 0]),
            ("B", [c for c in peers if c["confirmations"] >= 2]),
            ("plain", peers),
            ("E", cross),
        ]:
            if not options:
                continue
            if rule in ("A", "E"):
                options.sort(key=lambda c: (-c["link"], -c["gap"], c["symbol"], c["source"]))
            if rule == "B":
                options.sort(key=lambda c: -c["confirmations"])
            records.append(dict(rule=rule, **options[0]))
    frame = pd.DataFrame(records)
    save("plans.csv", frame)
    print(
        "verified beats", len(beats), frame.groupby([frame.day.str[:4], "rule"]).size(), flush=True
    )


def jobs(frame):
    for side, key, minute in [("refresh", "day", 30), ("noon", "day", 150), ("sell", "exit", None)]:
        subset = frame if side == "sell" else frame[frame.minute == minute]
        for day, g in subset.groupby(key):
            opening, closing = events.session(day)
            anchor = (
                opening + timedelta(minutes=minute) if minute else closing - timedelta(minutes=15)
            )
            yield day, side, anchor, sorted({s.replace("-", ".") for s in g.symbol})


def quote_plan(extra):
    base = pd.read_csv(OUT / "plans.csv").assign(minute=30)
    if not extra:
        return base, CACHE
    available = set(zip(base.day, base.symbol, base.minute))
    timed = pd.read_csv(OUT / "windows.csv").query("rule=='C'")
    missing = timed.loc[[(r.day, r.symbol, r.minute) not in available for r in timed.itertuples()]]
    return missing, OUT / "delayed"


def extra_jobs(frame):
    for job in jobs(frame):
        if job[1] != "sell":
            yield job


def quotes(extra):
    frame, cache = quote_plan(extra)
    cache.mkdir(exist_ok=True)
    tape.CACHE = cache
    client = tape.source.Download()
    if not extra:
        tape.opens(client, frame)
    todo = [
        j
        for j in (extra_jobs if extra else jobs)(frame)
        if not (cache / f"{j[0]}-{j[1]}.json.gz").exists()
    ]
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


def month_contracts(symbol, date, spot):
    # Standard third Friday with at least 10 calendar days left.
    expiry = pd.Timestamp(date) + pd.Timedelta(days=10)
    while expiry.weekday() != 4 or not 15 <= expiry.day <= 21:
        expiry += pd.Timedelta(days=1)
    center = round(spot / 5) * 5
    return [
        f"{symbol.replace('-', '')}{expiry:%y%m%d}{side}{strike * 1000:08d}"
        for side in "CP"
        for strike in (center - 5, center, center + 5)
        if strike > 0
    ]


def fetch_bars(client, path, names, start, stop, stock):
    if not path.exists():
        route = "v2/stocks" if stock else "v1beta1/options"
        params = dict(
            symbols=",".join(sorted(names)),
            timeframe="30Min" if stock else "1Day",
            start=start,
            end=stop,
            limit=10000,
        )
        if stock:
            params.update(feed="sip", adjustment="raw", asof="-")
        rows = defaultdict(list)
        tokens = set()
        while True:
            time.sleep(0.5)
            data = tape.request_json(
                "https://data.alpaca.markets/" + route + "/bars?" + urlencode(params),
                client.headers,
            )
            for s, values in (data["bars"] or {}).items():
                rows[s].extend(values)
            token = data.get("next_page_token")
            if not token:
                break
            assert token not in tokens
            tokens.add(token)
            params["page_token"] = token
        events.store(path, json.dumps(rows, sort_keys=True).encode())
    return json.loads(path.read_bytes())


def bars():
    frame = pd.read_csv(OUT / "plans.csv").query("rule=='plain'")
    source = OUT / "bars"
    source.mkdir(exist_ok=True)
    days = events.ref.weekly.load(events.ref.END)[0].index
    client = tape.source.Download()
    tape_rows, opt_rows = [], []
    for month, g in frame.groupby(frame.day.str[:7]):
        first = days.get_loc(pd.Timestamp(g.day.min()))
        last = days.get_loc(pd.Timestamp(g.day.max()))
        start = str(days[first - 11].date())
        stop = str((days[min(last + 2, len(days) - 1)] + pd.Timedelta(days=1)).date())
        names = {s.replace("-", ".") for s in g.symbol}
        stock = fetch_bars(
            client, source / f"{month}-stocks.json", names, str(days[first - 1].date()), stop, True
        )
        values = {
            (s.replace(".", "-"), pd.Timestamp(b["t"])): b for s, seq in stock.items() for b in seq
        }
        required = {}
        for r in g.itertuples():
            i = days.get_loc(pd.Timestamp(r.day))
            prev = str(days[i - 1].date())
            spot = values.get((r.symbol, events.session(prev)[1] - timedelta(minutes=30)), {}).get(
                "c"
            )
            if spot:
                required[r.day, r.symbol] = month_contracts(r.symbol, prev, spot)
            for delay, minute in [(0, 30), (0, 150), (1, 30), (2, 30)]:
                if i + delay >= len(days):
                    continue
                day = str(days[i + delay].date())
                anchor = events.session(day)[0] + timedelta(minutes=minute)
                value = values.get((r.symbol, anchor), {}).get("o")
                tape_rows.append(
                    dict(
                        signal=r.day,
                        symbol=r.symbol,
                        day=day,
                        delay=delay,
                        minute=minute,
                        price=value,
                    )
                )
        names = sorted({s for seq in required.values() for s in seq})
        vol = {}
        for k in range(0, len(names), 70):
            data = fetch_bars(
                client, source / f"{month}-{k}.json", names[k : k + 70], start, stop, False
            )
            for s, seq in data.items():
                for b in seq:
                    vol[s, b["t"][:10]] = b["v"]
        for (day, s), contracts in required.items():
            i = days.get_loc(pd.Timestamp(day))
            for t in days[i - 11 : i]:
                date = str(t.date())
                for side in "CP":
                    amounts = [
                        vol[c, date] for c in contracts if c[-9] == side and (c, date) in vol
                    ]
                    opt_rows.append(
                        dict(
                            day=day,
                            symbol=s,
                            date=date,
                            side=side,
                            n=len(amounts),
                            volume=sum(amounts),
                        )
                    )
        print(month, len(g), len(required), len(vol), flush=True)
    save("intraday.csv", pd.DataFrame(tape_rows))
    save("volume.csv", pd.DataFrame(opt_rows))


def unusual(rows):
    # Compare identical contracts through the observation day. A missing side
    # fails that day rather than counting missing bars as zero-volume sessions.
    pairs = defaultdict(dict)
    for r in rows:
        if r.n > 0:
            pairs[r.date][r.side] = r.volume
    dates = sorted({r.date for r in rows})
    if len(dates) != 11:
        return False
    last = pairs[dates[-1]]
    past = [sum(pairs[d].values()) for d in dates[:-1] if len(pairs[d]) == 2]
    return (
        len(last) == 2
        and len(past) >= 6
        and last["C"] > last["P"]
        and sum(last.values()) >= 1.5 * np.mean(past)
    )


def entry_slot(history, day, industry, sector, choices):
    # Wait only for a material historical discount. Compare each delay on
    # its own completed observations and never use this event's prices.
    scores = {(0, 30): 0.001}
    for key in choices:
        if key == (0, 30):
            continue
        past = [r for r in history if r[0] < day and r[1] == key and r[3] == sector]
        group = [r for r in past if r[2] == industry]
        if len(group) >= 3:
            sample = group
        elif len(past) >= 6:
            sample = past
        else:
            continue
        scores[key] = float(np.mean([r[4] for r in sample[-20:]]))
    return max(scores, key=scores.get)


def windows():
    frame = pd.read_csv(OUT / "plans.csv")
    vol = pd.read_csv(OUT / "volume.csv")
    assert (vol.date < vol.day).all()
    active = {
        (d, s)
        for (d, s), group in vol.groupby(["day", "symbol"])
        if unusual(list(group.itertuples()))
    }
    bars = pd.read_csv(OUT / "intraday.csv")
    lookup = {(r.signal, r.symbol, r.delay, r.minute): r.price for r in bars.itertuples()}
    days = events.ref.weekly.load(events.ref.END)[0].index
    history = []
    records = []
    for r in frame.itertuples(index=False):
        row = dict(**r._asdict(), signal=r.day, minute=30)
        records.append(row)
        if r.rule != "plain":
            continue
        if (r.day, r.symbol) in active:
            records.append({**row, "rule": "D"})
        i = days.get_loc(pd.Timestamp(r.day))
        choices = {(0, 30): r.day, (0, 150): r.day}
        for delay in (1, 2):
            if i + delay < len(days) and str(days[i + delay].date()) <= r.exit:
                choices[delay, 30] = str(days[i + delay].date())
        slot = entry_slot(history, r.day, r.industry, r.sector, choices)
        records.append({**row, "day": choices[slot], "minute": slot[1], "rule": "C"})
        initial = lookup[r.day, r.symbol, 0, 30]
        for key, date in choices.items():
            price = lookup[r.day, r.symbol, *key]
            if key != (0, 30) and price > 0 and initial > 0:
                history.append(
                    (date, key, r.industry, r.sector, np.clip(1 - price / initial, -0.05, 0.05))
                )
    tab = pd.DataFrame(records)
    assert (tab.signal <= tab.day).all() and (tab.day <= tab.exit).all()
    save("windows.csv", tab)
    print(tab.groupby(["rule", "minute"]).size(), flush=True)
    print("later sessions", sum(tab.signal < tab.day), flush=True)


def main():
    assert __debug__ and (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    OUT.mkdir(exist_ok=True)
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["signals", "bars", "windows", "quotes", "delayed"])
    step = parser.parse_args().step
    if step == "signals":
        signals()
    elif step in ("quotes", "delayed"):
        quotes(step == "delayed")
    elif step == "bars":
        bars()
    else:
        windows()


if __name__ == "__main__":
    main()
