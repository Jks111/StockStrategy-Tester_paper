"""Read-only dashboard diagnostics for the SEC scan and missed paper entry windows."""

import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from .calendars import schedule
from .data.providers import NY, credentials, sec_contact_ready
from .domain import instant
from .worker_insiders import ENTRY_MINUTES, valid


def scan_status(root):
    folder = root / "portfolio-insiders"
    last = folder / "last-success.json"
    latest = folder / "last-scan.json"
    success = json.loads(last.read_bytes()) if last.exists() else None
    scan = json.loads(latest.read_bytes()) if latest.exists() else None
    if not scan:
        # Legacy snapshots recorded the start of the scan, not its completion.
        coverage = folder / "coverage.jsonl"
        members = root / "weekly-paper/members.json"
        if coverage.exists() and members.exists():
            names = set(json.loads(members.read_bytes()))
            rows = [json.loads(line) for line in coverage.read_bytes().splitlines()]
            indexed = {r["ticker"]: r for r in rows}
            if len({r["asof"] for r in rows}) == 1:
                errors = {
                    s: indexed.get(s, {}).get("issue", "Unmapped issuer")
                    for s in sorted(names)
                    if s not in indexed or indexed[s]["issue"]
                }
                scan = dict(
                    completed=rows[0]["asof"],
                    covered=len(names) - len(errors),
                    total=len(names),
                    errors=errors,
                    issue=None,
                    legacy=True,
                )
                if not errors and names:
                    success = scan
    return dict(
        latest=scan,
        success=success,
        configured=sec_contact_ready(credentials().get("SEC_USER_AGENT")),
    )


def missed_entries(db, folder, account, now):
    if not account:
        row = db.execute(
            "SELECT account FROM paper_basket_orders ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        if not row:
            return []
        account = row[0]
    today = now.astimezone(NY).date()
    first = (today - timedelta(days=14)).isoformat()
    result = []
    for path in sorted(folder.glob("????-??-??.json"), reverse=True):
        day = path.stem
        if not first <= day <= today.isoformat():
            continue
        try:
            plan = json.loads(path.read_bytes())
            if not plan["picks"] or not valid(plan, day):
                continue
            opening, close = schedule("XNYS", int(day[:4]))[day]
        except (ValueError, TypeError, KeyError, OSError, AttributeError):
            continue
        start = opening + timedelta(minutes=1)
        cutoff = opening + timedelta(minutes=ENTRY_MINUTES)
        if now < cutoff:
            continue
        # A recorded check anywhere in the window rules out a missed start. Never
        # infer an execution failure from a missing buy, stale quote or rejected order.
        check = db.execute(
            """SELECT time FROM worker_journal WHERE time>=? AND time<?
               AND kind IN ('decision','worker') AND json_extract(context,'$.account')=?
               ORDER BY time LIMIT 1""",
            (start.isoformat(), min(now, close).isoformat(), account),
        ).fetchone()
        if check and instant(check[0]) < cutoff:
            continue
        for p in plan["picks"]:
            submitted = db.execute(
                """SELECT 1 FROM paper_basket_orders WHERE account=? AND day=? AND strategy=?
                   AND symbol=? AND side='buy' LIMIT 1""",
                (account, day, p["strategy"], p["ticker"]),
            ).fetchone()
            if not submitted:
                result.append(
                    dict(
                        day=day,
                        ticker=p["ticker"],
                        strategy=p["strategy"],
                        first_check=check[0] if check else None,
                        cutoff=cutoff.isoformat(),
                    )
                )
    return result


def view(store, account, now=None):
    now = now or datetime.now(timezone.utc)
    result = {}
    try:
        result.update(scan_status(store.root))
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        result["scan_issue"] = "Cannot read saved SEC coverage."
    try:
        with closing(
            sqlite3.connect(store.db.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
        ) as db:
            result["missed"] = missed_entries(db, store.root / "portfolio-insiders", account, now)
    except (OSError, sqlite3.Error, ValueError):
        result["window_issue"] = "Entry history unavailable."
    return result
