import io
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import dataroma


def table(section, rows):
    all_rows = [dataroma.TABLES[section], *rows]
    contents = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in all_rows)
    return f'<div id="{section}"><p>Fixture</p><table>{contents}</table></div>'


def homepage():
    return (table("ins", [("Today", "ONE - Example &amp; Company", "10,000", "1.25")] * 7)
            + table("ins_sum", [("ONE - Example &amp; Company", "12", "100,000"),
                                ("TWO - Two Company", "11", "95,000")]))


class DataromaTests(unittest.TestCase):
    def test_extracts_only_bounded_rows_from_the_two_lists(self):
        data = dataroma.parse(homepage(), datetime(2026, 12, 1, 21, tzinfo=UTC))
        self.assertEqual(len(data["latest"]), 5)
        self.assertEqual(data["latest"][0]["filed_date"], "2026-12-01")
        self.assertEqual(data["latest"][0]["company"], "Example & Company")
        one, two = dataroma.summaries(data)
        self.assertEqual(one["latest_sample"]["value_usd"], "50000")
        self.assertEqual(one["three_month_source_totals"]["value_usd"], "100000")
        self.assertEqual(two["ticker"], "TWO")
        with self.assertRaises(ValueError):
            dataroma.parse("<html>Unexpected response</html>", datetime.now(UTC))

    def test_repeated_refresh_reuses_saved_ratings_and_validates_company_ids(self):
        expected = [{"ticker": ticker, "score": 5, "rationale": "Research lead."} for ticker in ("ONE", "TWO")]
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(dataroma, "urlopen", side_effect=lambda *a, **k: io.BytesIO(homepage().encode())),
            patch.object(dataroma, "score_companies", return_value=(expected, "fixture")) as score,
        ):
            root = Path(temp)
            progress = []
            dataroma.refresh(root, progress.append)
            dataroma.refresh(root, progress.append)
            score.assert_called_once()
            self.assertEqual(progress, [1, 2, 1, 2])
            saved = dataroma.saved(root)
            self.assertEqual(saved["ratings"], expected)
            with self.assertRaises(ValueError):
                dataroma.validate({"ratings": expected[:1]}, saved["sent_summaries"])
