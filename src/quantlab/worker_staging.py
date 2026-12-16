"""Persist reviewed paper entry plans across browser sessions."""

import json
import re
from datetime import datetime

from .paper_basket import PAPER_STRATEGIES, PaperBasket
from .storage import now


def load(db):
    db.execute("""CREATE TABLE IF NOT EXISTS paper_staged_entries (
        strategy TEXT NOT NULL, symbol TEXT NOT NULL, payload TEXT NOT NULL,
        PRIMARY KEY(strategy, symbol)
    )""")
    return [json.loads(payload) for strategy, payload in db.execute(
        "SELECT strategy, payload FROM paper_staged_entries ORDER BY rowid"
    ) if strategy in PAPER_STRATEGIES]


def staged_entries(store):
    with store.connect() as db:
        return load(db)


def update(store, action, items):
    pairs = PaperBasket.accept_research_pairs(items)
    if action not in ("add", "remove"):
        raise ValueError("Choose add or remove for staged paper entries")
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = load(db)
        if action == "remove":
            db.executemany("DELETE FROM paper_staged_entries WHERE strategy=? AND symbol=?", pairs)
        else:
            existing = {(entry["strategy"], entry["symbol"]) for entry in previous}
            new_pairs = set(pairs) - existing
            if len(existing) + len(new_pairs) > 12:
                raise ValueError("Remove a staged entry before adding another. The queue holds 12 entries.")
            for item in items:
                if (item["strategy"], item["symbol"]) not in new_pairs:
                    continue
                entry = {"strategy": item["strategy"], "symbol": item["symbol"], "staged_at_utc": now()}
                stamp, batch = item.get("staged_at_utc"), item.get("backtest_id")
                if isinstance(stamp, str):
                    try:
                        if datetime.fromisoformat(stamp).utcoffset() is not None:
                            entry["staged_at_utc"] = stamp
                    except ValueError:
                        pass
                if isinstance(batch, str) and re.fullmatch(r"recent-[a-f0-9]{9}", batch):
                    entry["backtest_id"] = batch
                db.execute("INSERT OR IGNORE INTO paper_staged_entries VALUES (?,?,?)",
                           (entry["strategy"], entry["symbol"], json.dumps(entry)))
        return load(db)
