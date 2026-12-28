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
from quantlab.weekly_outcomes import read_weekly
from quantlab.weekly_watch import fingerprint


class WeeklyOutcomeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE worker_journal(id INTEGER PRIMARY KEY,time,kind,strategy,symbol,message,context);
            CREATE TABLE paper_basket_orders(account,day,side,strategy,symbol,qty,status);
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
                "INSERT INTO paper_basket_orders VALUES('one',?,?,?,?,?,?)",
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
