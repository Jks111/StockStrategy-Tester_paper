"""A read-only relationship graph built from saved company research."""

import json
from collections import defaultdict
from itertools import combinations
from urllib.parse import urlsplit

COMPANIES = {
    "LMT": ("Lockheed Martin", "Lockheed Martin Corporation"),
    "NOC": ("Northrop Grumman", "Northrop Grumman Corporation"),
    "RTX": ("RTX", "RTX Corporation"),
}
RTX_BUSINESSES = "https://www.rtx.com/who-we-are/our-businesses"
LOCKHEED_BUSINESSES = "https://www.lockheedmartin.com/en-us/who-we-are.html"
BUSINESSES = (
    ("sikorsky", "Sikorsky", "LMT", "Subsidiary", LOCKHEED_BUSINESSES),
    ("aeronautics", "Lockheed Martin Aeronautics", "LMT", "Business area", LOCKHEED_BUSINESSES),
    ("northrop-systems", "Northrop Grumman Systems", "NOC", "Subsidiary",
     "https://www.sec.gov/Archives/edgar/data/1133421/000113342126000003/noc-12312025xex21.htm"),
    ("pratt-whitney", "Pratt & Whitney", "RTX", "Business segment", RTX_BUSINESSES),
    ("raytheon", "Raytheon", "RTX", "Business segment", RTX_BUSINESSES),
    ("collins", "Collins Aerospace", "RTX", "Business segment", RTX_BUSINESSES),
)
SOURCES = {
    "edgar": ("SEC EDGAR", "Financial statements and issuer filings", "https://www.sec.gov/edgar/search/"),
    "ownership": ("SEC Ownership", "Insider holdings and ownership disclosures", "https://www.sec.gov/files/form4.pdf"),
    "issuer": ("Investor Relations", "Company announcements and earnings releases", None),
    "federal": ("Federal Register", "Federal notices and regulatory disclosures", "https://www.federalregister.gov/"),
    "govinfo": ("GovInfo", "Official U.S. government publications", "https://www.govinfo.gov/"),
    "sam": ("SAM.gov", "U.S. federal procurement notices", "https://sam.gov/"),
    "usaspending": ("USAspending", "U.S. federal awards and obligations", "https://www.usaspending.gov/"),
    "gleif": ("GLEIF", "Legal entity identifiers", "https://www.gleif.org/"),
    "gao": ("GAO", "Government accountability and bid protests", "https://www.gao.gov/"),
    "finland": ("Finnish Government", "Government announcements", "https://valtioneuvosto.fi/en/frontpage"),
    "fmp": ("FMP Stock Grades", "Analyst rating changes", "https://site.financialmodelingprep.com/developer/docs/stable/grades"),
}
SOURCE_IDS = {
    "sec_edgar": "edgar", "sec_company_facts": "edgar", "sec_ownership": "ownership",
    "sec_form4": "ownership", "issuer_news": "issuer", "federal_register": "federal",
    "govinfo_foreign_sales": "govinfo", "sam": "sam", "usaspending": "usaspending",
    "usaspending_subaward": "usaspending", "gleif": "gleif", "gao_legal": "gao",
    "finnish_government": "finland", "fmp_stock_grades": "fmp",
}


def json_lines(path):
    try:
        with path.open(encoding="utf-8-sig") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except FileNotFoundError:
        return


def public_link(value):
    if isinstance(value, str) and value.startswith("https://"):
        try:
            url = urlsplit(value)
            if url.hostname and not url.username and not url.password:
                return value
        except ValueError:
            pass
    return None


def saved_evidence(root, ticker):
    for path in (root / "company_profiles" / "expanded" / f"{ticker}.txt",
                 root / "company_profiles" / f"{ticker}.txt"):
        yield from json_lines(path)


