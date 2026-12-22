import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import capital_030 as sim
import run_030 as run
import score_030 as score


class CapitalTests(unittest.TestCase):
    def test_published_after_exit_and_one_vote_per_name(self):
        rows = [
            dict(day="a", symbol=s, rule="B", amount=100, label="B", case="base", retry=True, net=n)
            for s, n in [("X", 1), ("X", 3), ("Y", -4)]
        ]
        ledger = pd.DataFrame(rows)
        exits = {("a", s, "B"): "b" for s in ("X", "Y")}
        history = list(sim.history(["a", "b", "c"], ledger, exits))
        self.assertEqual(len(history), 1)
        self.assertEqual((history[0]["day"], history[0]["n"]), ("c", 2))
        self.assertAlmostEqual(history[0]["mean"], -0.01)

    def test_reserve_screen_ignores_dip_and_all_future_rows(self):
        dates = pd.date_range("2025-01-01", periods=32)
        px = pd.DataFrame({"X": [100, 102] * 16, "Y": [100, 100.1] * 16}, index=dates)
        frame = pd.DataFrame({"day": [dates[25]] * 2, "symbol": ["X", "Y"]})
        self.assertEqual(sim.screen(frame, px).symbol.tolist(), ["X"])
        px.iloc[23:] = 0
        self.assertEqual(sim.screen(frame, px).symbol.tolist(), ["X"])

    def test_distinct_confirmation_and_alternates(self):
        def signal(s, rule):
            return next(pd.DataFrame([dict(symbol=s, rule=rule)]).itertuples()), 0

        m = SimpleNamespace(
            dates=["d"],
            weeks={},
            due={},
            events24=[[signal("X", "B")]],
            events25=[
                [
                    signal("X", "A"),
                    signal("Y", "B"),
                    signal("Y", "D"),
                    signal("Z", "C"),
                    signal("W", "P"),
                ]
            ],
            plans27={"BD": [[(*signal("X", "B"), 750), (*signal("Y", "new_B"), 750)]]},
        )
        sim.nominations(m, pd.DataFrame())
        self.assertEqual(m.confirmed, [{"Y"}])
        self.assertEqual([r.rule for r, _, _ in m.alternates[0]], ["new_C"])

    def test_never_spend_a_pending_refresh_twice(self):
        m = SimpleNamespace(
            days=[pd.Timestamp("2025-01-02")],
            minutes=[390],
            sectors={2025: {"X": "a", "Y": "b"}},
            confirmed=[{"X"}],
            bidask={},
        )
        replay = sim.Replay(m, "DE", "base", [0])
        replay.i, replay.day = 0, "2025-01-02"
        replay.env, replay.winner, replay.flags = 0, None, "DE"
        replay.closed = set()
        replay.unsettled = replay.next_limit = 0
        replay.caps = [2000, 1000]
        replay.context()
        m.bidask[replay.day, "refresh", "X"] = SimpleNamespace(execute=lambda *args: None)
        r = SimpleNamespace(symbol="X", rule="new_D")
        self.assertEqual(replay.submit(r, 0, 1, 0, 100, "refresh"), "expired")
        self.assertEqual(replay.orders[-1]["decision"], 1800)
        self.assertEqual(replay.used[1], 750)
        self.assertEqual(len(replay.live), 0)
        self.assertEqual(sim.room(4300 + replay.shadow[0].amount), 0)
        self.assertEqual(sim.room(4300), 1500)
        self.assertEqual(sim.room(5000), 0)
        self.assertEqual(replay.submit(r, 0, 1, 0, 100, "refresh"), "skip")

    def test_substitute_waits_for_failure_and_refresh_gets_priority(self):
        day = "2025-01-02"
        original = SimpleNamespace(symbol="X", rule="B")
        alternate = SimpleNamespace(symbol="Y", rule="A")
        m = SimpleNamespace(
            days=[pd.Timestamp(day)],
            sectors={2025: {"X": "a", "Y": "b"}},
            plans27={"BD": [[(original, 0, 750)]]},
            env29={},
            recent29={(day, 0): 0, (day, 1): 0},
            alternates=[[(alternate, 0, 0)]],
            lookup29=lambda *args: None,
        )
        for label, accepted, expected in [
            ("B", True, ["alternate"]),
            ("C", False, ["refresh"]),
            ("BC", True, ["refresh"]),
            ("BC", False, ["refresh", "alternate"]),
        ]:
            replay = sim.Replay(m, label, "base", [0])
            replay.i, replay.day = 0, day
            replay.closed = set()
            replay.unsettled = 0
            calls = []

            def later(r, j, g, mode):
                calls.append(mode)
                return accepted

            replay.later = later
            replay.allocate()
            self.assertEqual(calls, expected)
        m.lookup29 = lambda *args: (0, 100)
        replay.submit = lambda *args: "filled"
        calls.clear()
        replay.allocate()
        self.assertEqual(calls, [])

    def test_reserve_attribution_includes_displaced_trades(self):
        paths = []
        direct = []
        for label in ["control", *sim.old.VARIANTS]:
            for sec in range(20):
                extra = int("E" in label)
                paths.append(
                    dict(
                        label=label,
                        second=sec,
                        case="base",
                        period="all",
                        net=100 + 10 * extra,
                        buys=2 + extra,
                        utilization=50,
                        drawdown=100,
                        costs=8,
                    )
                )
                direct.append(
                    dict(
                        label=label,
                        second=sec,
                        case="base",
                        reserve_net=20 * extra,
                        reserve_buys=2 * extra,
                    )
                )
        effects = score.reserve_effect(pd.DataFrame(paths), pd.DataFrame(direct))
        self.assertEqual(len(effects), 320)
        self.assertTrue(effects.remainder.eq(-10).all())
        self.assertTrue(effects.other_buys.eq(-1).all())

    def test_capital_integral_uses_correct_window(self):
        m = SimpleNamespace(minutes=[390, 390])
        d = pd.DataFrame({"overnight": [1000, 0]}, index=["2025-01-02", "2026-01-02"])
        o = pd.DataFrame(
            [
                dict(
                    day=d.index[0],
                    amount=1000,
                    arm="rotation",
                    status="filled",
                    deadline=1860,
                    fill=1,
                )
            ]
        )
        t = pd.DataFrame([dict(exit=d.index[1], amount=1000, exit_min=30, second=1)])
        self.assertAlmostEqual(run.exposure(m, d, t, o)["all"], 5.0)

    def test_selection_does_not_replace_failed_2025_pick(self):
        rows = []
        for period in ("2025", "2026", "all"):
            for label, net in [("control", 100), ("A", 120), ("B", 110)]:
                rows.append(
                    dict(
                        period=period,
                        label=label,
                        net=net,
                        use=55,
                        dd=111 if label == "A" and period == "2026" else 100,
                        wins=15,
                        random_wins=7,
                        lower=1,
                        without_best=1,
                        slow=1,
                        strict=1,
                        double=1,
                    )
                )
        self.assertEqual(
            score.decide(pd.DataFrame(rows)), dict(selected="A", eligible=["B"], promote="control")
        )
