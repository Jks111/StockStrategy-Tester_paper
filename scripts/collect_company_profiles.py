"""Build source-linked company profiles as plain-text JSON Lines without model calls."""

import argparse
import json
import os
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode

from collect_company_evidence import AGENT, METRICS, SEC, SOURCE_ERRORS, WATCHLIST, parse_time
from collect_contract_announcements import fetch, record, utc
from collect_insider_transactions import (
    bounded_xml,
    ownership_document,
    ownership_urls,
    reporting_owners,
)
from collect_usaspending import output_lock, write_json_lines
from score_contract_events import ROOT, money, read_lines

OUTPUT = ROOT / "company_profiles" / "expanded"
REPORTS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
OWNERSHIP = {"3", "3/A", "4", "4/A", "5", "5/A"}
FMP = "https://financialmodelingprep.com/stable/grades"
FMP_DOCS = "https://site.financialmodelingprep.com/developer/docs/stable/grades"
BACKLOG_TAG = "RevenueRemainingPerformanceObligation"

FLOW_METRICS = {
    **METRICS,
    "operating_income": (("OperatingIncomeLoss",), "USD"),
    "operating_cash_flow": (("NetCashProvidedByUsedInOperatingActivities",), "USD"),
    "investing_cash_flow": (("NetCashProvidedByUsedInInvestingActivities",), "USD"),
    "financing_cash_flow": (("NetCashProvidedByUsedInFinancingActivities",), "USD"),
    "capital_expenditures": (("PaymentsToAcquirePropertyPlantAndEquipment",
                             "PaymentsToAcquireProductiveAssets"), "USD"),
    "share_repurchases": (("PaymentsForRepurchaseOfCommonStock",
                           "PaymentsForRepurchaseOfEquity"), "USD"),
    "dividends_paid": (("PaymentsOfDividendsCommonStock", "PaymentsOfDividends"), "USD"),
}
BALANCE_METRICS = {
    "assets": (("Assets",), "USD"),
    "liabilities": (("Liabilities",), "USD"),
    "shareholders_equity": (("StockholdersEquity",), "USD"),
    "cash_and_equivalents": (("CashAndCashEquivalentsAtCarryingValue",), "USD"),
    "current_portion_of_long_term_debt": (("LongTermDebtCurrent",
                                            "LongTermDebtAndFinanceLeaseObligationsCurrent"), "USD"),
    "noncurrent_long_term_debt": (("LongTermDebtNoncurrent",
                                    "LongTermDebtAndFinanceLeaseObligationsNoncurrent"), "USD"),
    "balance_sheet_common_shares_outstanding": (("CommonStockSharesOutstanding",), "shares"),
    "backlog": ((BACKLOG_TAG,), "USD"),
}


@dataclass(frozen=True)
class Filing:
    form: str
    accession: str
    filed: str
    accepted: str | None
    period_end: str
    document: str

    def link(self, cik):
        directory = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{self.accession.replace('-', '')}/"
        return directory + quote(self.document, safe="/") if self.document else directory


def filings_from(columns):
    keys = ("form", "accessionNumber", "filingDate", "acceptanceDateTime", "reportDate", "primaryDocument")
    for form, accession, filed, accepted, end, document in zip(*(columns[k] for k in keys), strict=True):
        if form in REPORTS | OWNERSHIP:
            yield Filing(form, accession, filed, utc(parse_time(accepted)) if accepted else None, end, document)


def sec_filings(cik, since, agent):
    url = f"{SEC}submissions/CIK{cik}.json"
    data, _ = fetch(url, json.load, user_agent=agent)
    submissions = data["filings"]
    filings = {filing.accession: filing for filing in filings_from(submissions["recent"])}
    for archive in submissions["files"]:
        if archive["filingTo"] >= since:
            archive_url = SEC + "submissions/" + quote(archive["name"], safe="")
            history, _ = fetch(archive_url, json.load, user_agent=agent)
            for filing in filings_from(history):
                filings.setdefault(filing.accession, filing)
    return sorted(filings.values(), key=lambda filing: (filing.filed, filing.accepted or "", filing.accession))


