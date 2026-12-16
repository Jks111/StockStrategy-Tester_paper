import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from insider_combinations_009 import buyers, choose_hold, ownership, path, sector_group, trade_ends


class CombinationTests(unittest.TestCase):
    def test_purchases_use_prior_shares_and_do_not_mix_awards(self):
        rows = pd.DataFrame(
            dict(
                TRANS_CODE=["P", "P"],
                TRANS_ACQUIRED_DISP_CD="A",
                EQUITY_SWAP_INVOLVED="0",
                SECURITY_TITLE="Common",
                NONDERIV_TRANS_SK=[1, 2],
                TRANS_SHARES=[50, 150],
                SHRS_OWND_FOLWNG_TRANS=[2050, 2200],
            )
        )
        self.assertEqual(ownership(rows), (2000, 200))
        rows.loc[0, "SHRS_OWND_FOLWNG_TRANS"] = 2200
        self.assertEqual(ownership(rows), (2000, 200))
        rows.loc[0, "TRANS_CODE"] = "M"
        self.assertTrue(pd.isna(ownership(rows)[0]))

    def test_repeat_owner_and_later_filings_cannot_create_an_early_cluster(self):
        records = pd.DataFrame(dict(observable=[1, 2, 4, 22], RPTOWNERCIK=[45, 45, 46, 46]))
        self.assertEqual(buyers(records, 3), 1)
        self.assertEqual(buyers(records, 4), 2)
        self.assertEqual(buyers(records, 21), 2)
        self.assertEqual(buyers(records, 22), 1)

    def test_adaptive_horizon_ignores_outcomes_closing_today_or_later(self):
        history = [(i, 5, 11) for i in range(20)]
        self.assertEqual(choose_hold(history, 19), 10)
        self.assertEqual(choose_hold(history + [(20, 50, -50), (21, 60, -60)], 20), 20)
        self.assertEqual(choose_hold(history + [(20, 50, -50)], 21), 10)
        self.assertEqual(choose_hold([(0, 2, 4)] * 20, 20), 10)

    def test_sector_pressure_excludes_subject_and_later_data(self):
        dates = pd.bdate_range("2025-01-02", periods=7)
        names = list("ABCDEFGHIJK")
        prices = pd.DataFrame(100.0, columns=names, index=dates)
        prices.loc[dates[5], names[:7]] = 98
        prices.iloc[6] = 200
        members = pd.DataFrame(dict(ticker=names, start=dates[0], end=pd.NaT))
        row = pd.Series(dict(ticker="A", filed=dates[4], ISSUERCIK=1))
        mapping = {2025: ({1: "sector"}, dict.fromkeys(names, "sector"))}
        sector, pressure, other = sector_group(row, prices, members, mapping, 5)
        self.assertEqual((sector, pressure, other), ("sector", 0.6, "B C D E F G H I J K"))

    def test_short_exit_price_and_per_ticket_costs(self):
        prices = pd.DataFrame(dict(X=[99.0] * 10, SPY=[100.0] * 10))
        opens = pd.DataFrame(dict(X=[100.0] * 10, SPY=[100.0] * 10))
        prices.loc[5, "X"] = 175
        self.assertEqual(trade_ends(prices, opens, "X", 0, 0), (5, True))
        for size in (150, 300):
            expected = size * (0.9992 / 1.0008 - 1) - 0.02
            self.assertAlmostEqual(path(prices, opens, "X", 0, 5, 1, True, size).sum(), expected)
