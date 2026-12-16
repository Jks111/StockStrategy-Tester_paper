"""Fixed expectations from the separate cycle 003 and weekly paper calculations."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts" / "experiments")]

import insider_context_010 as context
import peer_network_003 as research

from quantlab.strategies.weekly_adaptive import voting


def sample():
    days = pd.bdate_range("2025-01-02", periods=131)
    tickers = [f"T{i:03}" for i in range(303)]
    rng = np.random.default_rng(20261215)
    changes = rng.normal(0.0003, 0.015, (131, 304))
    prices = pd.DataFrame(
        100 * (1 + changes).cumprod(axis=0), index=days, columns=tickers + ["SPY"]
    )
    dollars = pd.DataFrame(30e6, index=days, columns=prices.columns)
    members = pd.DataFrame({"ticker": tickers, "start": days[0], "end": pd.NaT})
    members.loc[300, "start"] = days[1]
    members.loc[301, "end"] = days[-1]
    dollars.loc[:, "T302"] = 20e6
    panel = pd.DataFrame(
        [("T000", "T001", "2025-04-15", "9999-12-31", 0.4)],
        columns=["reporter", "counterparty_ticker", "filed", "next_report", "share"],
    )
    return prices, dollars, members, panel


class SharedSignalTests(unittest.TestCase):
    def test_weekly_picks_and_research_diagnostics(self):
        prices, dollars, members, panel = sample()
        data, corr, edges = research.signals(prices, dollars, members, panel)
        self.assertEqual(list(data.index), [f"T{i:03}" for i in range(300)])
        self.assertEqual(len(edges), 1)
        self.assertEqual(data.at["T000", "driver"], "T244@3 T268@1")
        self.assertAlmostEqual(corr.at["T000", "T001"], 0.5033480195152148)
        self.assertAlmostEqual(data.at["T038", "peer"], 0.002522250055541076)
        self.assertAlmostEqual(data.at["T112", "lag"], 0.004799789369819933)
        self.assertAlmostEqual(data.at["T000", "customer"], 0.00517331103349794)
        expected = ["T112", "T048", "T245", "T239", "T205", "T123"]
        picks = research.selections(data, corr, 0, True)
        self.assertEqual(picks["two_vote"], expected)
        self.assertEqual(picks["split"], ["T038", "T160", "T121", "T201", "T000"])
        self.assertEqual(voting(prices, dollars, members), expected)

    def test_weekly_data_guards(self):
        prices, dollars, members, panel = sample()
        for select in (voting, lambda p, d, m: research.signals(p, d, m, panel)):
            with self.assertRaisesRegex(ValueError, "aligned"):
                select(prices, dollars.iloc[::-1], members)
            with self.assertRaisesRegex(ValueError, "coverage"):
                select(prices, dollars, members.iloc[:299])

    def test_capacity_includes_exit_day_and_respects_minimum(self):
        active = {"A": (10, 450), "B": (12, 300)}
        controls = {"X": 10, "Y": 12}
        self.assertEqual(context.entry_capacity(active, controls, "A", 10)[2], 0)
        self.assertEqual(context.entry_capacity(active, controls, "C", 10)[2], 150)
        self.assertEqual(
            context.entry_capacity(active, controls, "A", 11),
            ({"B": (12, 300)}, {"Y": 12}, 600),
        )
        recovery = {"A": (10, 450, True), "B": (11, 450, True)}
        self.assertEqual(context.entry_capacity(recovery, {}, "C", 10)[2], 0)
        full = {k: (11, 150) for k in "ABC"}
        self.assertEqual(context.entry_capacity(full, {}, "D", 10)[2], 0)
