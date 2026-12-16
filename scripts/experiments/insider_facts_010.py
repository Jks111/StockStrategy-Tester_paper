"""Cache public issuer financials and filing dates for cycle 010. Read-only SEC access."""

import csv
import gzip
import hashlib
import json
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from quantlab.data.providers import credentials

PREV = ROOT / "var/experiments/ql-cycle-009"
OUT = PREV.parent / "ql-cycle-010"
CACHE = OUT / "sec"
SOURCE = PREV / "features.csv"
SOURCESHA = "71ec1c87005fd485373ac10479f53a761289c652b97e55c21e1c3b378a1bca13"
gate = Lock()
last = 0.0


def issuers():
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != SOURCESHA:
        raise ValueError("Check cycle 009 feature input")
    with SOURCE.open() as f:
        return sorted({int(row["ISSUERCIK"]) for row in csv.DictReader(f)})


def read_url(suffix, agent):
    global last
    for attempt in range(3):
        with gate:
            time.sleep(max(0, last + 0.35 - time.monotonic()))
            last = time.monotonic()
        try:
            request = urllib.request.Request(
                "https://data.sec.gov/" + suffix,
                headers={"User-Agent": agent, "Accept-Encoding": "gzip"},
            )
            with urllib.request.urlopen(request, timeout=45) as f:
                raw = f.read()
                if raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return json.loads(raw)
        except (OSError, ValueError) as e:
            if attempt == 2 or getattr(e, "code", 0) in (403, 404):
                raise
            time.sleep(3 * (attempt + 1))


def fetch(cik, kind, agent):
    path = CACHE / f"{cik:010d}-{kind}.json.gz"
    if not path.exists():
        url = (
            "api/xbrl/companyfacts/" if kind == "facts" else "submissions/"
        ) + f"CIK{cik:010d}.json"
        data = read_url(url, agent)
        if int(data["cik"]) != cik:
            raise ValueError("Wrong issuer")
        if kind == "submissions":
            batches = [data["filings"]["recent"]]
            for item in data["filings"]["files"]:
                if item["filingTo"] >= "2024-01-01":
                    batches.append(read_url("submissions/" + item["name"], agent))
            rows = []
            for batch in batches:
                for i, form in enumerate(batch["form"]):
                    if form in ("10-K", "10-Q", "8-K") and batch["filingDate"][i] >= "2024-01-01":
                        rows.append(
                            {
                                k: batch[k][i]
                                for k in (
                                    "accessionNumber",
                                    "form",
                                    "filingDate",
                                    "reportDate",
                                    "acceptanceDateTime",
                                    "items",
                                )
                            }
                        )
            data = rows
        else:
            data = {
                tag: [
                    r
                    for r in info.get("units", {}).get(unit, [])
                    if r["form"] in ("10-Q", "10-K") and r["filed"] >= "2024-01-01"
                ]
                for tag, info in data["facts"]["us-gaap"].items()
                for unit in ["USD/shares" if tag == "EarningsPerShareDiluted" else "USD"]
                if unit in info.get("units", {})
            }
            data = {tag: rows for tag, rows in data.items() if rows}
        if not data:
            raise ValueError(f"No {kind}")
        raw = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(raw, mtime=0))
        tmp.replace(path)
    return path.name, hashlib.sha256(path.read_bytes()).hexdigest()


def collect(extra=False):
    CACHE.mkdir(parents=True, exist_ok=True)
    agent = credentials()["SEC_USER_AGENT"]
    group = [915389, 24545, 1373715] if extra else issuers()
    jobs = [(cik, kind) for cik in group for kind in ("facts", "submissions")]
    with ThreadPoolExecutor(max_workers=4) as executor:
        tasks = [executor.submit(fetch, c, k, agent) for c, k in jobs]
        manifest = {}
        for i, task in enumerate(tasks):
            try:
                name, sha = task.result()
                manifest[name] = sha
            except Exception as e:
                print(jobs[i], str(e), flush=True)
            if (i + 1) % 30 == 0:
                print(i + 1, "of", len(jobs), flush=True)
    print("Saved", len(manifest), "of", len(jobs))
    if len(manifest) != len(jobs):
        raise ValueError("Incomplete SEC input")
    target = OUT / ("early_manifest.json" if extra else "manifest.json")
    if target.exists() and json.loads(target.read_text()) != manifest:
        raise ValueError("Snapshot changed")
    target.write_text(json.dumps(manifest, sort_keys=True, indent=2))


if __name__ == "__main__":
    collect("--early" in sys.argv)
