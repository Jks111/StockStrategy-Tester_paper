"""Offline tests of the read-only, scoped weekly entry summary."""

import json
import sqlite3
import sys
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.monitor.contract import validate_weekly
from quantlab.weekly_outcomes import FAST_VERSION, UNSENT, read_weekly
from quantlab.weekly_watch import fingerprint


class WeeklyOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE worker_journal(id INTEGER PRIMARY KEY,time,kind,strategy,symbol,message,context);
            CREATE TABLE paper_basket_orders(account,day,side,strategy,symbol,qty,status,avg,reason);
        """)
        self.day = "2026-12-28"
        folder = self.root / "weekly-observations" / fingerprint("one")
        folder.mkdir(parents=True)
        self.path = folder / (self.day + ".json")
        self.path.write_text(
            json.dumps(
                dict(
                    day=self.day,
                    opening=self.day + "T14:30:00+00:00",
                    seed=dict(
                        entry=self.day,
                        picks={
                            "weekly_adaptive": ["ABC", "XYZ", "Q", "T"],
                            "weekly_followers": ["ABC", "W"],
                        },
                    ),
                )
            )
        )
        for time, symbol, note, account in [
            ("31", "ABC", "Waiting for a fresh quote", "one"),
            ("32", "ABC", "Ask 103 outside ±1% of IEX open 100", "one"),
            ("33", "ABC", "Waiting for a fresh quote", "other"),
            ("35", "ABC", "window closed", "one"),
            ("31", "W", "Waiting for a fresh quote", "one"),
        ]:
            self.db.execute(
                "INSERT INTO worker_journal VALUES(NULL,?,'decision',?,?,?,?)",
                (
                    self.day + "T14:" + time + ":00+00:00",
                    "weekly_followers" if symbol == "W" else "weekly_adaptive",
                    symbol,
                    note,
                    json.dumps({"account": account}),
                ),
            )
        for side, arm, symbol, qty, status in [
            ("sell", "weekly_adaptive", "ABC", 3, "filled"),
            ("buy", "weekly_followers", "ABC", 2, "filled"),
            ("buy", "weekly_adaptive", "XYZ", 0, "canceled"),
            ("buy", "weekly_adaptive", "Q", 0.5, "canceled"),
            ("buy", "weekly_adaptive", "T", 0, "new"),
        ]:
            self.db.execute(
                "INSERT INTO paper_basket_orders VALUES('one',?,?,?,?,?,?,'100','test')",
                (self.day, side, arm, symbol, qty, status),
            )
        self.db.execute("PRAGMA query_only=ON")

    def test_scoped_status_overrides_and_cutoff(self):
        now = datetime.fromisoformat(self.day + "T14:34:59+00:00")
        self.assertFalse(read_weekly(self.db, "one", self.root, now=now)["closed"])
        later = now.replace(minute=35)
        report = read_weekly(self.db, "one", self.root, now=later)
        self.assertTrue(report["closed"])
        self.assertEqual(
            [x["reason"] for x in report["slots"]],
            ["band", "canceled", "partial", "pending", "filled", "quote"],
        )
        self.assertIsNone(read_weekly(self.db, "other", self.root))
        self.assertIsNone(read_weekly(self.db, None, self.root))

    def test_stale_partial_comparison_hidden_even_with_same_fill_count(self):
        folder = self.root / "bc-shadow" / fingerprint("one")
        folder.mkdir(parents=True)
        report = read_weekly(self.db, "one", self.root)
        rows = []
        for r in report["slots"]:
            qty = {"partial": "0.5", "filled": "2"}.get(r["reason"], "0")
            rows.append(dict(arm=r["arm"], symbol=r["symbol"], paperQty=qty,
                             paper=int(float(qty) * 10000), paperAvg="100" if qty != "0" else None))
        book = dict(fills=2, spent=25000, net=None)
        data = dict(version=FAST_VERSION, day=self.day, plan=None, rows=rows, phase="live",
                    polls=1, recordedPolls=0, unchecked=0, control=None, recorded=None,
                    paper=book, fast=book)
        (folder / self.path.name).write_text(json.dumps(data))
        self.assertIn("simulation", read_weekly(self.db, "one", self.root))
        self.db.execute("PRAGMA query_only=OFF")
        self.db.execute("UPDATE paper_basket_orders SET qty=2.5, status='filled' WHERE symbol='Q'")
        self.db.execute("PRAGMA query_only=ON")
        updated = read_weekly(self.db, "one", self.root)
        self.assertNotIn("simulation", updated)
        self.assertEqual(updated["slots"][2]["reason"], "filled")

    def test_exact_worker_messages_and_late_unsent_timeout(self):
        self.db.execute("PRAGMA query_only=OFF")
        for symbol, minute, message in [
            ("W", 33, "Weekly paper asset unavailable for fractional trading"),
            ("ABC", 34, "Order window or quote expired"),
            ("XYZ", 35, "Order window or quote expired before submission"),
        ]:
            self.db.execute(
                "INSERT INTO worker_journal VALUES(NULL,?,'decision',?,?,?,?)",
                (self.day + f"T14:{minute}:01+00:00",
                 "weekly_followers" if symbol == "W" else "weekly_adaptive", symbol, message,
                 json.dumps(dict(account="one", evidence=dict(checked_at=self.day+"T09:34:59-05:00")))),
            )
        self.db.execute("UPDATE paper_basket_orders SET reason=? WHERE symbol='XYZ'", (UNSENT,))
        self.db.execute("PRAGMA query_only=ON")
        slots = read_weekly(self.db, "one", self.root)["slots"]
        self.assertEqual([slots[i]["reason"] for i in [0, 1, 5]], ["timeout", "timeout", "asset"])

    def test_fail_closed(self):
        report = read_weekly(self.db, "one", self.root)
        report["slots"][0]["reason"] = "raw message"
        with self.assertRaises(ValueError):
            validate_weekly(report)
        report["slots"][0].update(reason="band", account="secret")
        with self.assertRaises(ValueError):
            validate_weekly(report)
        self.path.write_text("{")
        self.assertIsNone(read_weekly(self.db, "one", self.root))
