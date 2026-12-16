"""Replay every original financial filing in the expanded company profiles."""

import argparse
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from collect_usaspending import output_lock, write_json_lines
from forward_contract_test import (
    BENCHMARK,
    HORIZONS,
    TICKERS,
    Alpaca,
    entry_window,
    observed_returns,
    outcome_summary,
    sessions,
    time_utc,
)
from forward_profile_test import PROFILES
from score_contract_events import ROOT, digest, read_lines

OUTPUT = ROOT / "historical_profile_backtest"
METHOD = "Buy each ticker at the first regular-session open after its original SEC 10-K or 10-Q acceptance."


def financial_events(profiles, now):
    for ticker in TICKERS:
        originals = {}
        for row in read_lines(profiles / f"{ticker}.txt", required=True):
            if row.get("event_type") != "financial_report":
                continue
            data = row["source_record"]
            if data["form"] not in ("10-K", "10-Q") or not data.get("accepted_at_utc"):
                continue
            period = data["period_end"]
            previous = originals.get(period)
            stamp = time_utc(data["accepted_at_utc"])
            if stamp <= now and (previous is None or stamp < time_utc(previous["source_record"]["accepted_at_utc"])):
                originals[period] = row
        for period, row in sorted(originals.items()):
            data = row["source_record"]
            accepted = time_utc(data["accepted_at_utc"])
            entry, opens, exits = entry_window(accepted)
            yield {
                "event_id": f"{ticker}:sec_financial:{data['accession']}",
                "ticker": ticker, "period_end": period, "form": data["form"],
                "sec_accepted_at_utc": accepted.isoformat(), "source_url": row["source_url"],
                "filing_version_sha256": row["version_sha256"],
                "source_first_observed_at_utc": row["first_observed_at_utc"],
                "entry_session": entry, "entry_at_utc": opens, "exit_sessions": exits,
            }


def due_outcomes(events, cutoff):
    for event in events:
        exchange = sessions("XNYS", event["entry_session"], event["exit_sessions"]["20"])
        for horizon, exit_day in event["exit_sessions"].items():
            if exchange[exit_day][1] <= cutoff:
                yield event, horizon, exit_day, digest([event["event_id"], horizon])


def run(profiles, directory, feed, now):
    events = list(financial_events(profiles, now))
    cutoff = now - timedelta(minutes=16)
    due = list(due_outcomes(events, cutoff))
    if not due:
        raise ValueError("No historical filing windows have closed")
    start = min(event["entry_session"] for event, *_ in due)
    end = max(exit_day for _, _, exit_day, _ in due)
    bars = Alpaca().history([*TICKERS, BENCHMARK], start, end, "1Day", feed, cutoff=cutoff)
    prices = {(bar.symbol, bar.session): bar for bar in bars}
    results = list(observed_returns(due, prices, now))
    if not results:
        raise ValueError("No filing windows had both stock and benchmark bars")
    lookup = {event["event_id"]: event for event in events}
    rows = [{**row, "sec_accepted_at_utc": lookup[row["event_id"]]["sec_accepted_at_utc"],
             "source_url": lookup[row["event_id"]]["source_url"], "price_feed": feed} for row in results]
    rows.sort(key=lambda row: (row["entry_session"], row["ticker"], row["horizon_sessions"]))
    for name, data in (("filings.txt", events), ("returns.txt", rows)):
        write_json_lines(directory / name, data)
    summary = [{
        "method": METHOD, "as_of_utc": now.isoformat(), "benchmark": BENCHMARK,
        "provider": "Alpaca", "price_feed": feed, "filings": len(events),
        "first_entry_session": start, "last_exit_session": end,
        "due_outcomes": len(due), "outcomes_with_missing_prices": len(due) - len(results),
        "score_cutoff": None, "price_adjustment": "split", "dividends_and_trading_costs_included": False,
    }]
    for horizon in HORIZONS:
        completed = [row for row in rows if row["horizon_sessions"] == horizon]
        summary.append({"horizon_sessions": horizon, "ticker": "ALL", **outcome_summary(completed)})
        summary.extend({"horizon_sessions": horizon, "ticker": ticker,
                        **outcome_summary([row for row in completed if row["ticker"] == ticker])}
                       for ticker in TICKERS)
    write_json_lines(directory / "summary.txt", summary)
    print(f"{len(events)} original filings, {len(rows)} measured outcomes, {len(due) - len(rows)} missing price outcomes.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=PROFILES)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    parser.add_argument("--feed", choices=("sip", "iex"), default="sip")
    args = parser.parse_args()
    try:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        with output_lock(args.output_dir):
            run(args.profiles, args.output_dir, args.feed, datetime.now(UTC))
    except (OSError, RuntimeError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Historical profile backtest failed: {error}\n")


if __name__ == "__main__":
    main()
