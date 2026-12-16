"""One-shot SEC evidence capture. Does not create signals, orders or background jobs."""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta

from collect_insider_transactions import (
    ROOT,
    SEC,
    SOURCE_ERRORS,
    OtherIssuer,
    bounded_xml,
    fetch,
    merge_records,
    output_lock,
    ownership_document,
    ownership_urls,
    parse_time,
    parse_transaction_filing,
    utc,
    write_json_lines,
)

MEMBERS = ROOT / "weekly-paper/members.json"
OUTPUT = ROOT / "portfolio-insiders"
DIRECTORY = "https://www.sec.gov/files/company_tickers.json"


def symbol(value):
    return value.upper().strip().replace(".", "-")


def resolve(members, directory):
    lookup = {}
    for item in directory.values():
        ticker = symbol(item["ticker"])
        cik = int(item["cik_str"])
        if ticker not in members or not 0 < cik < 10**10:
            continue
        if ticker in lookup and lookup[ticker][1] != f"{cik:010}":
            raise ValueError(f"Ambiguous CIK for {ticker}")
        lookup[ticker] = (item["title"], f"{cik:010}")
    return lookup


def filings(recent, now, days):
    fields = ("form", "accessionNumber", "filingDate", "acceptanceDateTime", "primaryDocument")
    for form, accession, filed, timestamp, name in zip(*(recent[k] for k in fields), strict=True):
        if form != "4":
            continue
        accepted = parse_time(timestamp)
        if (
            now - timedelta(days=days) <= accepted <= now
            and date.fromisoformat(filed) <= now.date()
        ):
            yield accession, filed, accepted, name


def capture(ticker, issuer, rows, checked, request, now, days, clock, aliases=None):
    cik = issuer[1]
    result = request(f"{SEC}submissions/CIK{cik}.json", json.load)
    if int(result["cik"]) != int(cik):
        raise ValueError("Wrong submissions issuer")
    for accession, filed, accepted, name in filings(result["filings"]["recent"], now, days):
        if accession in checked:
            continue
        link, raw = ownership_urls(cik, accession, name)
        xml = request(raw, bounded_xml)
        actual = ticker
        for candidate in aliases or ():
            try:
                ownership_document(xml, candidate, {"4"}, issuer_cik=cik)
                actual = candidate
                break
            except OtherIssuer:
                # Another company's Form 4 submitted by this issuer as a reporting owner.
                actual = None
                break
            except ValueError:
                continue
        if actual is None:
            continue
        observed = clock()
        if observed < accepted:
            raise ValueError("Filing observed before acceptance")
        parsed = list(
            parse_transaction_filing(
                xml, actual, accession, link, accepted, observed, issuer=issuer
            )
        )
        for row in parsed:
            row["filed"] = filed
        rows.extend(parsed)
        checked[accession] = dict(
            accession=accession,
            ticker=actual,
            issuer_cik=cik,
            accepted_at_utc=utc(accepted),
            filed=filed,
            first_observed_at_utc=utc(observed),
            source_url=link,
            matched_rows=len(parsed),
        )


def scan(selected, universe, request, now, days, checked, output=OUTPUT):
    groups = {}
    seen = {}
    for t in selected:
        groups.setdefault(universe[t][1], []).append(t)
    for a, r in checked.items():
        seen.setdefault(r["issuer_cik"], {})[a] = r

    def job(tickers):
        rows = []
        t = tickers[0]
        local = seen.get(universe[t][1], {}).copy()
        try:
            capture(
                t, universe[t], rows, local, request, now, days, lambda: datetime.now(UTC), tickers
            )
            error = None
        except SOURCE_ERRORS as exc:
            error = type(exc).__name__ + str(getattr(exc, "code", ""))
        return tickers, rows, local, error

    status = []
    added = 0
    with ThreadPoolExecutor(max_workers=5) as executor:
        for names, rows, local, error in executor.map(job, groups.values()):
            if rows:
                added += merge_records(output / "transactions.jsonl", rows)[0]
            checked.update(local)
            if error:
                print(f"{names[0]} incomplete ({error})", file=sys.stderr, flush=True)
            status.extend(dict(ticker=t, issue=error, asof=utc(now)) for t in names)
            if len(status) % 50 == 0:
                write_json_lines(output / "checked.jsonl", checked.values())
                print(len(status), "symbols processed", flush=True)
    write_json_lines(output / "checked.jsonl", checked.values())
    return added, status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    scope = parser.add_mutually_exclusive_group(required=True)
    scope.add_argument("--directory-only", action="store_true")
    scope.add_argument("--ticker", action="append", type=symbol)
    scope.add_argument("--all", action="store_true")
    parser.add_argument("--days", type=int, default=3)
    args = parser.parse_args()
    if args.days < 1:
        parser.error("Expected positive --days")
    sys.path.insert(0, str(ROOT.parent / "src"))
    from quantlab.data.providers import credentials

    agent = credentials().get("SEC_USER_AGENT")
    if not agent:
        parser.error("Configure SEC_USER_AGENT before collecting filings")

    gate = threading.Lock()

    def request(url, parse):
        with gate:
            time.sleep(0.25)
        return fetch(url, parse, user_agent=agent)[0]

    members = json.loads(MEMBERS.read_text(encoding="utf-8"))
    universe = resolve(members, request(DIRECTORY, json.load))
    missing = sorted(set(members) - set(universe))
    print(f"Matched {len(universe)} of {len(members)} symbols. Unmatched {missing}")
    OUTPUT.mkdir(exist_ok=True)
    with output_lock(OUTPUT):
        write_json_lines(
            OUTPUT / "issuers.jsonl",
            [dict(ticker=t, issuer=name, cik=cik) for t, (name, cik) in sorted(universe.items())],
        )
        if args.directory_only:
            return int(bool(missing))
        selected = sorted(set(args.ticker or universe))
        if set(selected) - set(universe):
            parser.error(f"Unmapped symbols {sorted(set(selected) - set(universe))}")
        checkpoint = OUTPUT / "checked.jsonl"
        checked = {}
        if checkpoint.exists():
            checked = {
                r["accession"]: r
                for r in map(json.loads, checkpoint.read_text(encoding="utf-8").splitlines())
            }
        now = datetime.now(UTC)
        failed = bool(args.all and missing)
        before = len(checked)
        added, status = scan(selected, universe, request, now, args.days, checked)
        if args.all:
            write_json_lines(OUTPUT / "coverage.jsonl", status)
        failed |= any(s["issue"] for s in status)
        print(f"{len(checked) - before} new filings checked, {added} new purchase or sale rows")
        return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
