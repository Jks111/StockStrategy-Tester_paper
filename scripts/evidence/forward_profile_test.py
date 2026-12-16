"""Score expanded company profiles and test the frozen snapshots prospectively."""

import argparse
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect_usaspending import merge_records, output_lock, write_json_lines
from forward_contract_test import (
    CONTEXT_DAYS,
    MAX_BATCH_AGE,
    TICKERS,
    buy,
    entry_window,
    load_scores,
    measure,
    time_utc,
)
from score_contract_events import ROOT, digest, read_lines

PROFILES = ROOT / "company_profiles" / "expanded"
OUTPUT = ROOT / "forward_profile_test"
HOLDINGS_TRADES = ROOT / "insider_evidence" / "filing_summaries.txt"
FINANCIAL_METRICS = ("revenue", "operating_income", "diluted_eps", "operating_cash_flow", "capital_expenditures")


def reference(row):
    data = row["source_record"]
    return {"source_id": row["source_id"], "source_url": row["source_url"],
            "version_sha256": row["version_sha256"], "accepted_at_utc": data["accepted_at_utc"],
            "first_observed_at_utc": row["first_observed_at_utc"]}


def available(row, now):
    accepted = row["source_record"].get("accepted_at_utc")
    return bool(accepted and time_utc(accepted) <= time_utc(row["first_observed_at_utc"]) <= now)


def year_ago(latest, rows):
    end = date.fromisoformat(latest["source_record"]["period_end"])
    return next((row for row in rows
                 if 350 <= (end - date.fromisoformat(row["source_record"]["period_end"])).days <= 380), None)


def financial_summary(ticker, rows):
    reports, backlog = ([r for r in rows if r["event_type"] == kind]
                        for kind in ("financial_report", "backlog"))
    if not reports:
        return None
    current = reports[0]
    data = current["source_record"]
    prior = year_ago(current, reports[1:])
    current_backlog = next((row for row in backlog if row["source_id"] == current["source_id"]), None)
    previous_backlog = next((r for r in backlog if r["source_record"]["period_end"] < data["period_end"]), None)
    prior_backlog = year_ago(current, backlog)
    references = [reference(r) for r in (current, prior, current_backlog, previous_backlog, prior_backlog) if r]
    metrics = {}
    for group in ("quarter", "fiscal_year", "fiscal_year_to_date"):
        values = data["metrics"].get(group, {})
        past_values = prior["source_record"]["metrics"].get(group, {}) if prior else {}
        changes = {key: {"value": values[key]["value"], "unit": values[key]["unit"],
                         "year_ago": past_values[key]["value"] if key in past_values else None}
                   for key in FINANCIAL_METRICS if key in values}
        if changes:
            metrics[group] = changes
    comparison = {
        name: {"value_usd": r["source_record"]["amount"]["value"],
               "period_end": r["source_record"]["period_end"]}
        for name, r in (("latest", current_backlog), ("prior_period", previous_backlog), ("year_ago", prior_backlog))
        if r
    }
    return finding(ticker, "profile_fundamentals", references, {
        "period_end": data["period_end"], "form": data["form"], "metrics": metrics,
        "reported_backlog_remaining_performance_obligations": comparison,
    })


def holdings_summary(ticker, rows, trades, now):
    recent = []
    for row in rows:
        if row["event_type"] != "insider_holdings":
            continue
        info = row["source_record"]
        if time_utc(info["accepted_at_utc"]) < now - timedelta(days=CONTEXT_DAYS):
            continue
        changes = [item for item in info["holdings"] if item["transaction_code"] and item["ownership"] == "D"]
        if changes:
            recent.append((row, changes))
    main = recent[:1]
    sale_or_purchase = next(((row, changes) for row, changes in recent[1:]
                             if any(item["transaction_code"] in ("P", "S") for item in changes)), None)
    if (sale_or_purchase and main and
            not any(item["transaction_code"] in ("P", "S") for item in main[0][1])):
        main.append(sale_or_purchase)
    if not main:
        return None
    disclosures, references = [], []
    for row, changes in main:
        data = row["source_record"]
        identifier = row["source_id"]
        references.append(reference(row))
        trade = trades.get(identifier)
        trade_facts = trade["source_record"] if trade else {}
        if trade:
            references.append(reference(trade))
        disclosures.append({
            "accession": identifier, "filing_date": data["filing_date"], "form": data["form"],
            "reporting_owners": [{"name": owner["name"], "roles": owner["roles"],
                                  "officer_title": owner["officer_title"]} for owner in data["reporting_owners"]],
            "direct_balances_as_reported": changes[:6], "direct_rows_omitted": max(0, len(changes) - 6),
            "filing_indicates_10b5_1_plan": trade_facts.get("filing_indicates_10b5_1_plan"),
            "p_or_s_transactions": trade_facts.get("transactions", [])[:6],
        })
    return finding(ticker, "profile_insider_holdings", references, {
        "scope": "Selected direct holdings disclosures. Balances concern the specified security and account.",
        "covered_accessions": [row["accession"] for row in disclosures], "disclosures": disclosures,
    })


