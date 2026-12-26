import json
import sqlite3
import sys
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "tests")]
import collect_portfolio_insiders as feed
from prepare_insider_portfolio import candidates
from test_research import temporary

from quantlab import insider_health as health
from quantlab.ac_signals import insider_votes
from quantlab.data.providers import sec_contact_ready
from quantlab.domain import instant
from quantlab.strategies.insiders import OFFSET, PULLBACK

DAY = "2026-12-18"
CLOSE = instant("2026-12-17T21:16:00Z")
DEADLINE = instant(DAY + "T14:45:00Z")


def tx(code="P", key="buy", shares="1200", **values):
    info = dict(
        form="4",
        transaction_code=code,
        ownership="D",
        reporting_owners=[dict(name="Person A", roles=["director"])],
        security="Ordinary Shares",
        transaction_date="2026-12-15",
        accepted_at_utc="2026-12-16T21:16:00Z",
        accession="0001111111-26-000001",
        issuer_cik="101",
        equity_swap="0",
        filing_indicates_10b5_1_plan=False,
        shares=shares,
        reported_value_usd=str(100 * int(shares)) if code == "P" else None,
    )
    info.update(values)
    return dict(
        source_record=info,
        source_id=key,
        first_observed_at_utc=CLOSE.isoformat(),
        filed="2026-12-16",
        ticker="X",
        source_url="u",
    )


class SaleTests(unittest.TestCase):
    def test_equal_or_larger_sales_exclude_even_when_prices_differ(self):
        for size in ["1200", "1500"]:
            rejected = []
            sale = tx("S", "sale", size, reported_value_usd="70000")
            self.assertEqual(candidates([sale, tx()], CLOSE, rejected), [])
            self.assertEqual(rejected[0]["reason"], OFFSET)
            self.assertEqual(rejected[0]["value"], 120000)

    def test_multiple_legs_duplicates_and_partial_sales(self):
        buy1 = tx("P", "b1", "500")
        buy2 = tx("P", "b2", "700")
        sale = tx("S", "s1", "650")
        rows = [buy1, buy2, buy1, sale, sale]
        self.assertEqual(candidates(rows, CLOSE)[0]["value"], 120000)
        self.assertEqual(candidates(rows + [tx("S", "s2", "550")], CLOSE), [])

    def test_same_day_disclosures_point_in_time(self):
        sale = tx("S", "s", accession="0001111111-26-000002")
        sale["first_observed_at_utc"] = (CLOSE + timedelta(seconds=1)).isoformat()
        self.assertEqual(len(candidates([tx(), sale], CLOSE)), 1)
        self.assertEqual(candidates([tx(), sale], CLOSE + timedelta(seconds=2)), [])

    def test_other_owner_class_day_or_issuer_cannot_cancel(self):
        for change in [
            dict(reporting_owners=[dict(name="Person B", roles=["director"])]),
            dict(ownership="I"),
            dict(transaction_date="2026-12-16"),
            dict(security="Class B Ordinary Shares"),
            dict(issuer_cik="102"),
        ]:
            self.assertEqual(len(candidates([tx(), tx("S", "s", **change)], CLOSE)), 1)

    def test_shadow_uses_the_same_filter(self):
        with temporary() as d:
            folder = Path(d) / "portfolio-insiders"
            folder.mkdir()
            path = folder / "transactions.jsonl"
            feed.write_json_lines(path, [tx()])
            self.assertEqual(insider_votes(Path(d), DAY, ["2026-12-17"])[0], {"X": 120000})
            feed.write_json_lines(path, [tx(), tx("S", "s")])
            self.assertEqual(insider_votes(Path(d), DAY, ["2026-12-17"]), ({}, {}))


class HealthTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(temporary()))
        self.folder = self.root / "portfolio-insiders"
        self.folder.mkdir()
        self.store = SimpleNamespace(root=self.root, db=self.root / "test.sqlite")
        self.db = self.enterContext(closing(sqlite3.connect(self.store.db)))
        self.db.executescript("""
        CREATE TABLE paper_basket_orders(account,day,strategy,symbol,side);
        CREATE TABLE worker_journal(time,kind,context);
        """)
        pick = dict(
            ticker="X",
            strategy=PULLBACK,
            filed="2026-12-16",
            value=120000,
            reason="Eligible",
            relative20=-0.05,
            accession="0001111111-26-000001",
            accepted="2026-12-16T20:00:00Z",
            seen=CLOSE.isoformat(),
        )
        plan = dict(
            entry=DAY,
            signal="2026-12-17",
            coverage=503,
            prices={},
            picks=[pick],
            generated=(CLOSE + timedelta(minutes=1)).isoformat(),
        )
        (self.folder / (DAY + ".json")).write_text(json.dumps(plan))
        self.rows = [dict(ticker=s, issue=None, asof=CLOSE.isoformat()) for s in ("X", "Y")]

    def check_at(self, when, account="paper"):
        self.db.execute(
            "INSERT INTO worker_journal VALUES(?,?,?)",
            (when.isoformat(), "decision", json.dumps(dict(account=account))),
        )
        self.db.commit()

    def missed(self, now=DEADLINE + timedelta(hours=1)):
        return health.view(self.store, "paper", now)["missed"]

    def test_late_start_offline_and_other_account(self):
        self.assertFalse(self.missed(DEADLINE - timedelta(seconds=1)))
        self.assertIsNone(self.missed()[0]["first_check"])
        self.check_at(DEADLINE - timedelta(minutes=1), "another")
        self.check_at(DEADLINE)
        self.assertEqual(self.missed()[0]["first_check"], DEADLINE.isoformat())
        self.assertFalse(self.missed(DEADLINE + timedelta(days=16)))

    def test_active_worker_or_submitted_buy_suppresses_warning(self):
        self.check_at(DEADLINE - timedelta(minutes=14))
        self.assertFalse(self.missed())
        self.db.execute("DELETE FROM worker_journal")
        self.db.execute(
            "INSERT INTO paper_basket_orders VALUES (?,?,?,?,?)",
            ("paper", DAY, PULLBACK, "X", "buy"),
        )
        self.db.commit()
        self.assertFalse(self.missed())
        self.assertFalse(health.view(self.store, None, DEADLINE)["missed"])

    def test_last_success_survives_partial_or_failed_scan(self):
        feed.scan_report(self.folder, ["X", "Y"], self.rows)
        original = health.scan_status(self.root)["success"]
        feed.scan_report(
            self.folder, ["X", "Y", "Z"], [self.rows[0], dict(self.rows[1], issue="HTTPError429")]
        )
        data = health.scan_status(self.root)
        self.assertEqual(data["success"], original)
        self.assertEqual(data["latest"]["covered"], 1)
        self.assertEqual(data["latest"]["errors"], {"Y": "HTTPError429", "Z": "Unmapped issuer"})
        feed.scan_report(self.folder, ["X", "Y"], [], "Directory unavailable")
        self.assertEqual(health.scan_status(self.root)["success"], original)

    def test_legacy_and_damaged_coverage(self):
        (self.root / "weekly-paper").mkdir()
        (self.root / "weekly-paper/members.json").write_text('{"X":1,"Y":2}')
        feed.write_json_lines(self.folder / "coverage.jsonl", self.rows)
        self.assertTrue(health.scan_status(self.root)["success"]["legacy"])
        feed.remember_coverage(self.folder, ["X", "Y"])
        feed.scan_report(self.folder, ["X", "Y"], [], "Directory unavailable")
        self.assertEqual(health.scan_status(self.root)["success"]["completed"], CLOSE.isoformat())
        (self.folder / "last-scan.json").write_text("{")
        report = health.view(self.store, "paper", DEADLINE)
        self.assertIn("scan_issue", report)
        self.assertEqual(len(report["missed"]), 1)

    def test_contact_never_exported(self):
        for bad in [None, "", "QuantLab somebody@example.com", "x@y", "a\ncontact@company.org"]:
            self.assertFalse(sec_contact_ready(bad))
        contact = "QuantLab contact@local.test"
        with patch.object(health, "credentials", return_value={"SEC_USER_AGENT": contact}):
            report = health.view(self.store, "paper", DEADLINE)
        self.assertTrue(report["configured"])
        self.assertNotIn("contact@", json.dumps(report))