def period_kind(value, filing):
    if value["end"] != filing.period_end:
        return None
    if "start" not in value:
        return "period_end"
    days = (date.fromisoformat(value["end"]) - date.fromisoformat(value["start"])).days + 1
    if filing.form.startswith("10-K"):
        return "fiscal_year" if 330 <= days <= 400 else None
    if 75 <= days <= 110:
        return "quarter"
    if 165 <= days <= 200 or 250 <= days <= 290:
        return "fiscal_year_to_date"
    return None


def financial_facts(facts, filings):
    results = defaultdict(lambda: defaultdict(dict))
    for group, specs in (("flow", FLOW_METRICS), ("balance", BALANCE_METRICS)):
        for metric, (tags, unit) in specs.items():
            for tag in tags:
                values = facts["us-gaap"].get(tag, {}).get("units", {}).get(unit, ())
                for value in values:
                    accession = value["accn"]
                    if accession not in filings:
                        continue
                    kind = period_kind(value, filings[accession])
                    if kind is None or (kind == "period_end") != (group == "balance"):
                        continue
                    results[accession][kind].setdefault(metric, {
                        "concept": f"us-gaap:{tag}", "unit": unit, "value": value["val"],
                        "period_start": value.get("start"), "period_end": value["end"],
                    })
    share_tag = "EntityCommonStockSharesOutstanding"
    shares = facts.get("dei", {}).get(share_tag, {}).get("units", {}).get("shares", ())
    for value in sorted(shares, key=lambda item: item["end"]):
        filing = filings.get(value["accn"])
        if filing and filing.period_end <= value["end"] <= filing.filed:
            results[filing.accession]["cover_page"]["issuer_common_shares_outstanding"] = {
                "concept": f"dei:{share_tag}", "unit": "shares", "value": value["val"],
                "period_end": value["end"],
            }
    return results


def profile_record(ticker, source, source_id, source_url, kind, data, observed):
    return record(source, source_id, source_url, data, ticker=ticker, event_type=kind,
                  published_at_utc=None, first_observed_at_utc=utc(observed))


def finance_records(ticker, cik, filings, since, agent):
    url = f"{SEC}api/xbrl/companyfacts/CIK{cik}.json"
    data, _ = fetch(url, json.load, user_agent=agent)
    observed = datetime.now(UTC)
    reports = {f.accession: f for f in filings if f.form in REPORTS and since <= f.period_end <= f.filed}
    for accession, metrics in financial_facts(data["facts"], reports).items():
        filing = reports[accession]
        common = {"accession": accession, "form": filing.form, "period_end": filing.period_end,
                  "filing_date": filing.filed, "accepted_at_utc": filing.accepted,
                  "company_facts_url": url}
        backlog = metrics.get("period_end", {}).pop("backlog", None)
        if any(metrics.values()):
            yield profile_record(ticker, "sec_company_facts", accession, filing.link(cik),
                                 "financial_report", {**common, "metrics": dict(metrics)}, observed)
        if backlog is not None:
            yield profile_record(ticker, "sec_company_facts", accession, filing.link(cik),
                                 "backlog", {**common, "amount": backlog}, observed)


def ownership_balances(doc):
    tags = ("nonDerivativeHolding", "nonDerivativeTransaction")
    for tag in tags:
        for entry in doc.findall(f"nonDerivativeTable/{tag}"):
            balance = money(entry.findtext("postTransactionAmounts/sharesOwnedFollowingTransaction/value"))
            security = entry.findtext("securityTitle/value", "").strip()
            if balance is None or balance < 0 or not security:
                continue
            yield {
                "security": security,
                "ownership": entry.findtext("ownershipNature/directOrIndirectOwnership/value"),
                "nature_of_ownership": entry.findtext("ownershipNature/natureOfOwnership/value"),
                "transaction_date": entry.findtext("transactionDate/value"),
                "transaction_code": entry.findtext("transactionCoding/transactionCode"),
                "reported_shares_owned": format(balance, "f"),
            }