def finding(ticker, kind, references, summary):
    identifier = digest([ticker, kind, [r["version_sha256"] for r in references], summary])
    return {"event_id": f"{ticker}:{kind}:{identifier[:16]}", "ticker": ticker, "kind": kind,
            "sources": references, "summary": summary}


def candidates(profile_dir, now):
    trades = {row["source_id"]: row for row in read_lines(HOLDINGS_TRADES) if available(row, now)}
    for ticker in TICKERS:
        rows = [row for row in read_lines(profile_dir / f"{ticker}.txt", required=True)
                if "source_record" in row and available(row, now)]
        financial = financial_summary(ticker, rows)
        holdings = holdings_summary(ticker, rows, trades, now)
        findings = [item for item in (financial, holdings) if item is not None]
        if not financial or not holdings:
            continue
        key = digest([item["event_id"] for item in findings])
        event = f"{ticker}:profile_snapshot:{key[:16]}"
        yield {"event_id": event, "version_sha256": key, "ticker": ticker,
               "frozen_at_utc": now.isoformat(), "findings": findings}


def scoring_rows(pending):
    for row in pending:
        for item in row["findings"]:
            yield {**item, "as_of_utc": row["frozen_at_utc"]}
        yield {"event_id": row["event_id"], "ticker": row["ticker"], "kind": "combined_profile",
               "as_of_utc": row["frozen_at_utc"], "finding_ids": [item["event_id"] for item in row["findings"]]}


def pending_candidates(directory, now):
    enrolled = {row["event_id"] for row in read_lines(directory / "enrollments.txt")}
    return [row for row in read_lines(directory / "candidates.txt") if row["event_id"] not in enrolled
            and timedelta(0) <= now - time_utc(row["frozen_at_utc"]) <= MAX_BATCH_AGE]


def prepare(directory, profiles, now):
    added, _ = merge_records(directory / "candidates.txt", candidates(profiles, now))
    pending = pending_candidates(directory, now)
    write_json_lines(directory / "scoring_packet.txt", scoring_rows(pending))
    print(f"{added} new snapshots frozen, {len(pending)} snapshots awaiting scores.")


def register(directory, scores, now):
    pending = pending_candidates(directory, now)
    packet = {item["event_id"]: item for item in scoring_rows(pending)}
    if not packet:
        known = {row["event_id"] for row in read_lines(directory / "scored_findings.txt")}
        if scores.keys() <= known:
            return 0
    if scores.keys() != packet.keys():
        raise ValueError("Scores must include every pending finding and profile exactly once")
    entry, entry_at, exits = entry_window(now)
    stamp = now.isoformat()
    evidence, enrolled = [], []
    for row in pending:
        event = row["event_id"]
        financial, holdings = row["findings"]
        assessment = scores[event]
        for item in row["findings"]:
            evidence.append({**packet[item["event_id"]], **scores[item["event_id"]],
                             "version_sha256": digest(item["event_id"]), "scored_at_utc": stamp})
        evidence.append({**packet[event], **assessment, "version_sha256": digest(event), "scored_at_utc": stamp})
        enrolled.append({
            "version_sha256": row["version_sha256"], "event_id": event, "ticker": row["ticker"],
            "frozen_at_utc": row["frozen_at_utc"], "registered_at_utc": stamp,
            "scorer": "QuantLab · Event Scoring", "entry_session": entry, "entry_at_utc": entry_at,
            "exit_sessions": exits, "financial_profile": scores[financial["event_id"]],
            "insider_holdings": scores[holdings["event_id"]], "with_other_sources": assessment,
            "context_type": "profile_snapshot", "paper_buy": buy(assessment),
            "finding_ids": [financial["event_id"], holdings["event_id"]],
        })
    merge_records(directory / "scored_findings.txt", evidence)
    added, _ = merge_records(directory / "enrollments.txt", enrolled)
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    modes = parser.add_subparsers(dest="mode", required=True)
    modes.add_parser("prepare")
    args_register = modes.add_parser("register")
    args_register.add_argument("--scores", type=Path, required=True)
    modes.add_parser("report")
    args = parser.parse_args()
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with output_lock(args.output_dir):
            now = datetime.now(UTC)
            if args.mode == "prepare":
                prepare(args.output_dir, args.profiles, now)
            elif args.mode == "register":
                added = register(args.output_dir, load_scores(args.scores), now)
                print(f"{added} new profile snapshots enrolled.")
            else:
                measure(args.output_dir, now, baseline_arm="financial_profile")
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Forward profile test failed: {error}\n")


if __name__ == "__main__":
    main()
