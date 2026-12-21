import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import portfolio_024 as study


def book(rows):
    anchor = pd.Timestamp("2025-01-03T14:46:00Z")
    return study.ex.Series(
        [
            [(anchor + pd.Timedelta(seconds=second)).isoformat(), bid, ask, 5, size]
            for second, bid, ask, size in rows
        ],
        anchor,
        1,
    )


class EventTests(unittest.TestCase):
    def test_clusters_distinct_people_cooldown_and_disclosure_delay(self):
        days = pd.bdate_range("2025-01-01", periods=60)
        rows = pd.DataFrame(
            dict(
                ticker=["X"] * 5,
                accession=list("abcde"),
                value=[120000] * 5,
                filed=[days[j] for j in [0, 2, 3, 7, 24]],
                RPTOWNERCIK=[1, 1, 2, 3, 4],
            )
        )
        found = list(study.tape.events.clusters(days, rows))
        self.assertEqual([x[0] for x in found], [days[4], days[25]])
        self.assertEqual(found[0][3], "a,b,c")

    def test_friday_cutoff_and_intraday_news(self):
        days = pd.bdate_range("2025-03-03", periods=9)
        self.assertEqual(study.tape.events.end_index(days, 0, "B"), 2)
        self.assertEqual(study.tape.events.end_index(days, 3, "C"), 4)
        self.assertEqual(study.tape.events.end_index(days, 1, "E"), 1)
        self.assertEqual(study.tape.events.end_index(days, 8, "D"), 8)

    def test_quote_checks_and_latency(self):
        tape = book([(0, 99.99, 100, 10), (1, 100.09, 100.1, 10), (3, 99.99, 100, 10)])
        status, fill, limit = study.buy(tape, 100, 750, "base")
        self.assertEqual((status, fill.second, fill.price, limit), ("filled", 3, 100.05, 100.05))
        self.assertEqual(study.buy(tape, 100, 750, "slow")[1].second, 5)
        self.assertEqual(study.buy(tape, 100, 750, "strict")[0], "expired")
        self.assertEqual(study.buy(tape, 104, 750, "base")[0], "band")
        self.assertEqual(study.buy(book([(0, 99, 100, 10)]), 100, 750, "base")[0], "spread")
        self.assertEqual(study.buy(book([]), 100, 750, "base")[0], "missing_quote")

    def test_bid_depth_dwell_and_no_quote_fallback(self):
        tape = book([(0, 99, 100, 5), (2, 98, 99, 12), (2.05, 97, 98, 11)])
        self.assertEqual(study.liquidation(tape, 10, "base"), (97, 2, 11))
        self.assertIsNone(study.liquidation(tape, 10, "strict"))
        self.assertIsNone(study.liquidation(book([]), 1, "base"))

    def test_competing_signals_reserve_pending_cash_and_block_repeat_stock(self):
        day = "2025-01-03"
        plans = [
            (SimpleNamespace(day=day, symbol=s, rule=rule, exit=day), 0)
            for rule, s in [("A", "X"), ("B", "X"), ("C", "Y"), ("D", "Z")]
        ]
        m = SimpleNamespace(
            events24={0: plans},
            days=[pd.Timestamp(day)],
            sectors={2025: dict(X="one", Y="two", Z="three")},
            opens={s: [100] for s in "XYZ"},
            raw_open={(day, s): 100 for s in "XYZ"},
            bidask={(day, "buy", s): book([(0, 99.99, 100, 1 if s == "X" else 10)]) for s in "XYZ"},
        )
        r = study.Replay(m, "ABCD", "base")
        r.i = 0
        r.cash = 4000.02
        r.allocate()
        self.assertEqual(
            [a["status"] for a in r.audit], ["expired", "occupied", "filled", "budget"]
        )
        self.assertEqual([(t.ticker, t.amount) for t in r.live], [("Y", 750)])
        self.assertEqual(len(set(study.LABELS)), 32)
