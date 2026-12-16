"""Build and query a local catalog from the collectors' JSON Lines files."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from html import unescape

from .company_network import COMPANIES, public_link

INPUTS = (
    "usaspending/*.txt", "contract_announcements/*.txt", "company_evidence/company_summaries.txt",
    "insider_evidence/insider_transactions.txt", "public_evidence/*.txt",
    "company_profiles/expanded/*.txt", "market_news/*.txt",
)
SOURCES = {
    "usaspending": "USAspending", "sam": "SAM.gov", "defense": "Defense announcements", "nasa": "NASA",
    "sec_edgar": "SEC EDGAR", "sec_company_facts": "SEC EDGAR", "sec_ownership": "SEC ownership",
    "sec_form4": "SEC ownership", "issuer_news": "Investor relations", "gleif": "GLEIF",
    "govinfo_foreign_sales": "GovInfo", "federal_register": "Federal Register", "gao_legal": "GAO",
    "finnish_government": "Finnish Government", "usaspending_subaward": "USAspending subawards",
    "fed": "Federal Reserve", "gdelt": "GDELT", "fmp_stock_grades": "FMP Stock Grades",
}
RECIPIENTS = {re.sub(r"[^A-Z0-9]", "", name.upper()): ticker
              for ticker, names in COMPANIES.items() for name in names}
RECIPIENTS.update({"NORTHROPGRUMMANSYSTEMSCORPORATION": "NOC", "RAYTHEONCOMPANY": "RTX",
                   "LOCKHEEDMARTINCORP": "LMT", "RTXCORP": "RTX"})
PAGE_SIZE = 25


def clean_text(value, limit=400):
    if not isinstance(value, str):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", value)).split())[:limit].rstrip()


def iso_day(value):
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10]).isoformat()
        except ValueError:
            pass
    return ""


def usd(value):
    try:
        amount = Decimal(str(value).replace(",", "").replace("$", "").strip())
        if amount.is_finite() and abs(amount) < Decimal("1e18"):
            return format(amount, "f")
    except InvalidOperation:
        pass
    return None


def normalize(row, file, line):
    if not isinstance(row, dict) or not isinstance(row.get("source_record"), dict):
        return None  # Expanded-profile snapshot headers are index metadata.
    data = row["source_record"]
    code = row.get("source") or ("usaspending" if row.get("transaction_key") else None)
    if code not in SOURCES:
        return None
    origin = public_link(row.get("source_url"))
    key = row.get("transaction_key") or row.get("source_id") or row.get("version_sha256") or origin
    if not key:
        raise ValueError("Missing source identity")
    recipient = clean_text(data.get("Recipient Name") or data.get("Awardee") or data.get("subrecipient"), 160)
    ticker = clean_text(row.get("ticker"), 16).upper()
    if not ticker:
        ticker = RECIPIENTS.get(re.sub(r"[^A-Z0-9]", "", recipient.upper()), "")
    source = SOURCES[code]
    kind = row.get("event_type") or {
        "usaspending": "contract_transaction", "sam": "award_notice", "defense": "contract_announcement",
        "nasa": "contract_announcement", "gleif": "entity_identity",
    }.get(code, "market_news")
    if code == "sec_edgar" and kind == "periodic_report":
        kind = "financial_report"
    if kind == "financial_report" and data.get("accession"):
        key = data["accession"]
    dates = (
        ("Action", row.get("action_date") or data.get("Action Date")),
        ("Reported award", row.get("award_date") or data.get("AwardDate")),
        ("Transaction", data.get("transaction_date")),
        ("Event", row.get("event_date") or data.get("event_date")),
        ("Filed", data.get("accepted_at_utc") or data.get("filing_date")),
        ("Published", row.get("published_at_utc") or data.get("publication_date")),
        ("Posted", row.get("posted_at_source") or data.get("PostedDate")),
        ("Period end", data.get("period_end") or data.get("report_date")),
    )
    observed = clean_text(row.get("first_observed_at_utc"), 40)
    date_label, day = next(((label, day) for label, value in dates if (day := iso_day(value))),
                           ("First observed", iso_day(observed)))
    # A reported award date can be in the future. Sort by release or posting when known.
    sort_day = next((released for label, value in dates if label in {"Filed", "Published", "Posted"}
                     and (released := iso_day(value))), None)
    if sort_day is None:
        sort_day = min(day, iso_day(observed)) if day and iso_day(observed) else day
    title = clean_text(data.get("headline") or data.get("title") or data.get("Title"), 150)
    summary = clean_text(data.get("brief") or data.get("description") or data.get("Transaction Description"))
    if not summary and code == "gdelt":
        summary = " · ".join(filter(None, (clean_text(data.get("actor_1")), clean_text(data.get("actor_2")))))
    if not title:
        title = " · ".join(filter(None, (data.get("form"), kind.replace("_", " ").capitalize(), recipient or ticker)))
    amount = amount_label = None
    for label, raw in (
        ("Transaction obligation", data.get("Transaction Amount")), ("Reported award amount", data.get("Award$")),
        ("Subaward amount", data.get("subaward_amount_usd")), ("Reported transaction value", data.get("reported_value_usd")),
        ("Reported backlog", (data.get("amount") or {}).get("value") if kind == "backlog" else None),
    ):
        if (amount := usd(raw)) is not None:
            amount_label = label
            break
    identity = json.dumps([source, ticker, kind, key], ensure_ascii=True)
    details = {
        "source_url": origin, "source_id": key, "version_sha256": row.get("version_sha256"),
        "raw_file": file, "raw_line": line, "first_observed_at_utc": observed or None,
        "published_at_utc": row.get("published_at_utc"), "posted_at_source": row.get("posted_at_source"),
        "publication_date": data.get("publication_date"), "accepted_at_utc": data.get("accepted_at_utc"),
        "source_fields": data,
    }
    return {
        "id": hashlib.sha256(identity.encode()).hexdigest()[:32], "source": source, "kind": kind,
        "ticker": ticker, "date": day, "date_label": date_label if day else "", "sort_date": sort_day, "title": title,
        "summary": summary, "party": recipient or clean_text(row.get("issuer"), 160),
        "amount_usd": amount, "amount_label": amount_label, "details": details,
    }


def rebuild(root):
    database = root / "research_catalog.sqlite"
    columns = ("id", "source", "kind", "ticker", "date", "title", "observed", "body")
    skipped = duplicates = count = 0
    with closing(sqlite3.connect(database, timeout=20)) as conn, conn:
        conn.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, source TEXT, kind TEXT, ticker TEXT, date TEXT, title TEXT, observed TEXT, body TEXT)")
        conn.execute("CREATE INDEX IF NOT EXISTS by_record_date ON records (date DESC, id)")
        conn.execute("CREATE TABLE IF NOT EXISTS catalog (body TEXT)")
        conn.execute("DELETE FROM records")
        for pattern in INPUTS:
            for path in sorted(root.glob(pattern)):
                file = path.relative_to(root).as_posix()
                with path.open(encoding="utf-8-sig", errors="replace") as stream:
                    for number, line in enumerate(stream, 1):
                        if not line.strip():
                            continue
                        try:
                            row = normalize(json.loads(line), file, number)
                            if row is None:
                                continue
                            body = json.dumps(row, allow_nan=False, ensure_ascii=True)
                        except (ValueError, TypeError, AttributeError):
                            skipped += 1
                            continue
                        count += 1
                        row.update(observed=row["details"]["first_observed_at_utc"] or "", body=body)
                        row["date"] = row["sort_date"]
                        conn.execute(
                            f"INSERT INTO records ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) "
                            "ON CONFLICT(id) DO UPDATE SET source=excluded.source, kind=excluded.kind, ticker=excluded.ticker, "
                            "date=excluded.date, title=excluded.title, observed=excluded.observed, body=excluded.body "
                            "WHERE excluded.observed > records.observed",
                            tuple(row[col] for col in columns),
                        )
        total = conn.execute("SELECT count(*) FROM records").fetchone()[0]
        duplicates = count - total
        metadata = {"records": total, "duplicates": duplicates, "skipped": skipped,
                    "cleaned_at_utc": datetime.now(UTC).isoformat(timespec="seconds")}
        conn.execute("DELETE FROM catalog")
        conn.execute("INSERT INTO catalog VALUES (?)", (json.dumps(metadata),))
    return metadata


def browse(root, filters):
    result = {"metadata": None, "facets": {}, "rows": [], "total": 0, "page": 1, "page_size": PAGE_SIZE}
    database = root / "research_catalog.sqlite"
    if not database.is_file():
        return result
    clauses, params = [], []
    for field in ("source", "kind", "ticker"):
        if filters.get(field):
            clauses.append(f"{field} = ?")
            params.append(filters[field])
    if filters.get("q"):
        clauses.append("instr(lower(body), lower(?)) > 0")
        params.append(filters["q"][:160])
    bounds = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(sqlite3.connect(database, timeout=10)) as conn:
        conn.execute("BEGIN")
        try:
            meta = conn.execute("SELECT body FROM catalog").fetchone()
        except sqlite3.OperationalError as error:
            if "no such table" not in str(error):
                raise
            return result
        result["metadata"] = json.loads(meta[0]) if meta else None
        result["facets"] = {field: [value for (value,) in conn.execute(
            f"SELECT DISTINCT {field} FROM records WHERE {field} <> '' ORDER BY {field}")]
            for field in ("source", "kind", "ticker")}
        result["total"] = conn.execute("SELECT count(*) FROM records" + bounds, params).fetchone()[0]
        result["page"] = max(1, min(int(filters.get("page", "1")), (result["total"] + PAGE_SIZE - 1) // PAGE_SIZE))
        offset = (result["page"] - 1) * PAGE_SIZE
        result["rows"] = [json.loads(body) for (body,) in conn.execute(
            "SELECT body FROM records" + bounds + " ORDER BY date DESC, id LIMIT ? OFFSET ?", [*params, PAGE_SIZE, offset])]
    return result
