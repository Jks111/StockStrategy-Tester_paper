import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import collect_company_profiles as profiles


class CompanyProfilesTest(unittest.TestCase):
    def test_financial_history_preserves_filing_and_period_boundaries(self):
        filing = profiles.Filing("10-Q", "fixture", "2026-10-20", None, "2026-09-30", "report.htm")

        def fact(value, **fields):
            return {"accn": "fixture", "end": "2026-09-30", "val": value, **fields}

        def concept(*facts):
            return {"units": {"USD": facts}}

        data = {"us-gaap": {
            "RevenueFromContractWithCustomerExcludingAssessedTax": concept(
                fact(100, start="2026-07-01"), fact(290, start="2026-01-01"),
                {**fact(999, start="2026-07-01"), "end": "2025-09-30"},
            ),
            "PaymentsToAcquireProductiveAssets": concept(fact(60, start="2026-01-01")),
            "RevenueRemainingPerformanceObligation": concept(fact(500)),
        }, "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            {**fact(20), "end": "2026-10-15"}, {**fact(50), "end": "2026-10-30"},
        ]}}}}
        metrics = profiles.financial_facts(data, {filing.accession: filing})[filing.accession]
        self.assertEqual(metrics["quarter"]["revenue"]["value"], 100)
        self.assertEqual(metrics["fiscal_year_to_date"]["revenue"]["value"], 290)
        self.assertEqual(metrics["fiscal_year_to_date"]["capital_expenditures"]["value"], 60)
        self.assertEqual(metrics["period_end"]["backlog"]["value"], 500)
        self.assertEqual(metrics["cover_page"]["issuer_common_shares_outstanding"]["value"], 20)

    def test_holdings_keep_gifts_zero_balances_and_indirect_accounts(self):
        def entry(tag, balance, ownership):
            return f"""<{tag}><securityTitle><value>Common Stock</value></securityTitle>
            <transactionDate><value>2026-11-08</value></transactionDate>
            <transactionCoding><transactionCode>G</transactionCode></transactionCoding>
            <postTransactionAmounts><sharesOwnedFollowingTransaction><value>{balance}</value>
            </sharesOwnedFollowingTransaction></postTransactionAmounts>
            <ownershipNature><directOrIndirectOwnership><value>{ownership}</value>
            </directOrIndirectOwnership></ownershipNature></{tag}>"""

        with patch.object(profiles, "fetch", return_value=((
            "<ownershipDocument><documentType>4</documentType><issuer>"
            "<issuerTradingSymbol>RTX</issuerTradingSymbol></issuer><reportingOwner><reportingOwnerId>"
            "<rptOwnerCik>123</rptOwnerCik><rptOwnerName>Fixture</rptOwnerName>"
            "</reportingOwnerId></reportingOwner><nonDerivativeTable>"
            + entry("nonDerivativeTransaction", 0, "D") + entry("nonDerivativeTransaction", 8, "D")
            + entry("nonDerivativeHolding", 50, "I") + "</nonDerivativeTable></ownershipDocument>"
        ).encode(), None)):
            filing = profiles.Filing("4", "0000000123-26-000001", "2026-11-09", None, "",
                                     "xslF345X06/form4.xml")
            row = profiles.ownership_record("RTX", "0000101829", filing, "fixture")
        self.assertEqual([item["reported_shares_owned"] for item in row["source_record"]["holdings"]],
                         ["50", "0", "8"])
        direct, = profiles.direct_holdings([row])
        self.assertEqual(direct["reported_share_balances"], ["0", "8"])
        self.assertTrue(direct["source_url"].endswith("/xslF345X06/form4.xml"))

    def test_repeat_keeps_first_observation_and_retries_unavailable_filing(self):
        now = datetime(2026, 11, 22, tzinfo=UTC)
        later = datetime(2026, 11, 23, tzinfo=UTC)
        financial = profiles.profile_record("LMT", "sec_company_facts", "a", "https://example.test/a",
                                            "financial_report", {"period_end": "2026-09-27"}, now)
        filing = profiles.Filing("3", "fixture", "2026-11-17", None, "", "form3.xml")
        ownership = profiles.profile_record("LMT", "sec_ownership", filing.accession, "https://example.test/b",
                                            "insider_holdings", {"filing_date": filing.filed,
                                            "reporting_owners": [], "holdings": []}, later)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "LMT.txt"
            with (patch.object(profiles, "sec_filings", return_value=[filing]),
                  patch.object(profiles, "finance_records", side_effect=[
                      [financial], [dict(financial, first_observed_at_utc=later.isoformat())], [financial],
                  ]),
                  patch.object(profiles, "ownership_record", side_effect=[OSError("unavailable"), ownership]),
                  patch.object(profiles.time, "sleep")):
                self.assertEqual(profiles.build_profile(path, "LMT", 5, 365, None, "fixture", now)[0], 1)
                self.assertEqual(profiles.build_profile(path, "LMT", 5, 365, None, "fixture", later)[0], 1)
                self.assertEqual(profiles.build_profile(path, "LMT", 5, 365, None, "fixture", later)[0], 0)
            header, report, balance = profiles.read_lines(path)
            self.assertEqual(header["sources"]["insider_holdings"]["failed_filing_accessions"], [])
            self.assertEqual(report["first_observed_at_utc"], now.isoformat())
            self.assertEqual(balance["source_id"], "fixture")

    def test_preserve_dated_firm_actions_and_skip_unchanged_reiterations(self):
        now = datetime(2026, 11, 22, tzinfo=UTC)
        grade = {"symbol": "RTX", "date": "2026-11-18", "gradingCompany": "Fixture",
                 "previousGrade": "Hold", "newGrade": "Buy", "action": "upgrade"}
        change, = profiles.analyst_records("RTX", [grade, dict(grade, previousGrade="Buy", action="maintain")], now)
        self.assertEqual(change["source_record"]["date"], "2026-11-18")
        self.assertEqual(change["source_record"]["previous_grade"], "Hold")
        self.assertEqual(change["source_record"]["new_grade"], "Buy")
        self.assertIsNone(change["published_at_utc"])
