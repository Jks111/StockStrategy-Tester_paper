import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from peer_network_003 import (
    distinct,
    lag_forecast,
    merger_marks,
    network,
    outcomes,
    selections,
    substitute,
    supply,
)


class PeerNetworkTest(unittest.TestCase):
    def test_strictly_prior_disclosure_expiration_and_replacement(self):
        panel = pd.DataFrame(
            [
                ("A", "B", "2024-12-03", "2025-01-03", 0.3),
                ("A", "C", "2025-01-03", "2025-01-07", 0.2),
                ("C", "B", "2023-01-01", "9999-12-31", 0.4),
                ("C", "D", "2024-09-11", "9999-12-31", 0.6),
            ],
            columns=["reporter", "counterparty_ticker", "filed", "next_report", "share"],
        )
        for date, expected in [("2025-01-03", ["B"]), ("2025-01-06", ["C"]), ("2025-01-08", [])]:
            active = network(panel, pd.Timestamp(date), list("ABC"))
            self.assertEqual(active.counterparty_ticker.tolist(), expected)

    def test_indirect_revenue_is_attenuated_twice(self):
        edges = pd.DataFrame(
            {"reporter": ["A", "B"], "counterparty_ticker": ["B", "C"], "share": [0.4, 0.2]}
        )
        direct, combined, behind, client = supply(
            edges, list("ABC"), np.array([0, 0.01, 0.03]), np.array([0, 0, 0.10])
        )
        np.testing.assert_allclose(direct, [0.004, 0.006, 0])
        np.testing.assert_allclose(combined, [0.008, 0.006, 0])
        self.assertEqual(behind.tolist(), [True, True, False])
        self.assertEqual(client, {"A": "B", "B": "C"})

    def test_lag_alignment_and_no_recent_data_in_weights(self):
        x = np.random.default_rng(42).standard_normal((130, 3))
        x[3:, 0] = x[:-3, 1]
        near = np.array([[1, 2], [0, 2], [0, 1]])
        forecast, leaders, lags, weights = lag_forecast(x, near)
        self.assertEqual((leaders[0, 0], lags[0, 0]), (1, 3))
        self.assertAlmostEqual(weights[0, 0], 1)
        x[-3, 1] += 1
        updated, *rest = lag_forecast(x, near)
        for previous, current in zip([leaders, lags, weights], rest):
            np.testing.assert_array_equal(previous, current)
        self.assertAlmostEqual(updated[0] - forecast[0], 1)

    def test_routing_and_concentration(self):
        names = list("ABCDEFGH")
        data = pd.DataFrame({"client": ["X", "X", "", "", "", "", "", ""]}, index=names)
        data["supplier"] = data.client != ""
        for key in ["peer", "lag", "customer", "direct"]:
            data[key] = np.arange(8, 0, -1)
        data.loc[~data.supplier, ["customer", "direct"]] = 0
        corr = pd.DataFrame(np.eye(8), index=names, columns=names)
        corr.loc["C", "A"] = 0.61
        self.assertEqual(distinct(names, data, corr), list("ADEFGH"))
        for index in range(3):
            for picks in selections(data, corr, index, True).values():
                self.assertEqual(len(set(picks)), len(picks))
                self.assertLessEqual(len(picks), 6)
        self.assertEqual(substitute(names[:6], list("BAHG")), list("ABCDHG"))
        self.assertEqual(substitute(names[:6], list("ABCD")), names[:6])
        self.assertEqual(substitute(names[:4], list("HG")), names[:4])

    def test_claim_only_affects_post_merger_marks(self):
        closes = pd.DataFrame(
            {"ANSS": [374.30, np.nan, np.nan], "SNPS": [550, 589.01, 584.76]},
            index=pd.date_range("2025-07-16", periods=3),
        )
        m = merger_marks(closes)
        self.assertEqual(m.ANSS.iloc[0], 374.30)
        self.assertAlmostEqual(m.ANSS.iloc[-1], 199.91 + 0.3399 * 584.76)
        self.assertTrue(pd.isna(closes.ANSS.iloc[-1]))

    def test_next_open_costs_and_missing_entry(self):
        op = pd.DataFrame(
            {"A": [100, 104], "B": [np.nan, 120]}, index=pd.date_range("2026-03-02", periods=2)
        )
        cl = pd.DataFrame({"A": [103, 105], "B": [115, 117]}, index=op.index)
        values = outcomes(op, cl, 100)
        self.assertAlmostEqual(values["net"].B.sum(), 0)
        self.assertEqual(values["cost"].B, 0)
        self.assertAlmostEqual(values["net"].A.sum(), 105 * 0.9992 / 1.0008 - 100.02)
        self.assertAlmostEqual(
            values["delay"].A.sum(), 105 * 100 * 0.9992 / (103 * 1.0008) - 100.02
        )
        self.assertLess(values["double"].A.sum(), values["net"].A.sum())
