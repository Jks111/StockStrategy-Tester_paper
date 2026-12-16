import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from insider_context_010 import allocate, financials, flows, public_reports, reaction


class InsiderContextTests(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-01-06", periods=35)
        self.report = dict(
            form="10-Q",
            reportDate="2025-06-30",
            filingDate="2025-08-05",
            accessionNumber="report",
            acceptanceDateTime="2025-08-05T20:01:00Z",
        )

    def test_require_both_availability_dates_before_signal(self):
        late = dict(self.report, acceptanceDateTime="2025-08-06T15:00:00Z")
        same_day = dict(self.report, filingDate="2025-08-06")
        self.assertEqual(
            public_reports([self.report, late, same_day], pd.Timestamp("2025-08-06")), [self.report]
        )

    def test_matching_flow_periods_exclude_future_restatement(self):
        def row(start, end, value, accn="report"):
            return dict(form="10-Q", start=start, end=end, filed="2025-08-05", val=value, accn=accn)

        facts = {
            "value": [
                row("2025-04-01", "2025-06-30", 10000, "future"),
                row("2025-04-01", "2025-06-30", 50),
                row("2024-04-01", "2024-06-30", 60),
                row("2025-01-01", "2025-06-30", 90),
                row("2024-01-01", "2024-06-30", 80),
            ]
        }
        self.assertEqual(flows(facts, self.report, ["value"])[:2], (50, 60))
        self.assertEqual(flows(facts, self.report, ["value"], True)[:2], (90, 80))

    def test_missing_is_neither_weak_nor_healthy(self):
        row = financials({}, [self.report], pd.Timestamp("2025-08-11"))
        self.assertEqual(row["available"], 0)
        self.assertFalse(row["weak"] or row["healthy"] or row["persistent"])

    def test_market_reaction_can_only_be_used_after_the_following_close(self):
        frame = pd.DataFrame(dict(A=100.0, SPY=100.0), index=self.days)
        frame.loc[self.days[3], "A"] = 94.0
        release = dict(
            form="8-K", items="2.02,9.01", filingDate="2025-01-08", accessionNumber="release"
        )
        self.assertFalse(reaction(frame, self.days[2], "A", [release])["drop"])
        self.assertTrue(reaction(frame, self.days[3], "A", [release])["drop"])
        self.assertFalse(reaction(frame, self.days[23], "A", [release])["drop"])

    def test_joint_rule_obeys_cap_sizes_and_holding_time(self):
        rows = [
            dict(
                ticker=s,
                accession=s,
                signal=self.days[2],
                filed=self.days[1],
                team=s == "D",
                sector="Energy",
                value=10 - i,
                matches="M N O P",
                breadth=0.60 if s == "D" else 0.59,
            )
            for i, s in enumerate("ABCD")
        ]
        orders = allocate(pd.DataFrame(rows), "combined", self.days, 0)
        self.assertEqual(
            [(r["ticker"], r["slot"]) for r in orders], [("D", 450), ("A", 300), ("B", 150)]
        )
        self.assertEqual([r["end"] - r["start"] + 1 for r in orders], [20, 10, 10])
        self.assertEqual(orders[0]["entry"], self.days[3])
        self.assertEqual(len(set(r["match"] for r in orders)), 3)
