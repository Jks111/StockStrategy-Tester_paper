"""Cycle 018. Cache only historical stock quotes. No trading endpoints."""

import argparse
import gzip
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
from urllib.parse import urlencode

import allocation_014 as ref
import pandas as pd
import quiet_017 as prev

from quantlab.calendars import schedule
from quantlab.data.providers import Alpaca, ProviderRequestError, request_json

OUT = ref.OUT.parent / "ql-cycle-018"
CACHE = OUT / "quotes"


def jobs():
    weeks = ref.old.source("004/decisions.csv")
    for day in weeks.entry:
        names = json.loads((ref.TAPE / f"{day}.json").read_bytes())["symbols"]
        for feed in ("sip", "iex"):
            yield day, feed, 60, sorted(names)
    frame = pd.read_csv(ref.weekly.check(prev.original.OUT / "candidates.csv", prev.CANDIDATES))
    for day, rows in frame.query("rule=='quiet'").groupby("entry"):
        yield day, "sip", 960, sorted(s.replace("-", ".") for s in rows.ticker)


def path(day, feed):
    return CACHE / f"{day}-{feed}.json.gz"


class Download:
    def __init__(self):
        self.headers = Alpaca().headers
        self.lock = threading.Lock()
        self.start = 0
        self.count = 0

    def page(self, params):
        for retry in range(5):
            with self.lock:
                time.sleep(max(0, self.start - time.monotonic()))
                self.start = time.monotonic() + 0.4
                self.count += 1
            try:
                return request_json(
                    "https://data.alpaca.markets/v2/stocks/quotes?" + urlencode(params),
                    self.headers,
                )
            except ProviderRequestError as exc:
                if not exc.retryable or retry == 4:
                    raise
                time.sleep(2**retry)

    def fetch(self, day, feed, offset, names):
        dest = path(day, feed)
        opening = schedule("XNYS", int(day[:4]))[day][0]
        start = opening + timedelta(seconds=offset - (60 if feed == "iex" else 10))
        end = opening + timedelta(seconds=offset + 240)
        params = dict(
            symbols=",".join(names),
            feed=feed,
            start=start.isoformat(),
            end=end.isoformat(),
            limit=10000,
            sort="asc",
            asof="-",
        )
        book = {s: [] for s in names}
        tokens = set()
        while True:
            result = self.page(params)
            for s, rows in (result["quotes"] or {}).items():
                book[s].extend([q["t"], q["bp"], q["ap"], q["bs"], q["as"]] for q in rows)
            token = result.get("next_page_token")
            if not token:
                break
            if token in tokens:
                raise ValueError(f"{day} repeated page")
            tokens.add(token)
            params["page_token"] = token
        data = dict(day=day, feed=feed, offset=offset, quotes=book)
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(
            gzip.compress(
                json.dumps(data, separators=(",", ":"), sort_keys=True).encode(),
                compresslevel=2,
                mtime=0,
            )
        )
        tmp.replace(dest)
        return sum(map(len, book.values()))


def download():
    CACHE.mkdir(parents=True, exist_ok=True)
    missing = [j for j in jobs() if not path(*j[:2]).exists()]
    if not missing:
        return
    client = Download()
    print("Pending", len(missing), "first", missing[0][0], client.fetch(*missing[0]), flush=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(client.fetch, *j): j[:2] for j in missing[1:]}
        for n, f in enumerate(as_completed(futures), 2):
            try:
                f.result()
            except Exception:
                for other in futures:
                    other.cancel()
                print("Failed", futures[f], flush=True)
                raise
            if n % 25 == 0 or n == len(missing):
                print(n, "of", len(missing), "pages", client.count, flush=True)


def weekly_bars():
    """Consolidated opening bars for mapping unadjusted quote prices to the daily series."""
    folder = OUT / "opens"
    folder.mkdir(parents=True, exist_ok=True)
    headers = Alpaca().headers
    for day, feed, offset, names in jobs():
        dest = folder / f"{day}.json"
        if feed != "sip" or offset != 60 or dest.exists():
            continue
        opening = schedule("XNYS", int(day[:4]))[day][0]
        params = dict(
            symbols=",".join(names),
            start=opening.isoformat(),
            end=(opening + timedelta(seconds=299)).isoformat(),
            timeframe="1Min",
            feed="sip",
            adjustment="raw",
            limit=10000,
            asof="-",
        )
        response = request_json(
            "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params), headers
        )
        if response.get("next_page_token") or not isinstance(response.get("bars"), dict):
            raise ValueError(day)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(response["bars"], sort_keys=True), encoding="utf8")
        tmp.replace(dest)
        time.sleep(1.7)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument("--fetch", action="store_true")
    options.add_argument("--opens", action="store_true")
    if parser.parse_args().opens:
        weekly_bars()
    else:
        download()
