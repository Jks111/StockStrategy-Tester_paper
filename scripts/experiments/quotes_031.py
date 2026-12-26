"""031. Historical SIP at 10:00 for progressive weekly entries. No trading endpoints."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta

import pandas as pd
import quotes_030 as prev

ref, tape = prev.ref, prev.tape
OUT = prev.OUT.parent / "ql-cycle-031"
CACHE = OUT / "quotes"


def requests(days, weeks):
    rows = set()
    for start, picks in weeks.items():
        for t in picks:
            for i in range(start, min(start + 3, t.j)):
                rows.add((str(days[i].date()), t.ticker))
    return pd.DataFrame(sorted(rows), columns=["day", "symbol"])


def jobs(frame):
    for day, group in frame.groupby("day"):
        anchor = prev.events.session(day)[0] + timedelta(minutes=30)
        yield day, "add", anchor, sorted({s.replace("-", ".") for s in group.symbol})


def run():
    px, _, dollars, membership = ref.weekly.load(ref.END)
    days = px.loc["2025-01-01" : ref.END].index
    frame = requests(days, ref.old.plan_weekly(px, dollars, membership, days))
    CACHE.mkdir(exist_ok=True, parents=True)
    prev.events.store(OUT / "windows.csv", frame.to_csv(index=False, lineterminator="\n").encode())
    pending = [j for j in jobs(frame) if not (CACHE / f"{j[0]}-{j[1]}.json.gz").exists()]
    print(len(frame), len(pending), flush=True)
    tape.CACHE = CACHE
    client = tape.source.Download()
    tape.opens(client, frame)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for i, future in enumerate(
            as_completed([pool.submit(tape.fetch, client, j) for j in pending]), 1
        ):
            future.result()
            if i % 50 == 0:
                print(i, client.count, flush=True)


if __name__ == "__main__":
    run()
