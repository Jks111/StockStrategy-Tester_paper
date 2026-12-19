import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import retries_019 as sim


def market(signal, asks, first=100):
    opened = pd.Timestamp("2026-03-02 14:30:00Z")

    def tape(values):
        return sim.ex.Series(
            [
                [(opened + pd.Timedelta(seconds=sec)).isoformat(), ask - 0.01, ask, 100, qty]
                for sec, ask, qty in values
            ],
            opened,
            1,
        )

    return sim.ex.Market(
        None,
        0,
        "X",
        True,
        100.0,
        1.0,
        {0: first, 1: 100.0, 2: 100.0, 3: 100.0},
        tape(signal),
        tape(asks),
        0.02,
    )


def run(label, books, slots="X", cash=10000, case="base"):
    plans = [SimpleNamespace(arm="mix", ticker=s, amount=500.0, j=4, at_open=False) for s in slots]
    data = SimpleNamespace(
        weeks={0: plans}, dates=["2026-03-02"], market18={(0, k): v for k, v in books.items()}
    )
    design = next(d for d in sim.DESIGNS if d.label == label)
    r = sim.Portfolio(data, design, case)
    r.i = 0
    r.cash = cash
    r.primary()
    return r


class RetryTests(unittest.TestCase):
    def test_recycling_is_per_basket_and_needs_no_later_quotes(self):
        plans = [
            SimpleNamespace(arm=arm, ticker=symbol, amount=amount)
            for arm, symbol, amount in [
                ("mix", "X", 500),
                ("mix", "Y", 250),
                ("mix", "Z", 375),
                ("joint", "Z", 500),
                ("adaptive", "X", 500),
                ("adaptive", "Z", 800),
            ]
        ]
        markets = {(0, k): SimpleNamespace(reference=100 if k != "Z" else None) for k in "XYZ"}
        self.assertEqual(sim.recycled_amounts(plans, markets, 0), [750, 375, 0, 0, 1000, 0])

    def test_recycled_order_needs_larger_displayed_depth(self):
        x = market([(80, 100.0, 20)], [(81, 99.7, 6)])
        y = market([], [])
        y.reference = None
        base = run("B", {"X": x, "Y": y}, "XY")
        self.assertEqual(len(base.live), 1)
        larger = sim.Portfolio(base.m, base.design, "base", recycle=True)
        larger.i = 0
        larger.primary()
        self.assertFalse(larger.live)
        self.assertEqual(larger.attempts[0]["amount"], 1000)

    def test_expired_bid_replaced_only_after_new_signal(self):
        x = market(
            [(80, 100, 20), (140, 102, 20), (160, 100, 20)],
            [(81, 100, 20), (141, 100, 20), (161, 100, 20)],
        )
        r = run("A", {"X": x})
        self.assertEqual(
            [(t["decision"], t["expiry"], t["limit_price"]) for t in r.attempts],
            [(80, 140, 99.8), (160, 300, 101.0)],
        )
        self.assertEqual(len(r.live), 1)
        self.assertAlmostEqual(r.cash, 9499.99)

    def test_no_retry_after_fill_or_with_stale_quote(self):
        x = market([(80, 100, 20), (140, 100, 20)], [(139.6, 99.7, 20), (141, 100, 20)])
        r = run("AB", {"X": x})
        self.assertEqual(len(r.attempts), 1)
        self.assertEqual(len(r.live), 1)
        stale = market([(80, 100, 20)], [(141, 100, 20)])
        self.assertEqual(len(run("AB", {"X": stale}).attempts), 1)

    def test_ladder_and_deadline(self):
        s = [(i, 100, 20) for i in range(80, 300, 20)]
        x = market(s, [(241, 100, 20)])
        r = run("F", {"X": x})
        self.assertEqual([o["limit_price"] for o in r.attempts], [99.7, 99.8, 99.9, 99.95, 101.0])
        self.assertEqual(r.attempts[-1]["expiry"], 300)
        late = market([(280, 100, 20)], [(300, 99.0, 20)])
        r = run("F", {"X": late})
        self.assertEqual(len(r.attempts), 1)
        self.assertFalse(r.live)

    def test_selective_rule_uses_completed_bar_and_current_signal(self):
        x = market([(60, 100.2, 20)], [(61, 100.2, 20)], 100.1)
        self.assertEqual(run("D", {"X": x}).attempts[0]["decision"], 60)
        y = market([(60, 100.0, 20)], [(61, 100.0, 20)], 100.1)
        self.assertEqual(run("D", {"X": y}).attempts[0]["decision"], 80)

    def test_independence_preserves_cap_and_reserves_pending_orders(self):
        x = market([(80, 100.0, 20)], [(81, 100.0, 20)])
        y = market([(100, 100.0, 20)], [(101, 99.7, 20)])
        books = {"X": x, "Y": y}
        self.assertFalse(run("patient", books, "XY").live)
        self.assertEqual(len(run("B", books, "XY").live), 1)
        r = run("B", books, "XY", cash=3100.02)
        self.assertAlmostEqual(r.live[0].amount, 100.0)
        self.assertAlmostEqual(r.cash, 3000.01)

    def test_demands_displayed_depth_for_both_slots(self):
        x = market([(80, 100.0, 20)], [(81, 99.7, 9)])
        self.assertEqual(len(run("B", {"X": x}, "XX").live), 0)
        self.assertEqual(len(run("B", {"X": x}, "X").live), 1)

    def test_offset_and_latency(self):
        x = market([(90, 100.0, 20)], [(91, 99.7, 20), (92, 101.0, 20)])
        self.assertEqual(run("B", {"X": x}, case="offset").attempts[0]["decision"], 90)
        self.assertFalse(run("B", {"X": x}, case="slow").live)

    def test_training_ignores_forward_results_and_rejects_high_drawdown(self):
        rows = []
        for d in sim.DESIGNS:
            for case in ("base", "double"):
                for period in ("2025", "2026", "all"):
                    gain = (
                        50
                        if d.label == "A" and period == "2025"
                        else 10
                        if d.label == "B"
                        else 100
                        if d.label == "F"
                        else 0
                    )
                    rows.append(
                        dict(
                            label=d.label,
                            case=case,
                            period=period,
                            net=100 + gain,
                            delta=gain,
                            utilization=40 + bool(gain),
                            drawdown=111 if d.label == "F" else 100,
                            no_best=gain - 1,
                        )
                    )
        results = sim.screen(pd.DataFrame(rows))
        self.assertEqual(results.loc[results.selected, "label"].tolist(), ["A"])
        self.assertEqual(results.loc[results.passed, "label"].tolist(), ["B"])
