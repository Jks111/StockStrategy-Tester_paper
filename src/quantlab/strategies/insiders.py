"""Public filing screens shared by the paper planner and shadow portfolio."""

import re
from collections import defaultdict
from datetime import date
from decimal import Decimal

from ..domain import instant

PULLBACK = "insider_pullback"
RECOVERY = "insider_distress_recovery"
NAMES = {PULLBACK: "Insider Pullback", RECOVERY: "Insider Distress Recovery"}
POOL = (RECOVERY, "mean_reversion", PULLBACK)
OFFSET = "Same-day sales offset the purchase"


def purchase(row):
    x = row["source_record"]
    owners = x["reporting_owners"]
    if x["form"] != "4" or x["transaction_code"] != "P" or x["ownership"] != "D":
        return False
    if len(owners) != 1 or not {"officer", "director"}.intersection(owners[0]["roles"]):
        return False
    if x["filing_indicates_10b5_1_plan"] is not False or x.get("equity_swap") not in ("0", "false"):
        return False
    if not re.search("common|ordinary", x["security"], re.I) or re.search(
        "preferred|option|warrant|unit|phantom", x["security"], re.I
    ):
        return False
    return (
        date.fromisoformat(x["transaction_date"]) <= date.fromisoformat(row["filed"])
        and Decimal(x["reported_value_usd"] or "0") > 0
    )


def screened_purchases(rows, asof):
    """Match shares, not dollars. A later disclosure cannot change an earlier decision."""
    seen = set()
    totals = defaultdict(Decimal)
    buys = []
    for row in rows:
        x = row["source_record"]
        if not instant(x["accepted_at_utc"]) <= instant(row["first_observed_at_utc"]) <= asof:
            continue
        if row["source_id"] in seen:
            continue
        seen.add(row["source_id"])
        owners = x["reporting_owners"]
        if x["form"] != "4" or x["ownership"] != "D" or len(owners) != 1:
            continue
        owner = " ".join(owners[0].get("name", "").casefold().split()) or x["accession"]
        security = " ".join(x["security"].casefold().split())
        key = x["issuer_cik"], owner, x["transaction_date"], security
        shares = Decimal(str(x.get("shares") or 0))
        if x["transaction_code"] == "S":
            totals[key] -= shares
        elif purchase(row):
            totals[key] += shares
            buys.append((row, key))
    for row, key in buys:
        yield row, bool(row["source_record"].get("shares") and totals[key] <= 0)
