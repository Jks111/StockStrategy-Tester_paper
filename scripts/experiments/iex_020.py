"""Historical IEX bars for a worker-feed sensitivity test. Never contacts a trading endpoint."""

import argparse
import json
import time
from datetime import timedelta
from urllib.parse import urlencode

import quotes_020 as tape

from quantlab.calendars import schedule
from quantlab.data.providers import Alpaca, ProviderRequestError, request_json

DIR = tape.OUT / "iex"


def fetch():
    DIR.mkdir(parents=True, exist_ok=True)
    auth = Alpaca().headers
    count = 0
    for day, feed, offset, names in tape.source.jobs():
        if feed != "sip" or offset != 960:
            continue
        dest = DIR / f"{day}.json"
        if dest.exists():
            continue
        opening = schedule("XNYS", int(day[:4]))[day][0]
        params = dict(
            symbols=",".join(names),
            start=opening.isoformat(),
            end=(opening + timedelta(seconds=1199)).isoformat(),
            timeframe="1Min",
            feed="iex",
            adjustment="raw",
            limit=10000,
            asof="-",
        )
        for retry in range(5):
            try:
                reply = request_json(
                    "https://data.alpaca.markets/v2/stocks/bars?" + urlencode(params), auth
                )
                break
            except ProviderRequestError as exc:
                if not exc.retryable or retry == 4:
                    raise
                time.sleep(2**retry)
        if reply.get("next_page_token") or not isinstance(reply.get("bars"), dict):
            raise ValueError(day)
        tmp = dest.with_suffix(".tmp")
        tmp.write_text(json.dumps(reply["bars"], sort_keys=True), encoding="utf8")
        tmp.replace(dest)
        count += 1
        if count % 50 == 1:
            print("IEX opening bars", count, day, flush=True)
        time.sleep(1.45)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true", required=True)
    parser.parse_args()
    fetch()
