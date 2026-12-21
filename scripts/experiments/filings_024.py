"""Download only public SEC filing metadata for the offline 024 event replay."""

import json
from concurrent.futures import ThreadPoolExecutor, as_completed

import insider_facts_010 as old
import pandas as pd

OUT = old.OUT.parent / "ql-cycle-024"
CACHE = OUT / "filings"


def issuers():
    return sorted(
        {
            int(cik)
            for year in (2025, 2026)
            for cik in pd.read_csv(old.PREV / f"{year}-sectors.csv").CIK
        }
    )


def fetch(cik, agent):
    path = CACHE / f"{cik:010d}.json"
    if path.exists():
        return
    data = old.read_url(f"submissions/CIK{cik:010d}.json", agent)
    if int(data["cik"]) != cik:
        raise ValueError(cik)
    batches = [data["filings"]["recent"]]
    for part in data["filings"]["files"]:
        if part["filingTo"] >= "2024-12-30":
            batches.append(old.read_url("submissions/" + part["name"], agent))
    rows = []
    for batch in batches:
        for i, form in enumerate(batch["form"]):
            if form == "8-K" and "2024-12-30" <= batch["filingDate"][i] <= "2026-12-11":
                rows.append(
                    {
                        k: batch[k][i]
                        for k in ("acceptanceDateTime", "items", "accessionNumber", "filingDate")
                    }
                )
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, sort_keys=True), encoding="utf8")
    tmp.replace(path)


def run():
    CACHE.mkdir(parents=True, exist_ok=True)
    agent = old.credentials()["SEC_USER_AGENT"]
    group = issuers()
    failed = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = {pool.submit(fetch, c, agent): c for c in group}
        for n, task in enumerate(as_completed(jobs), 1):
            try:
                task.result()
            except Exception as exc:
                failed.append(jobs[task])
                print(jobs[task], type(exc).__name__, getattr(exc, "code", None), flush=True)
            if n % 50 == 0:
                print(n, len(group), flush=True)
    print("Total", len(group), "missing", failed, flush=True)
    if failed:
        raise ValueError("Incomplete filing coverage")


if __name__ == "__main__":
    run()
