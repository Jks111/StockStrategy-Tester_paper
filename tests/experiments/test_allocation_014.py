import sys
import unittest
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import allocation_014 as sim


def market():
    days = pd.bdate_range("2025-01-06", periods=5)
    names = "ABX"
    bars = {0: {"o": 100, "c": 100}, 1: {"o": 100, "c": 100}}
    return SimpleNamespace(
        days=days,
        dates=[str(d.date()) for d in days],
        sectors={2025: {s: s for s in names}},
        opens={s: [100] * 5 for s in names},
        closes={s: [101, 101, 100, 100, 100] for s in names} | {"SPY": [100] * 5},
        events=defaultdict(list),
        legacy=defaultdict(list),
        friday=defaultdict(list),
        tape={(i, s): bars for s in names for i in range(3) if i or s != "B"},
        weeks={0: [sim.old.Trade(s, "mix", s, 0, 4, 300) for s in "AB"]},
        second={1: 0, 2: 0},
        ends={0: 4},
        regime={i: (True, True) for i in range(3)},
        rotate={1: ["X"], 2: ["X"]},
        features={(i, s): (0.01, 1e8) for i in (1, 2) for s in names},
    )


class AllocationTests(unittest.TestCase):
    def test_strict_cutoff_and_delay(self):
        bars = {0: dict(o=100, c=100), 5: dict(o=100, c=100)}
        self.assertIsNone(sim.limit_fill(bars, 5, 0.0008))
        self.assertEqual(sim.limit_fill(bars, 15, 0.0008)[0], 5)
        bars[4] = dict(o=100, c=100)
        self.assertEqual(sim.limit_fill(bars, 5, 0.0008)[0], 4)
        self.assertIsNone(sim.limit_fill(bars, 5, 0.0008, 8))
        del bars[0]
        self.assertIsNone(sim.limit_fill(bars, 15, 0.0008))

    def test_band_slippage_and_second_ceiling(self):
        bars = {
            0: dict(o=100, c=102),
            1: dict(o=100, c=100),
            2: dict(o=101, c=101),
            3: dict(o=100.50, c=100.50),
        }
        self.assertEqual(sim.limit_fill(bars, 5, 0.0008)[0], 3)
        self.assertIsNone(sim.limit_fill(bars, 5, 0.0008, ceiling=100.50))

    def test_six_variants_and_ledger(self):
        for config in sim.CONFIGS:
            with self.subTest(config=config):
                daily, trades = sim.Replay(market(), config, 5, "base").run()
                self.assertAlmostEqual(daily.equity.iloc[-1] - 10000, trades.net.sum())
                self.assertGreaterEqual(daily.cash.min(), 1300)
                self.assertEqual(set(trades[trades.arm == "mix"].ticker), {"A"})
                self.assertEqual((trades.arm == "top").sum(), int(config != "A"))
                self.assertEqual((trades.arm == "rotation").sum(), int(config in "EF"))
                self.assertEqual((trades.arm == "retry").sum(), int(config in "DF"))
                self.assertTrue((trades.loc[trades.arm != "mix", "entry"] == "2025-01-07").all())

    def test_ranking_does_not_read_todays_close(self):
        m = market()
        m.closes["A"][1] = 20
        _, trades = sim.Replay(m, "C", 5, "base").run()
        self.assertEqual(set(trades.arm), {"mix", "top"})
        m.closes["A"][0] = 99
        _, trades = sim.Replay(m, "C", 5, "base").run()
        self.assertEqual(set(trades.arm), {"mix"})

    def test_market_throttle_and_sector_cap(self):
        m = market()
        m.regime = {i: (False, False) for i in range(3)}
        _, trades = sim.Replay(m, "F", 5, "base").run()
        self.assertEqual(set(trades.arm), {"mix"})
        self.assertEqual(sim.proposed_multipliers((True, False)), 0.5)
        r = sim.Replay(m, "B", 5, "base")
        r.i = 1
        m.sectors[2025] = dict.fromkeys("ABX", "Tech")
        for s in "AABX":
            r.book("top", s, 100, 1200, 4)
        self.assertEqual([x.amount for x in r.live], [1000, 1000, 500])
        self.assertFalse(r.book("adaptive", "A", 100, 500, 4))

    def test_reserve_and_shared_cash_protected(self):
        r = sim.Replay(market(), "D", 5, "base")
        r.i = 1
        r.cash = 3000
        self.assertTrue(r.book("retry", "A", 100, 800, 4))
        self.assertAlmostEqual(r.cash, 2500)
        self.assertFalse(r.book("retry", "B", 100, 300, 4))
        self.assertTrue(r.book("recovery", "X", 100, 450, 4))

    def test_period_drawdown_includes_previous_close(self):
        daily, trades = sim.Replay(market(), "A", 5, "base").run()
        daily["equity"] = [10030, 10050, 10010, 10020, 10022]
        metrics = sim.metrics(daily, trades.assign(matched=0.), "2025-01-08", "2025-01-10")
        self.assertEqual(metrics["drawdown"], 40)
        self.assertEqual(metrics["net"], -28)
