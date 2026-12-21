"""Read-only, resumable historical SIP cache for event entries and exits."""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from urllib.parse import urlencode

import events_024 as events
import pandas as pd
import quotes_018 as source

from quantlab.data.providers import request_json

OUT = events.OUT
CACHE = OUT / "quotes"


def jobs(frame):
    for side, key in (("buy", "day"), ("sell", "exit")):
        for day, rows in frame.groupby(key):
            opening, closing = events.session(day)
            anchor = (
                opening + timedelta(minutes=16)
                if side == "buy"
                else closing - timedelta(minutes=15)
            )
            names = sorted({s.replace("-", ".") for s in rows.symbol})
            yield day, side, anchor, names


def fetch(client, job):
    day, side, anchor, names = job
    path = CACHE / f"{day}-{side}.json.gz"
    if path.exists():
        return
    params = dict(
        symbols=",".join(names),
        feed="sip",
        asof="-",
        limit=10000,
        sort="asc",
        start=(anchor - timedelta(seconds=10)).isoformat(),
        end=(anchor + timedelta(seconds=60)).isoformat(),
    )
    book = {s: [] for s in names}
    tokens = set()
    while True:
        response = client.page(params)
        for s, rows in (response["quotes"] or {}).items():
            book[s].extend([q["t"], q["bp"], q["ap"], q["bs"], q["as"]] for q in rows)
        token = response.get("next_page_token")
        if not token:
            break
        if token in tokens:
            raise ValueError(day)
        tokens.add(token)
        params["page_token"] = token
    tmp = path.with_suffix(".tmp")
    data = dict(day=day, side=side, anchor=anchor.isoformat(), book=book)
    tmp.write_bytes(
        gzip.compress(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode(),
            compresslevel=2,
            mtime=0,
        )
    )
    tmp.replace(path)


def opens(client, frame):
    # Only the unadjusted opening price maps SIP executions to the daily valuation scale.
    names = sorted({s.replace("-", ".") for s in frame.symbol})
    for i in range(0, len(names), 16):
        path = CACHE / f"opens-{i}.json"
        if path.exists():
            continue
        params = dict(
            symbols=",".join(names[i : i + 16]),
            feed="sip",
            asof="-",
            limit=10000,
            timeframe="1Day",
            adjustment="raw",
            start="2025-01-02",
            end="2026-12-12",
        )
        response = request_json(
            "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params), client.headers
        )
        if response.get("next_page_token"):
            raise ValueError("Unexpected pagination")
        data = {s: {r["t"][:10]: r["o"] for r in rows} for s, rows in response["bars"].items()}
        events.store(path, json.dumps(data, sort_keys=True).encode())


def run():
    frame = pd.read_csv(OUT / "signals.csv")
    CACHE.mkdir(exist_ok=True)
    client = source.Download()
    pending = [j for j in jobs(frame) if not (CACHE / f"{j[0]}-{j[1]}.json.gz").exists()]
    print("Pending", len(pending), flush=True)
    missing = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch, client, j): j[:2] for j in pending}
        for n, f in enumerate(as_completed(futures), 1):
            try:
                f.result()
            except Exception as exc:
                missing.append(futures[f])
                print(futures[f], type(exc).__name__, flush=True)
            if n % 50 == 0:
                print(n, len(pending), client.count, flush=True)
    opens(client, frame)
    if missing:
        raise ValueError(missing)


if __name__ == "__main__":
    run()
