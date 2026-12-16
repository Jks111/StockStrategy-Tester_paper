"""ECB reference rates from eurofxref-hist.zip, using only prior dated observations."""

import csv
from bisect import bisect_left
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def _rates():
    with Path(__file__).with_name("ecb_usd_per_eur.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    return [r["date"] for r in rows], [float(r["usd_per_eur"]) for r in rows]


def usd_per_eur(session):
    dates, values = _rates()
    i = bisect_left(dates, session)
    if not i:
        raise ValueError(f"No prior EUR/USD reference rate for {session}")
    return values[i - 1]
