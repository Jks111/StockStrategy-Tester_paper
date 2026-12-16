import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from sys import path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
path[:0] = [str(SCRIPTS), str(SCRIPTS / "evidence")]
import forward_profile_test as study
from collect_usaspending import write_json_lines
from forward_contract_test import compare, eligible_context, scored_profile_rows
from score_contract_events import read_lines


class ForwardProfileTest(unittest.TestCase):
    def test_no_cutoff_measures_a_below_threshold_profile(self):
        score = {"score": 6, "direction": "positive", "confidence": "medium"}
        event = {"event_id": "a", "ticker": "LMT", "entry_session": "2026-11-23",
                 "context_type": "profile_snapshot", "financial_profile": score, "with_other_sources": score}
        row = {"event_id": "a", "horizon_sessions": 1, "entry_session": "2026-11-23",
               "excess_return_pct": 2.0, "stock_return_pct": 3.0, "benchmark_return_pct": 1.0}
        day_one, *_ = compare([event], [row], baseline_arm="financial_profile")
        self.assertEqual(day_one["registered_with_other_sources_buys"], 0)
        self.assertEqual(day_one["without_score_cutoff"]["registered_entries"], 1)
        self.assertEqual(day_one["without_score_cutoff"]["mean_excess_pct"], 2.0)

    def test_registration_is_prospective_and_profile_scores_wait_for_availability(self):
        registered = datetime.fromisoformat("2026-11-22T02:00:00+00:00")
        earlier = datetime.fromisoformat("2026-11-22T01:00:00+00:00")
        source = {"source_id": "filing", "version_sha256": "document",
                  "source_url": "https://example.test/filing", "accepted_at_utc": "2026-10-22T20:00:00+00:00",
                  "first_observed_at_utc": "2026-11-21T20:00:00+00:00"}
        financial = study.finding("LMT", "profile_fundamentals", [source], {"period_end": "2026-09-27"})
        holding = study.finding("LMT", "profile_insider_holdings", [source], {"covered_accessions": ["filing"]})
        snapshot = {"ticker": "LMT", "event_id": "snapshot", "version_sha256": "snapshot",
                    "frozen_at_utc": earlier.isoformat(), "findings": [financial, holding]}
        assessment = {"score": 7, "direction": "positive", "confidence": "medium", "rationale": "Fixture"}
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            write_json_lines(output / "candidates.txt", [snapshot])
            scores = {row["event_id"]: assessment for row in study.scoring_rows([snapshot])}
            with self.assertRaises(ValueError):
                study.register(output, {"snapshot": assessment}, registered)
            self.assertEqual(study.register(output, scores, registered), 1)
            self.assertEqual(study.register(output, scores, registered), 0)
            row, = read_lines(output / "enrollments.txt")
            self.assertEqual(row["entry_session"], "2026-11-23")
            self.assertEqual(row["exit_sessions"], {"1": "2026-11-23", "5": "2026-11-30", "20": "2026-12-21"})
            self.assertFalse(row["paper_buy"])
            context = list(scored_profile_rows(output / "scored_findings.txt"))
            self.assertEqual(eligible_context(context, "LMT", "", earlier), [])
            closer = eligible_context(context, "LMT", "", registered)
            self.assertEqual(len(closer), 2)
            self.assertEqual(closer[0]["released_at_utc"], source["accepted_at_utc"])
            self.assertEqual(closer[0]["summary"]["profile_assessment"], assessment)
            news = [{"ticker": "LMT", "source": "issuer_news", "event_type": "acquisition",
                     "source_id": f"item{i}", "version_sha256": f"item{i}", "source_url": "https://example.test/news",
                     "published_at_utc": "2026-11-18T00:00:00+00:00", "first_observed_at_utc": earlier.isoformat(),
                     "source_record": {}} for i in range(4)]
            crowded = eligible_context([*news, *context], "LMT", "", registered)
            self.assertEqual(len(crowded), 4)
            self.assertIn("profile_fundamentals", [item["event_type"] for item in crowded])

    def test_only_one_copy_of_holdings_disclosure_enters_contract_context(self):
        released = "2026-11-15T20:00:00+00:00"
        observed = "2026-11-16T20:00:00+00:00"
        common = {"ticker": "LMT", "published_at_utc": None, "first_observed_at_utc": observed,
                  "source_url": "https://example.test/filing"}
        rich = {**common, "source": "expanded_profile_holdings", "event_type": "profile_insider_holdings",
                "version_sha256": "rich", "source_id": "profile", "scored_at_utc": observed,
                "source_record": {"accepted_at_utc": released, "covered_accessions": ["a"]}}
        raw = {**common, "source": "sec_form4", "event_type": "insider_sale", "version_sha256": "raw",
               "source_id": "a", "source_record": {"accepted_at_utc": released, "accession": "a"}}
        now = datetime.fromisoformat("2026-11-22T02:00:00+00:00")
        self.assertEqual([r["evidence_id"] for r in eligible_context([raw, rich], "LMT", "", now)], ["rich"])
