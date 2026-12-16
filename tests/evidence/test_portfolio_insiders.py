import sys
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import collect_portfolio_insiders as feed


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 14, 20, tzinfo=UTC)
        self.recent = dict(
            form=["4"],
            accessionNumber=["0001234567-26-000010"],
            filingDate=["2026-12-14"],
            acceptanceDateTime=["2026-12-14T19:00:00Z"],
            primaryDocument=["xslF345X06/form4.xml"],
        )
        self.rows = []
        self.checked = {}
        self.xml = b"""<ownershipDocument><documentType>4</documentType>
        <issuer><issuerCik>123</issuerCik><issuerTradingSymbol>TEST.B</issuerTradingSymbol></issuer>
        <nonDerivativeTable><nonDerivativeTransaction>
        <transactionCoding><transactionCode>P</transactionCode><equitySwapInvolved>0</equitySwapInvolved></transactionCoding>
        <transactionDate><value>2026-12-12</value></transactionDate>
        <transactionAmounts><transactionShares><value>2000</value></transactionShares>
        <transactionPricePerShare><value>60</value></transactionPricePerShare>
        <transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode>
        </transactionAmounts></nonDerivativeTransaction></nonDerivativeTable></ownershipDocument>"""
        self.xml_reads = 0

    def request(self, url, parse):
        if url.endswith(".json"):
            return dict(cik="123", filings=dict(recent=self.recent))
        self.xml_reads += 1
        return self.xml

    def collect(self, observed=None):
        feed.capture(
            "TEST-B",
            ("Test", "0000000123"),
            self.rows,
            self.checked,
            self.request,
            self.now,
            3,
            lambda: observed or self.now,
        )

    def test_repeat_and_timestamps(self):
        self.collect()
        self.collect(self.now + timedelta(days=1))
        self.assertEqual(self.xml_reads, 1)
        (row,) = self.rows
        self.assertEqual(row["first_observed_at_utc"], self.now.isoformat())
        self.assertEqual(row["source_record"]["reported_value_usd"], "120000")
        self.assertEqual(row["source_record"]["accepted_at_utc"], "2026-12-14T19:00:00+00:00")
        self.assertEqual(row["source_record"]["equity_swap"], "0")

    def test_skip_old_future_and_amendments(self):
        for field, value in (
            ("acceptanceDateTime", "2026-12-10T12:00:00Z"),
            ("acceptanceDateTime", "2026-12-14T21:00:00Z"),
            ("filingDate", "2026-12-15"),
            ("form", "4/A"),
        ):
            self.assertEqual(list(feed.filings({**self.recent, field: [value]}, self.now, 3)), [])

    def test_bad_issuer_is_retryable(self):
        self.xml = self.xml.replace(b">123<", b">456<")
        with self.assertRaises(ValueError):
            self.collect()
        self.assertFalse(self.checked)
        self.assertFalse(self.rows)

    def test_wrong_local_time(self):
        with self.assertRaises(ValueError):
            self.collect(self.now - timedelta(hours=2))
        self.assertFalse(self.checked)

    def test_ambiguous_directory(self):
        item = dict(ticker="TEST.B", cik_str=123, title="Test")
        self.assertEqual(feed.resolve({"TEST-B"}, {"0": item}), {"TEST-B": ("Test", "0000000123")})
        with self.assertRaises(ValueError):
            feed.resolve({"TEST-B"}, {"0": item, "1": dict(item, cik_str=456)})
