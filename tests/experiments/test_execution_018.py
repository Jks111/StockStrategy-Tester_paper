import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import execution_018 as study

OPEN = pd.Timestamp("2026-01-05T14:30:00Z")


def book(rows, units=1):
    return study.Series(
        [
            [(OPEN + pd.Timedelta(seconds=stamp)).isoformat(), bid, ask, 10, size]
            for stamp, bid, ask, size in rows
        ],
        OPEN,
        units,
    )


def market(rows, reference=100):
    series = book(rows)
    return study.Market(None, 0, "X", True, reference, 1.0, {0: 100, 1: 100}, series, series, 0.02)


class QuoteTests(unittest.TestCase):
    def test_decision_is_asof_and_requires_real_market(self):
        tape = book(
            [(59, 99, 100, 10), (60.000001, 97, 98, 10), (62, 100, 99, 5), (63, 100, 101, 0)]
        )
        self.assertEqual(tape.at(60, 5), (99, 100))
        self.assertEqual(tape.at(61, 5), (97, 98))
        self.assertIsNone(tape.at(62, 5))
        self.assertIsNone(tape.at(63, 5))
        self.assertIsNone(tape.at(58, 5))
        self.assertIsNone(book([(1, 9, 10, 1)]).at(6, 5))

    def test_price_depth_latency_and_persistence(self):
        tape = book(
            [
                (60, 98, 99, 10),
                (60.5, 100, 101, 10),
                (62, 98, 99, 1),
                (63, 98, 99, 10),
                (63.04, 99, 101, 10),
                (64, 98, 99.5, 10),
            ]
        )
        f = tape.execute(61, 65, 100, 500)
        self.assertEqual(f.second, 64)
        self.assertEqual(f.price, 100)
        self.assertEqual(f.ask, 99.50)
        self.assertIsNone(tape.execute(61, 64.05, 100, 500))
        self.assertIsNone(tape.execute(61, 65, 100, 500, strict=True))
        self.assertIsNone(tape.execute(61, 65, 100, 1001))

    def test_old_size_units_and_duplicate_timestamps(self):
        tape = book([(61, 98, 99, 1), (61, 99, 100, 1)], 100)
        self.assertIsNone(tape.execute(61, 65, 99, 500))
        self.assertEqual(tape.execute(61, 65, 101, 500).price, 100)

    def test_start_time_and_expiration(self):
        q = market([(60, 99, 100, 100), (81, 99, 99.5, 100)])
        self.assertEqual(q.first(study.Policy(10, 0, 20), 500, "base").status, "expired")
        o = q.first(study.Policy(10, 20, 60), 500, "base")
        self.assertEqual((o.decision, o.expiry, o.limit), (80, 140, 99.9))
        self.assertAlmostEqual(o.fill.price, 99.5)
        self.assertEqual(market([], None).first(study.CURRENT, 500, "base").status, "no_open")
        self.assertEqual(market([]).first(study.CURRENT, 500, "base").status, "no_signal")

    def test_weekly_cutoff_supersedes_life(self):
        q = market([(280, 99, 100, 100), (300, 98, 99, 100)])
        q.closes[3] = 100
        o = q.submit(study.PRIMARY, 280, 500, "base")
        self.assertEqual(o.status, "expired")
        self.assertEqual(o.expiry, 300)
        self.assertIsNone(q.submit(study.CURRENT, 300, 500, "base"))

    def test_pending_orders_block_later_polls_not_same_batch(self):
        first = market([(60, 99, 100, 10)])
        later = market([(80, 99, 99.5, 10)])
        m = SimpleNamespace(
            weeks={0: [SimpleNamespace(ticker=s, amount=500, arm="mix") for s in "XY"]},
            market18={(0, "X"): first, (0, "Y"): later},
        )
        orders = study.batches(m, 0, study.PRIMARY, "all", "base")
        self.assertEqual(orders[1].status, "pending")
        orders = study.batches(m, 0, study.PRIMARY, "all", "base", False)
        self.assertEqual(orders[1].status, "filled")
        orders = study.batches(m, 0, study.Policy(10, 0, 20), "all", "base")
        self.assertEqual(orders[1].status, "filled")

    def test_joint_liquidity_not_reused(self):
        q = market([(60, 99, 100, 6)])
        m = SimpleNamespace(
            weeks={0: [SimpleNamespace(ticker="X", amount=500, arm=s) for s in ("mix", "joint")]},
            market18={(0, "X"): q},
        )
        self.assertEqual(
            [o.status for o in study.batches(m, 0, study.CURRENT, "all", "base").values()],
            ["expired", "expired"],
        )

    def test_strict_execution_requires_depth_and_price_buffer(self):
        size = book([(60, 99, 99.99, 10)])
        self.assertIsNone(size.execute(60, 65, 100, 500, strict=True))
        touch = book([(60, 99, 100, 20)])
        self.assertIsNone(touch.execute(60, 65, 100, 500, strict=True))
        trade = book([(60, 99, 99.99, 20)])
        self.assertTrue(trade.execute(60, 65, 100, 500, strict=True))

    def test_confirmation_does_not_bridge_invalid_or_stale_book(self):
        rows = book([(60, 99, 100, 10), (60.05, 0, 0, 0), (60.09, 99, 100, 10)])
        self.assertIsNone(rows.execute(60, 60.15, 100, 400))
        self.assertIsNone(rows.execute(66, 70, 100, 400))

    def test_training_choice_does_not_use_next_year(self):
        rows = []
        for *_, label in study.designs():
            for case in ("base", "double"):
                for period in ("2025", "2026", "all"):
                    delta = 0
                    if label == "W10-0-240":
                        delta = 100 if period == "2025" else -120
                    if label == "W5-0-60":
                        delta = 20
                    rows.append(
                        dict(
                            label=label,
                            case=case,
                            period=period,
                            delta=delta,
                            w_dates=25,
                            q_dates=25,
                            net=100 + delta,
                            drawdown=100,
                            utilization=50,
                            no_best=delta - 5,
                        )
                    )
        result = study.screen(pd.DataFrame(rows))
        self.assertEqual(result.loc[result.walk_forward, "label"].tolist(), ["W10-0-240"])
        self.assertEqual(result.loc[result.passed, "label"].tolist(), ["W5-0-60"])

    def test_dynamic_price_and_grid(self):
        policy = study.Policy("auto")
        self.assertEqual(study.discount_bp(policy, 100, 100, 0), 5)
        self.assertAlmostEqual(study.discount_bp(policy, 99.9, 100, 0.02), 15)
        self.assertEqual(study.discount_bp(policy, 90, 100, 0.04), 30)
        self.assertEqual(len(set(study.GRID)), 63)
        self.assertEqual(len({name for *_, name in study.designs()}), 139)
