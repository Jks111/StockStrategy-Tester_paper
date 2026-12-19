import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path[:0] = [
    str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"),
    str(Path(__file__).resolve().parent),
]
import independent_016 as study
from test_allocation_014 import market


def fixture():
    m = market()
    m.opens["SPY"] = m.opens["X"].copy()
    m.ranks = {i: {"recovery": ["X"]} for i in [1, 2, 3]}
    m.minute = {
        (i, s): {k: dict(o=100, c=100) for k in (0, 15, 16, 18, 19)}
        for i in m.ranks
        for s in ["SPY", "X"]
    }
    return m


class IndependentTests(unittest.TestCase):
    def test_components(self):
        frame = pd.DataFrame(
            dict(
                gap=[-0.04, -0.03, -0.05, 0.04, 0.05, -0.10],
                day=[0.025, 0.018, 0.01, 0.005, -0.01, 0.07],
                ratio=[2, 1.3, 1.9, 1, 1, 3],
            ),
            index=list("ABCDEF"),
        )
        ranks = study.select(frame)
        self.assertEqual(ranks["gap"], ["C", "A", "B"])
        self.assertEqual(ranks["rebound"], ["A", "B"])
        self.assertEqual(ranks["recovery"], ["A"])
        self.assertEqual(ranks["quiet"], ["D"])
        self.assertEqual(ranks["blend"], ["A", "D"])

    def test_trailing_liquidity_and_relative_movement(self):
        dates = pd.bdate_range("2025-02-01", periods=21)
        names = list("ABCDEFG")
        prices = pd.DataFrame(100.0, index=dates, columns=names)
        opens = prices.copy()
        opens.loc[dates[-1], "A"] = 95.0
        prices.loc[dates[-1], "A"] = 99.0
        dollars = pd.DataFrame(100e6, index=dates, columns=names)
        dollars.loc[dates[-1], "A"] = 200e6
        dollars["B"] = 99e6
        members = pd.DataFrame(dict(ticker=names, start=dates[0], end=pd.NaT))
        members.loc[2, "end"] = dates[-1]
        f = study.signals(prices, opens, dollars, members, dict.fromkeys(names, "Tech"), {"F"})
        self.assertEqual(set(f.index), set("ADEG"))
        self.assertAlmostEqual(f.loc["A", "ratio"], 2.0)
        self.assertAlmostEqual(f.loc["A", "gap"], -0.05)
        self.assertEqual(study.select(f)["recovery"], ["A"])

    def test_entry_once_and_close_by_friday(self):
        m = fixture()
        r = study.Portfolio(m, "recovery", "base")
        daily, trades = r.run()
        extra = trades[trades.arm == "independent"]
        self.assertEqual(extra.entry.tolist(), [m.dates[1], m.dates[3]])
        self.assertEqual(extra.exit.tolist(), [m.dates[2], m.dates[4]])
        self.assertEqual(extra.minute.tolist(), [16, 16])
        self.assertEqual(extra.amount.tolist(), [750, 750])
        self.assertAlmostEqual(trades.net.sum(), daily.equity.iloc[-1] - 10000)
        self.assertTrue((daily.cash >= 1300).all())
        self.assertAlmostEqual(sum(study.matched(m, r, trades)), extra.net.sum())

    def test_missing_open_no_lookahead_and_delay(self):
        m = fixture()
        del m.minute[1, "X"][0]
        m.minute[2, "X"][15]["c"] = 110
        _, trades = study.Portfolio(m, "recovery", "base").run()
        extra = trades[trades.arm == "independent"]
        self.assertEqual(extra.entry.tolist(), [m.dates[2]])
        # A limit placed after minute 16 can fill at the next available print.
        self.assertEqual(extra.minute.tolist(), [18])
        m = fixture()
        _, late = study.Portfolio(m, "recovery", "later").run()
        self.assertEqual(late[late.arm == "independent"].minute.tolist(), [19, 19])

    def test_sector_and_cash_caps(self):
        m = fixture()
        m.sectors[2025]["Y"] = "X"
        m.ranks[1]["recovery"].append("Y")
        r = study.Portfolio(m, "recovery", "base")
        r.i = 1
        r.cash = 2850
        r.shared()
        self.assertEqual([x["ticker"] for x in r.orders], ["X"])
        self.assertAlmostEqual(r.live[0].amount, 349.96)
        self.assertGreaterEqual(r.cash, 2500)

    def test_four_positions_and_shared_names_protected(self):
        m = fixture()
        names = list("CDEFGHI")
        for s in names:
            m.sectors[2025][s] = s
            m.tape[1, s] = m.tape[1, "A"]
            m.minute[1, s] = m.minute[1, "X"]
            m.opens[s] = m.opens["X"]
        m.events[1] = [("recovery", "C", 500000)]
        m.ranks[1]["recovery"] = names
        r = study.Portfolio(m, "recovery", "base")
        r.i = 1
        r.shared()
        self.assertEqual([x["ticker"] for x in r.orders], list("DEFG"))
        self.assertEqual(r.used(study.ref.EXTRA), 3000)
        self.assertEqual(r.used(study.ref.POOL), 450)

    def test_later_winner_cannot_change_training_choice(self):
        rows = []
        for rule in study.RULES:
            for case in ("base", "double"):
                for period in ("2025", "2026", "all"):
                    profitable = (
                        rule == "gap" and period == "2025" or rule == "quiet" and period != "2025"
                    )
                    rows.append(
                        dict(
                            rule=rule,
                            case=case,
                            period=period,
                            delta=20 if profitable else -10,
                            utilization=60 if rule != "fixed" else 55,
                            drawdown=100,
                            entry_dates=45,
                            no_best=5,
                            extra=10,
                            matched=1,
                        )
                    )
        screen = study.screen(pd.DataFrame(rows))
        self.assertEqual(screen.loc[screen.walk_forward, "rule"].tolist(), ["gap"])
        self.assertFalse(screen.passed.any())

    def test_idle_limit_checks_current_ledger_at_boundary(self):
        r = study.Portfolio(fixture(), "recovery", "idle50")
        r.i = 1
        for ticker in "PQRST":
            r.book("mix", ticker, 100, 1000, 4)
        r.shared()
        self.assertFalse(r.orders)
        r.live[-1].amount -= 1
        r.shared()
        self.assertEqual(len(r.orders), 1)

    def test_no_candidate_no_changes_to_previous_ledger(self):
        m = fixture()
        m.ranks = {}
        added = study.Portfolio(m, "recovery", "base").run()
        control = study.ref.Replay(m, "A", 5, "base").run()
        for a, b in zip(added, control):
            pd.testing.assert_frame_equal(a, b)
