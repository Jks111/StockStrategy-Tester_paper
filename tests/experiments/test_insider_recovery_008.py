import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
from insider_recovery_008 import confirmed, first_close, pnl, schedule_trades


class FilingReplayTests(unittest.TestCase):
    def setUp(self):
        self.days = pd.bdate_range("2025-01-06", periods=35)

    def test_wait_for_a_full_session_after_filing(self):
        friday = pd.Timestamp("2025-01-10")
        self.assertEqual(self.days[first_close(self.days, friday)], pd.Timestamp("2025-01-13"))
        self.assertEqual(first_close(self.days, friday + pd.Timedelta(days=1)), 5)

    def test_confirmation_requires_both_stock_and_five_peers(self):
        peers = list("ABCDEFGH")
        data = pd.DataFrame(0.0, index=self.days, columns=["X", *peers])
        data.loc[self.days[0], peers[:5]] = .01
        self.assertFalse(confirmed(data, "X", peers, 0))
        data.loc[self.days[0], "X"] = .01
        self.assertTrue(confirmed(data, "X", peers, 0))
        data.loc[self.days[0], "A"] = -.01
        self.assertFalse(confirmed(data, "X", peers, 0))

    def test_three_slots_and_no_reuse_until_next_open_after_sale(self):
        rows = [dict(ticker=t, value=v, signal=self.days[i], matches="P Q R S")
                for t,v,i in [("A",1,0),("B",2,0),("C",3,0),("D",4,0),("E",2,9),("F",3,10)]]
        trades = schedule_trades(pd.DataFrame(rows), self.days)
        self.assertEqual([r["ticker"] for r in trades], list("DCBF"))
        self.assertEqual(trades[0]["entry"], self.days[1])
        self.assertEqual(trades[0]["exit"], self.days[10])
        self.assertEqual(trades[-1]["entry"], self.days[11])
        self.assertEqual(len(set(r["match"] for r in trades[:3])), 3)

    def test_costs_apply_to_both_legs_at_next_open_and_tenth_close(self):
        price = pd.DataFrame(dict(A=[100.0]*35), index=self.days)
        price.iloc[10,0] = 110
        delta,_ = pnl(price,price,"A",1,10,1)
        self.assertAlmostEqual(delta.sum(), 300 * (1.1 * .9992 / 1.0008 - 1) - .02)
        self.assertLess(pnl(price,price,"A",1,10,2)[0].sum(), delta.sum())
