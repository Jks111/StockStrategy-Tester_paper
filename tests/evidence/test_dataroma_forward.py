import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import dataroma_forward as study
from quantlab.dataroma import save
from quantlab.storage import Store


class DataromaForwardTest(unittest.TestCase):
    def test_scores_freeze_and_both_groups_measure_same_session(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(Path(temp))
            snapshot = {"fingerprint": "one", "source_url": "https://example.test/",
                        "scored_at_utc": "2026-12-01T17:23:00+00:00",
                        "ratings": [{"ticker": "GPI", "score": 8}, {"ticker": "TSM", "score": 7}]}
            save(store.root, snapshot)
            study.enroll(store, datetime.fromisoformat("2026-12-01T17:35:00+00:00"))
            cohort = study.report(store)["cohorts"][0]
            self.assertEqual(cohort["entry_session"], "2026-12-02")
            with patch.object(study, "Alpaca") as provider:
                now = datetime.fromisoformat("2026-12-02T21:15:00+00:00")
                self.assertEqual(study.measure(store, now)["measured"], 0)
                provider.assert_not_called()
                provider.return_value.history.return_value = [
                    SimpleNamespace(symbol=ticker, session="2026-12-02", open=100, close=close)
                    for ticker, close in (("GPI", 104), ("TSM", 98), ("SPY", 101))]
                self.assertEqual(study.measure(store, datetime.fromisoformat("2026-12-02T21:16:00+00:00"))["measured"], 2)
            snapshot["ratings"][0]["score"] = 1
            save(store.root, snapshot)
            study.enroll(store, datetime.fromisoformat("2026-12-03T22:00:00+00:00"))
            cohort, = study.report(store)["cohorts"]
            first = cohort["summary"][0]
            self.assertEqual(first["high"]["completed"], 1)
            self.assertAlmostEqual(first["high"]["mean_excess"], 3)
            self.assertAlmostEqual(first["lower"]["mean_return"], -2)
            self.assertEqual(cohort["summary"][1]["lower"]["completed"], 0)