def ownership_record(ticker, cik, filing, agent):
    url, raw_url = ownership_urls(cik, filing.accession, filing.document)
    xml, _ = fetch(raw_url, bounded_xml, user_agent=agent)
    observed = datetime.now(UTC)
    doc = ownership_document(xml, ticker, {filing.form})
    owners = [dict(owner, cik=element.findtext("reportingOwnerId/rptOwnerCik"))
              for owner, element in zip(reporting_owners(doc), doc.findall("reportingOwner"), strict=True)]
    payload = {"accession": filing.accession, "form": filing.form, "filing_date": filing.filed,
               "accepted_at_utc": filing.accepted, "period_of_report": doc.findtext("periodOfReport") or None,
               "reporting_owners": owners, "holdings": list(ownership_balances(doc)), "raw_xml_url": raw_url}
    return profile_record(ticker, "sec_ownership", filing.accession, url, "insider_holdings", payload, observed)


def analyst_records(ticker, data, observed):
    if not isinstance(data, list):
        raise ValueError("Unexpected stock grades response")
    for source in data:
        if source["symbol"] != ticker:
            raise ValueError("Unexpected ticker in stock grades response")
        day = date.fromisoformat(source["date"])
        previous, current = source["previousGrade"], source["newGrade"]
        action, firm = source["action"], source["gradingCompany"]
        if day > observed.date() or (previous == current and action.casefold() not in ("upgrade", "downgrade")):
            continue
        payload = {"date": day.isoformat(), "firm": firm, "previous_grade": previous,
                   "new_grade": current, "action": action}
        source_id = f"{ticker}:{day}:{firm}:{action}:{previous}:{current}"
        yield profile_record(ticker, "fmp_stock_grades", source_id, FMP + "?symbol=" + ticker,
                             "analyst_rating_change", payload, observed)


def collect_analysts(ticker, key):
    if not key:
        return [], {"status": "unavailable_without_provider_key", "source_url": FMP_DOCS}
    try:
        url = FMP + "?" + urlencode({"symbol": ticker, "apikey": key})
        data, _ = fetch(url, json.load, user_agent=AGENT)
        rows = list(analyst_records(ticker, data, datetime.now(UTC)))
    except HTTPError as error:
        return [], {"status": "provider_http_error", "http_status": error.code, "source_url": FMP_DOCS}
    except SOURCE_ERRORS:
        return [], {"status": "provider_unavailable_or_invalid_response", "source_url": FMP_DOCS}
    return rows, {"status": "received", "changes_in_response": len(rows), "source_url": FMP_DOCS}


def direct_holdings(rows):
    """Show the latest direct common-share disclosure per owner, preserving ties in that filing."""
    latest = {}
    for row in rows:
        info = row["source_record"]
        owners = info["reporting_owners"]
        if len(owners) != 1 or not owners[0]["cik"]:
            continue
        owner = owners[0]
        for holding in info["holdings"]:
            security = holding["security"].casefold()
            if holding["ownership"] != "D" or "common stock" not in security:
                continue
            day = holding["transaction_date"] or info["period_of_report"]
            if not day:
                continue
            key = owner["cik"], security
            order = day, info["accepted_at_utc"] or info["filing_date"], info["accession"]
            if key not in latest or order > latest[key][0]:
                latest[key] = order, {
                    "owner": owner, "security": holding["security"], "position_date": day,
                    "accepted_at_utc": info["accepted_at_utc"], "first_observed_at_utc": row["first_observed_at_utc"],
                    "reported_share_balances": [], "source_url": row["source_url"],
                }
            if order == latest[key][0]:
                amounts = latest[key][1]["reported_share_balances"]
                if holding["reported_shares_owned"] not in amounts:
                    amounts.append(holding["reported_shares_owned"])
    return [snapshot for _, snapshot in sorted(latest.values(), key=lambda item: item[0], reverse=True)]


