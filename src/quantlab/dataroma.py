"""Collect a small attributed Dataroma excerpt and rate research usefulness."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from .errors import PublicError

SOURCE_URL = "https://www.dataroma.com/m/home.php"
TABLES = {"ins": ("Date Filed", "Stock", "Total Value $", "Price $"),
          "ins_sum": ("Stock", "Count", "Total Amount $")}
SAMPLE_SIZE = 5
PROMPT = (
    "Score each supplied ticker's insider-buy evidence for research usefulness from 1 to 10. "
    "Use only these public numerical summaries from Dataroma. Do not call tools. "
    "Give 1–3 for weak evidence, 4–6 for worthwhile leads, 7–8 for strong leads, and 9–10 "
    "for unusually strong, well-supported leads. These are small excerpts from two potentially "
    "overlapping lists. Counts are rows or source-reported buys, not distinct people. "
    "Holdings by tracked investors do not establish who placed the insider purchases. "
    "Never add the latest and three-month amounts or infer timing, valuation, motive, or a trade signal. "
    "Return one rating for each ticker, with a rationale under 200 characters."
)
RATING_FIELDS = {"ticker": {"type": "string"}, "score": {"type": "integer"}, "rationale": {"type": "string"}}
SCHEMA = {"type": "object", "required": ["ratings"], "additionalProperties": False, "properties": {
    "ratings": {"type": "array", "items": {"type": "object", "properties": RATING_FIELDS,
                "required": list(RATING_FIELDS), "additionalProperties": False}},
}}


class Homepage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.section = None
        self.row = None
        self.cell = None
        self.tables = {}

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            name = dict(attrs).get("id")
            if name in TABLES:
                self.section = name
                self.tables[name] = []
        elif self.section and tag == "tr":
            self.row = []
        elif self.row is not None and tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if len(self.tables[self.section]) <= SAMPLE_SIZE:
                self.tables[self.section].append(tuple(self.row))
            self.row = None
        elif tag == "table" and self.section:
            self.section = None


def stock(text):
    ticker, delimiter, name = text.partition(" - ")
    if not delimiter or not name or not re.fullmatch(r"[A-Z0-9][A-Z0-9.\-]{0,14}", ticker):
        raise PublicError("Unexpected Dataroma stock field")
    return {"ticker": ticker, "company": name[:120], "source_url": "https://www.dataroma.com/m/stock.php?sym=" + quote(ticker)}


def number(text):
    value = text.replace(",", "").removeprefix("$").strip()
    if not re.fullmatch(r"[0-9]{1,14}(?:\.[0-9]{1,4})?", value):
        raise PublicError("Unexpected Dataroma amount field")
    return value


def parse(html, observed):
    page = Homepage()
    page.feed(html)
    for section, header in TABLES.items():
        rows = page.tables.get(section, [])
        if len(rows) < 2 or rows[0] != header or any(len(row) != len(header) for row in rows):
            raise PublicError("Dataroma's insider lists were missing or their headers changed")
    today = observed.astimezone(ZoneInfo("America/New_York")).date()
    latest = []
    for filed, name, amount, price in page.tables["ins"][1:]:
        if filed == "Today":
            day = today
        elif re.fullmatch(r"\d{1,2} [A-Z][a-z]{2}", filed):
            day = datetime.strptime(f"{filed} {today.year}", "%d %b %Y").date()
            if day > today:
                day = day.replace(year=day.year - 1)
        else:
            raise PublicError("Unexpected Dataroma filing date")
        latest.append({**stock(name), "filed_date": day.isoformat(), "value_usd": number(amount), "price_usd": number(price)})
    quarter = [{**stock(name), "buy_count": int(number(count)), "value_usd": number(amount)}
               for name, count, amount in page.tables["ins_sum"][1:]]
    return {"latest": latest, "three_months": quarter}


def summaries(data):
    per_ticker = {}
    for row in data["latest"]:
        summary = per_ticker.setdefault(row["ticker"], {"ticker": row["ticker"], "latest": []})
        summary["latest"].append([row["filed_date"], row["value_usd"]])
    for row in data["three_months"]:
        summary = per_ticker.setdefault(row["ticker"], {"ticker": row["ticker"], "latest": []})
        summary["three_month_source_totals"] = {key: row[key] for key in ("buy_count", "value_usd")}
    for summary in per_ticker.values():
        rows = summary.pop("latest")
        if rows:
            summary["latest_sample"] = {"filed_through": max(day for day, _ in rows), "rows": len(rows),
                                       "value_usd": str(sum(Decimal(value) for _, value in rows))}
    return list(per_ticker.values())


def validate(value, companies):
    expected = {row["ticker"] for row in companies}
    ratings = value["ratings"]
    seen = set()
    for row in ratings:
        ticker, score, rationale = row["ticker"], row["score"], row["rationale"]
        if (ticker not in expected or ticker in seen or type(score) is not int or not 1 <= score <= 10
                or not isinstance(rationale, str) or not 1 <= len(rationale.strip()) <= 200):
            raise PublicError("Scoring returned an invalid rating")
        seen.add(ticker)
    if seen != expected:
        raise PublicError("Scoring did not return every company")
    return [{key: row[key] for key in RATING_FIELDS} for row in ratings]


def score_companies(companies):
    codex = shutil.which("codex")
    if not codex:
        raise PublicError("Codex CLI is missing. Install it and sign in with ChatGPT to score companies.")
    with tempfile.TemporaryDirectory(prefix="quantlab-dataroma-") as temp:
        folder = Path(temp)
        schema, output = folder / "ratings-schema.json", folder / "ratings.json"
        schema.write_text(json.dumps(SCHEMA), encoding="utf-8")
        command = [codex, "exec", "--ignore-user-config", "--ignore-rules", "--sandbox", "read-only",
                   "--disable", "shell_tool", "-c", 'web_search="disabled"',
                   "--skip-git-repo-check", "-C", temp, "--json", "--output-schema", str(schema),
                   "--output-last-message", str(output), "-"]
        prompt = PROMPT + "\nSource " + SOURCE_URL + "\n" + json.dumps(companies, separators=(",", ":"))
        try:
            result = subprocess.run(command, input=prompt, encoding="utf-8", errors="replace",
                                    capture_output=True, timeout=180, check=False)
        except subprocess.TimeoutExpired:
            raise PublicError("Scoring timed out. The Dataroma excerpt is saved; retry from the page.") from None
        if result.returncode or not output.is_file():
            raise PublicError("Codex scoring failed. Check the ChatGPT sign-in or model limits and retry.")
        thread = next((json.loads(line).get("thread_id") for line in result.stdout.splitlines()
                       if line.startswith('{"type":"thread.started"')), None)
        return validate(json.loads(output.read_text(encoding="utf-8")), companies), thread


def saved(root):
    path = root / "dataroma.txt"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save(root, state):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete=False) as stream:
        temp = stream.name
        json.dump(state, stream, ensure_ascii=True)
    try:
        os.replace(temp, root / "dataroma.txt")
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def refresh(root, progress):
    with urlopen(Request(SOURCE_URL, headers={"User-Agent": "QuantLab research collector/1.0"}), timeout=20) as response:
        html = response.read(2_000_001)
    if len(html) > 2_000_000:
        raise PublicError("Dataroma homepage exceeded the expected size")
    observed = datetime.now(UTC)
    data = parse(html.decode("utf-8"), observed)
    companies = summaries(data)
    fingerprint = hashlib.sha256(json.dumps(companies, sort_keys=True).encode()).hexdigest()
    previous = saved(root) or {}
    state = {**data, "source_url": SOURCE_URL, "first_observed_at_utc": observed.isoformat(timespec="seconds"),
             "fingerprint": fingerprint, "ratings": [], "sent_summaries": companies}
    if previous.get("fingerprint") == fingerprint:
        state = {**previous, **data}
    state["last_checked_at_utc"] = observed.isoformat(timespec="seconds")
    save(root, state)
    progress(1)
    if not state["ratings"]:
        ratings, thread = score_companies(companies)
        state.update(ratings=ratings, scoring_thread_id=thread, scored_at_utc=datetime.now(UTC).isoformat(timespec="seconds"))
        save(root, state)
    progress(2)
    return {"companies": len(companies), "rated": len(state["ratings"])}