def contract_evidence(root):
    for row in json_lines(root / "forward_contract_test" / "candidates.txt"):
        ticker = row.get("summary", {}).get("ticker")
        for item in row.get("provenance", []):
            link = public_link(item.get("source_url"))
            if not link:
                continue
            host = urlsplit(link).hostname
            source = {"sam.gov": "sam", "www.sam.gov": "sam", "www.usaspending.gov": "usaspending"}.get(host)
            if source:
                yield {"ticker": ticker, "source": source, "source_url": link,
                       "source_record": {"filing_date": item.get("source_posted_at")}}


def network(root):
    nodes = {ticker: {"id": ticker, "kind": "company", "label": label, "name": name, "facts": {}}
             for ticker, (label, name) in COMPANIES.items()}
    edges = []
    source_links = defaultdict(dict)
    shared_records = defaultdict(dict)

    def add_evidence(row):
        ticker, source = row.get("ticker"), SOURCE_IDS.get(row.get("source"))
        link = public_link(row.get("source_url"))
        if ticker not in COMPANIES or not source or not link:
            return
        data = row.get("source_record") or {}
        stamp = (data.get("publication_date") or data.get("filing_date") or data.get("date")
                 or row.get("publication_date") or row.get("published_at_utc") or row.get("accepted_at_utc") or "")
        day = str(stamp)[:10]
        links = source_links[ticker, source]
        links[link] = max(day, links.get(link, ""))
        if source == "govinfo" and row.get("event_type") == "possible_foreign_sale":
            shared_records[link][ticker] = day

    for ticker in COMPANIES:
        for row in saved_evidence(root, ticker):
            if row.get("record_type") == "company_profile":
                backlog = (row.get("latest_reported_backlog") or {}).get("source_record", {})
                value = backlog.get("amount", {}).get("value")
                if isinstance(value, (int, float)):
                    nodes[ticker]["facts"].update(backlog_usd=value, backlog_period=backlog.get("period_end"))
            else:
                add_evidence(row)

    for file in (root / "public_evidence").glob("*.txt"):
        for row in json_lines(file):
            add_evidence(row)
    for row in contract_evidence(root):
        add_evidence(row)

    for (ticker, source), links in source_links.items():
        label, name, url = SOURCES[source]
        nodes[source] = {"id": source, "kind": "source", "label": label, "name": name, "url": url}
        ordered = sorted(links, key=links.get, reverse=True)
        edges.append({"from": ticker, "to": source, "kind": "evidence", "label": "Saved evidence",
                      "count": len(links), "url": ordered[0]})

    for identifier, name, parent, relation, link in BUSINESSES:
        nodes[identifier] = {"id": identifier, "kind": "business", "label": name,
                             "name": name, "url": link, "parent": parent}
        edges.append({"from": parent, "to": identifier, "kind": "corporate", "label": relation, "url": link})

    pairs = defaultdict(list)
    for link, tickers in shared_records.items():
        for pair in combinations(sorted(tickers), 2):
            pairs[pair].append((max(tickers[t] for t in pair), link))
    for (left, right), links in pairs.items():
        _, link = max(links)
        edges.append({"from": left, "to": right, "kind": "shared", "label": "Named in the same proposed sale",
                      "count": len(links), "url": link})

    latest = {}
    for row in json_lines(root / "forward_profile_test" / "enrollments.txt"):
        ticker = row.get("ticker")
        if ticker in COMPANIES and (ticker not in latest or row["registered_at_utc"] > latest[ticker]["registered_at_utc"]):
            latest[ticker] = row
    if latest:
        nodes["ITA"] = {"id": "ITA", "kind": "benchmark", "label": "ITA", "name": "Aerospace & Defense ETF"}
    for ticker, row in latest.items():
        score = (row.get("with_other_sources") or {}).get("score")
        if type(score) is int and 1 <= score <= 10:
            nodes[ticker]["facts"].update(profile_score=score, assessed_at=row["registered_at_utc"])
        edges.append({"from": ticker, "to": "ITA", "kind": "benchmark", "label": "Forward-test benchmark"})

    return {"nodes": list(nodes.values()), "edges": edges}
