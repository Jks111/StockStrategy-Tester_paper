"""Fetch only public FINRA short interest for the historical research universe."""

import hashlib
import json
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2] / "var/experiments"
OUT = ROOT / "ql-cycle-011"
URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
SIGNALS = ROOT / "ql-cycle-010/signals.csv"
SOURCE = "576d1dee1c4bc95b024d382c2aefdb29dcc6618b097e5882356e25989a0a982f"


def load():
    if hashlib.sha256(SIGNALS.read_bytes()).hexdigest() != SOURCE:
        raise ValueError("Check cycle 010 signals")
    return pd.read_csv(SIGNALS, parse_dates=["filed", "signal"])


def collect():
    names = sorted(load().ticker.unique())
    rows = []
    for i in range(0, len(names), 35):
        body = {
            "limit": 4000,
            "domainFilters": [{"fieldName": "symbolCode", "values": names[i : i + 35]}],
            "dateRangeFilters": [
                {"fieldName": "settlementDate", "startDate": "2024-11-01", "endDate": "2026-09-30"}
            ],
        }
        req = urllib.request.Request(
            URL,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as response:
            batch = json.load(response)
        if not 0 < len(batch) < body["limit"]:
            raise ValueError("Check pagination")
        rows.extend(batch)
    raw = json.dumps(
        sorted(rows, key=lambda x: (x["settlementDate"], x["symbolCode"])), sort_keys=True
    ).encode()
    OUT.mkdir(exist_ok=True)
    with (OUT / "short.json").open("xb") as f:
        f.write(raw)
    print(hashlib.sha256(raw).hexdigest(), len(rows), max(r["settlementDate"] for r in rows))


if __name__ == "__main__":
    collect()