def build_profile(path, ticker, years, ownership_days, key, agent, now):
    issuer, cik, _ = WATCHLIST[ticker]
    stored = {row["version_sha256"]: row for row in read_lines(path) if "version_sha256" in row}
    start = (now.date() - timedelta(days=366 * years)).isoformat()
    ownership_start = (now.date() - timedelta(days=ownership_days)).isoformat()
    sources = {}
    filings = None
    try:
        filings = [f for f in sec_filings(cik, min(start, ownership_start), agent) if f.filed <= now.date().isoformat()]
        reports = list(finance_records(ticker, cik, filings, start, agent))
        sources["financial_history"] = {"status": "received" if reports else "no_reports_in_response"}
    except SOURCE_ERRORS as error:
        print(f"{ticker} SEC financial history: {error}", file=sys.stderr)
        reports = []
        sources["financial_history"] = {"status": "unavailable"}

    holdings = []
    blocked = []
    checked = {r["source_id"] for r in stored.values() if r["event_type"] == "insider_holdings"}
    for filing in filings or ():
        if filing.form not in OWNERSHIP or filing.filed < ownership_start or filing.accession in checked:
            continue
        try:
            holdings.append(ownership_record(ticker, cik, filing, agent))
        except SOURCE_ERRORS as error:
            print(f"{ticker} SEC ownership {filing.accession}: {error}", file=sys.stderr)
            blocked.append(filing.accession)
        finally:
            time.sleep(0.2)
    sources["insider_holdings"] = {
        "status": "unavailable" if filings is None else "partial" if blocked else "received",
        "failed_filing_accessions": blocked,
    }
    analysts, sources["analyst_rating_changes"] = collect_analysts(ticker, key)
    new = len(stored)
    for row in [*reports, *holdings, *analysts]:
        stored.setdefault(row["version_sha256"], row)
    new = len(stored) - new
    groups = defaultdict(list)
    for row in stored.values():
        groups[row["event_type"]].append(row)
    for kind, rows in groups.items():
        date_field = {"financial_report": "period_end", "backlog": "period_end",
                      "analyst_rating_change": "date", "insider_holdings": "filing_date"}[kind]
        rows.sort(key=lambda r: (r["source_record"][date_field],
                                 r["source_record"].get("accepted_at_utc") or "",
                                 r["first_observed_at_utc"]), reverse=True)
    backlog = groups["backlog"][0] if groups["backlog"] else None
    profile = {
        "record_type": "company_profile", "ticker": ticker, "issuer": issuer, "sec_cik": cik,
        "generated_at_utc": utc(datetime.now(UTC)), "requested_financial_periods_from": start,
        "requested_ownership_filings_from": ownership_start, "sources": sources,
        "counts": {kind: len(rows) for kind, rows in groups.items()}, "latest_reported_backlog": backlog,
        "latest_reported_direct_common_share_balances": direct_holdings(groups["insider_holdings"]),
    }
    write_json_lines(path, (profile, *(row for rows in groups.values() for row in rows)))
    return new, profile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", action="append", choices=WATCHLIST)
    parser.add_argument("--years", type=int, default=5)
    parser.add_argument("--ownership-days", type=int, default=365)
    parser.add_argument("--sec-contact", help="Operator contact appended to the SEC User-Agent")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if not 1 <= args.years <= 20 or not 1 <= args.ownership_days <= 730:
        parser.error("Choose 1–20 financial years and 1–730 ownership days")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    key = os.environ.get("FMP_API_KEY")
    agent = f"{AGENT} {args.sec_contact}" if args.sec_contact else AGENT
    failed = False
    now = datetime.now(UTC)
    try:
        with output_lock(args.output_dir):
            for ticker in dict.fromkeys(args.ticker or WATCHLIST):
                path = args.output_dir / f"{ticker}.txt"
                new, profile = build_profile(path, ticker, args.years, args.ownership_days, key, agent, now)
                statuses = profile["sources"]
                failed |= any(statuses[name]["status"] != "received"
                              for name in ("financial_history", "insider_holdings"))
                failed |= bool(key and statuses["analyst_rating_changes"]["status"] != "received")
                print(f"{ticker}: {new} new, {sum(profile['counts'].values())} source records, {path}")
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"Profile collection failed: {error}\n")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
