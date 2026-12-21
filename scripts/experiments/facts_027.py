"""Download only public SEC revenue observations for historical reporting peers."""

import gzip
import json
from concurrent.futures import ThreadPoolExecutor

import insider_facts_010 as sec
import pandas as pd
import signals_025 as signals

OUT = sec.OUT.parent / "ql-cycle-027"
CACHE = OUT / "revenue"
TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)


def universe():
    nominations = pd.read_csv(signals.OUT / "signals.csv").query("rule in ['B','D']")
    names = set(",".join(nominations.source).split(","))
    return sorted(
        {
            int(row.CIK)
            for year in (2025, 2026)
            for row in pd.read_csv(sec.PREV / f"{year}-sectors.csv").itertuples()
            if row.Symbol.replace(".", "-") in names
        }
    )


def fetch(cik, agent):
    path = CACHE / f"{cik:010d}.json.gz"
    if path.exists():
        return
    data = sec.read_url(f"api/xbrl/companyfacts/CIK{cik:010d}.json", agent)
    assert int(data["cik"]) == cik
    facts = data["facts"].get("us-gaap", {})
    rows = {
        tag: [
            r
            for r in facts.get(tag, {}).get("units", {}).get("USD", [])
            if r["form"] in ("10-Q", "10-K")
            and "2023" <= r["filed"] <= "2026-12-11"
            and r.get("start", "") >= "2022"
        ]
        for tag in TAGS
    }
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(json.dumps(rows, sort_keys=True).encode(), mtime=0))
    tmp.replace(path)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    agent = sec.credentials()["SEC_USER_AGENT"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i, _ in enumerate(pool.map(lambda cik: fetch(cik, agent), universe()), 1):
            if i % 100 == 0:
                print(i, flush=True)
