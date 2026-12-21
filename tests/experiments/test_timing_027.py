import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "experiments"))
import report_027 as report
import score_027 as score
import signals_027 as signals
import timing_027 as sim


def series(rows):
    anchor = "2025-01-02T14:46:00Z"
    return sim.base.ex.Series(
        [(f"2025-01-02T14:46:{sec:02}Z", ask - 0.01, ask, 100, size) for sec, ask, size in rows],
        anchor,
        1,
    )


class TimingTests(unittest.TestCase):
    def test_calendar_placeholder(self):
        self.assertFalse(signals.confirmed(3.46, 4.07, signals.money("N/A")))
        self.assertFalse(signals.confirmed(3.46, 4.07, 4.91))
        self.assertTrue(signals.confirmed(4.27, 4.07, 4.91))
        self.assertTrue(signals.confirmed(signals.money("($0.10)"), -0.2, 50))

    def test_sales_data_cutoff(self):
        panel = {
            date(2025, 3, 31): ("2025-04-28", 125, "id"),
            date(2024, 12, 31): ("2025-02-01", 110, ""),
            date(2024, 3, 31): ("2024-04-01", 100, ""),
            date(2023, 12, 31): ("2024-02-01", 100, ""),
        }

        def vote(day):
            return signals.revenue_vote([("Revenue", panel)], "2025-04-24", day)[0]

        self.assertEqual(vote("2025-04-28"), 0)
        self.assertEqual(vote("2025-04-29"), 1)
        panel[date(2024, 12, 31)] = ("2025-04-24", 110, "")
        self.assertEqual(vote("2025-04-29"), 0)

    def test_form4_cutoff(self):
        rows = [
            (date(2026, 9, 10), 200000, 1, False),
            (date(2026, 9, 12), 300000, 1, True),
            (date(2026, 9, 13), 200000, 2, False),
        ]
        self.assertEqual(signals.conviction(rows, date(2026, 9, 12)), 0)
        self.assertEqual(signals.conviction(rows, date(2026, 9, 13)), 3)
        self.assertEqual(signals.conviction(rows, date(2026, 9, 30)), 4)
        self.assertEqual(signals.conviction(rows, date(2026, 10, 1)), 0)

    def test_wait_restarts_on_invalid_depth_or_price(self):
        book = series([(0, 100, 10), (1, 100, 1), (2, 100, 10), (3, 100.20, 10)])
        self.assertEqual(sim.entry(book, 100, 0, False)[0], 0)
        self.assertEqual(sim.entry(book, 100, 0, True)[0], 5)
        self.assertEqual(sim.entry(book, 100, 4, True)[0], 6)
        self.assertIsNone(sim.entry(book, 100, 8, True))
        self.assertIsNone(sim.entry(book, 98, 0, True))
        self.assertIsNone(sim.entry(series([(54, 100, 100)]), 100, 0, True))

    def test_votes_and_saturation(self):
        f = SimpleNamespace(
            environment=-1, insider=True, only_insider=True, conviction=2, surprise=1
        )
        self.assertEqual(sim.target("B", f, 0), 500)
        self.assertEqual(sim.target("BC", f, 0), 750)
        self.assertEqual(sim.target("CDE", f, 0.01), 1000)
        self.assertEqual(sim.target("BCD", None, 0), 750)
        f.conviction = 1
        self.assertEqual(sim.target("ABCDE", f, -0.01), 500)
        f.only_insider = False
        self.assertEqual(sim.target("C", f, 0), 750)

    def test_same_day_returns_are_hidden(self):
        r = sim.Replay(None, "E", "base", 0)
        r.day = "2026-01-05"
        r.live = [SimpleNamespace(arm="adaptive")]
        r.trades = [
            dict(arm="adaptive", exit=d, net=v, amount=100)
            for d, v in [("2026-01-02", -10), ("2026-01-05", 100)]
        ]
        self.assertAlmostEqual(r.comparison(), -0.15 / 11)
        self.assertAlmostEqual(r.comparison(), -0.15 / 11)
        r.day = "2026-01-06"
        self.assertAlmostEqual(r.comparison(), 0.85 / 12)

    def test_all_subsets_and_gate(self):
        self.assertEqual(len(set(sim.VARIANTS)), 31)
        reference = dict(net=10, use=40, sd=10, dd=100)
        row = dict(net=11, use=41, sd=8, dd=110, wins=15)
        self.assertTrue(score.qualifies(row, reference))
        for key, value in dict(net=10, use=40, sd=8.1, dd=111, wins=14).items():
            self.assertFalse(score.qualifies(dict(row, **{key: value}), reference))
        weights = score.resampling_weights(103)
        self.assertTrue(np.all(weights.sum(axis=1) == 103))

    def test_matched_paths_and_year_selection(self):
        paths, weeks = [], []
        for case, starts in sim.CASES.items():
            for sec in starts:
                for label in sim.LABELS:
                    key = dict(label=label, case=case, second=sec)
                    yearly = [25 if label == "A" else sec, 40 if label == "B" else sec]
                    for year, net in zip(("2025", "2026", "all"), [*yearly, sum(yearly)]):
                        paths.append(
                            dict(
                                **key,
                                period=year,
                                net=net,
                                utilization=40 + int(label in ("A", "B")),
                                drawdown=100,
                                overnight=20,
                                buys=10,
                                buy_days=8,
                                active=15,
                                costs=8,
                                fallback=0,
                            )
                        )
                    if case == "base":
                        weeks.append(dict(**key, first=yearly[0], last=yearly[1]))
        paths = pd.DataFrame(paths)
        result, choice, passed = score.score(paths, pd.DataFrame(weeks))
        self.assertEqual(choice, "A")
        self.assertFalse(passed)
        self.assertEqual(len(result), 105)
        copies = [
            paths[(paths.case == "base") & (paths.second == sec)]
            .drop(columns=["case", "second"])
            .assign(trial=k)
            for k, sec in enumerate([0, 10, *range(10)], -2)
        ]
        jitter = pd.concat(copies, ignore_index=True)
        self.assertEqual(len(report.validate(paths, jitter)), 1050)
        jitter.loc[0, "net"] += 1
        with self.assertRaises(AssertionError):
            report.validate(paths, jitter)
