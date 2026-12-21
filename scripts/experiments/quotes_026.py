"""026. Only fetch missing historical SIP data. Never access a trading endpoint."""

import json
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import allocation_014 as ref
import legacy_audit_006 as legacy
import pandas as pd
import quotes_018 as source
import quotes_024 as cache

OUT = ref.OUT.parent / "ql-cycle-026"
CACHE = OUT / "quotes"


def clock(m, i, minute):
    return ref.schedule("XNYS", int(m.dates[i][:4]))[m.dates[i]][0] + timedelta(minutes=int(minute))


def prepare(m):
    # Rebuild the old trigger minute independently of the realized exit price.
    signals = legacy.signals(
        legacy.read_bars(legacy.checked(legacy.OUT / "iex.csv.gz", legacy.HASHES["iex"]))
    )
    m.legacy_exit = {}
    for year in ("25", "26"):
        data = ref.old.source(
            "006/sip" + year + ".csv.gz", usecols=["time", "symbol", "session", "open", "close"]
        )
        groups = data.groupby(["session", "symbol"])
        for i, rows in m.legacy.items():
            for r in rows:
                if r.exit[2:4] != year:
                    continue
                j = m.dates.index(r.exit)
                if r.reason == "end":
                    m.legacy_exit[i, r.symbol] = m.minutes[j] - 1
                    continue
                bars = groups.get_group((r.exit, r.symbol))
                stamps = pd.to_datetime(bars.time, utc=True)
                offsets = (stamps - clock(m, j, 0)).dt.total_seconds() // 60
                minute = 1
                if r.reason == "stop":
                    width = signals["mean_reversion", r.symbol, i][0]
                    stop = r.buy * 1.0008 - width
                    if bars.open[offsets == 1].iloc[0] * 0.9992 > stop:
                        crossed = offsets[(offsets >= 1) & (bars.close * 0.9992 <= stop)]
                        minute = int(crossed.iloc[0]) + 1
                assert abs(bars.open[offsets == minute].iloc[0] - r.sell) < 1e-6
                m.legacy_exit[i, r.symbol] = minute

    m.insider = {}
    for i, events in m.events.items():
        for arm, s, _ in events:
            for k in range(i, i + 1 + int(arm == "recovery")):
                bars = m.tape.get((k, s), {})
                if 0 not in bars:
                    continue
                opening = bars[0]["o"]
                cap = int(opening * 101 + 1e-8) / 100
                for minute in range(1, 15):
                    if (
                        minute - 1 in bars
                        and opening * 0.99 <= bars[minute - 1]["c"] * 1.0008 <= cap
                    ):
                        m.insider[k, s] = minute, cap
                        break


def jobs(m):
    prepare(m)
    groups = defaultdict(set)

    def add(i, minute, s):
        if i < len(m.dates):
            groups[i, minute].add(s.replace("-", "."))

    for plans in m.weeks.values():
        for t in plans:
            add(t.j, 0 if t.at_open else m.minutes[t.j] - 5, t.ticker)
    for i, rows in m.friday.items():
        for r in rows:
            add(i, m.minutes[i] - 4, r.symbol)
            add(i + 1, 1, r.symbol)
    for i, rows in m.legacy.items():
        for r in rows:
            add(i, 1, r.symbol)
            add(m.dates.index(r.exit), m.legacy_exit[i, r.symbol], r.symbol)
    switches = {i for i, events in m.events.items() if any(a == "recovery" for a, _, _ in events)}
    for (i, s), (minute, _) in m.insider.items():
        add(i, minute, s)
        for j in range(i + 5, min(i + 10, len(m.dates))):
            if j == i + 9 or j in switches or j - 1 in switches:
                add(j, m.minutes[j] - 5, s)
    for (i, minute), names in sorted(groups.items()):
        yield m.dates[i], str(minute), clock(m, i, minute), sorted(names)


def run():
    CACHE.mkdir(parents=True, exist_ok=True)
    m = ref.Inputs()
    m.cache()
    tasks = list(jobs(m))
    pending = [job for job in tasks if not (CACHE / f"{job[0]}-{job[1]}.json.gz").exists()]
    print(len(tasks), "windows,", len(pending), "pending", flush=True)
    client = source.Download()
    cache.CACHE = CACHE
    errors = []

    def fetch(job):
        try:
            cache.fetch(client, job)
        except Exception as exc:
            errors.append((job[:2], type(exc).__name__))

    with ThreadPoolExecutor(max_workers=7) as pool:
        for n, _ in enumerate(pool.map(fetch, pending), 1):
            if n % 100 == 0:
                print(n, client.count, len(errors), flush=True)
    names = {s for *_, symbols in tasks for s in symbols}
    cache.opens(client, pd.DataFrame({"symbol": sorted(names)}))
    print("Completed", client.count, "quote requests", flush=True)
    if errors:
        raise ValueError(json.dumps(errors))


if __name__ == "__main__":
    run()
