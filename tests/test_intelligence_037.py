"""Synthetic tests for the offline 037 factorial."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import intelligence_037 as research


class IntelligenceTests(unittest.TestCase):
    def test_grid(self):
        labels = research.LABELS
        self.assertEqual(len(set(labels)), 32)
        self.assertEqual(labels[:6], ["control", *"ABCDE"])
        self.assertEqual(labels[-1], "ABCDE")
        for letter in "ABCDE":
            self.assertEqual(sum(letter in label for label in labels), 16)

    def test_failed_break_requires_reentry(self):
        band = list(range(10, 20))
        self.assertEqual(research.reversal(band + [8, 9, 10]), 1)
        self.assertEqual(research.reversal(band + [21, 22, 18]), -1)
        for trail in [[21, 22, 20], [9, 20, 15], [15, 16, 17], [9, 9, np.nan]]:
            self.assertEqual(research.reversal(band + trail), 0)

    def test_caps_and_opposing_votes(self):
        self.assertEqual(research.resize(500, 5), 750)
        self.assertEqual(research.resize(500, -5), 250)
        self.assertEqual(research.resize(950, 1), 1000)
        self.assertEqual(research.resize(420, 0), 420)

    def test_trailing_results_exclude_today_and_outdated_trades(self):
        def row(day, arm, net):
            return dict(exit=day, arm=arm, net=net, amount=100)

        t = [row("01", "joint", 1000)]
        t.extend(row("03", a, r) for a, r in zip(research.ARMS, [2, 1, 0, -1]) for _ in range(8))
        t.append(row("04", "joint", 1000))
        votes = research.rankings(t, "02", "04")
        self.assertEqual(votes, dict(adaptive=1, mix=0, followers=0, joint=-1))
        self.assertEqual(research.rankings(t[:-2], "02", "04"), {})

    def test_only_completed_inputs_and_partner_cross_signal(self):
        dates = pd.bdate_range("2025-01-02", periods=63)
        prices = pd.DataFrame(
            {"SPY": np.arange(63) + 100, "X": np.arange(63) + 50, "Y": 100 - np.arange(63) * 0.1},
            index=dates,
        )
        vol = prices * 10
        picks = [
            SimpleNamespace(arm=a, ticker=s)
            for a, s in [("joint", "X"), ("joint", "Y"), ("adaptive", "X"), ("mix", "Y")]
        ]
        market = SimpleNamespace(
            days=dates,
            dates=dates.strftime("%Y-%m-%d"),
            weeks={61: picks},
            sectors={2025: {"X": "a", "Y": "b"}},
        )
        signals = pd.DataFrame(
            dict(ticker=["X"], filed=[market.dates[59]], signal=[market.dates[61]])
        )
        with (
            patch.object(research.base.ref.weekly, "load", return_value=(prices, None, vol, None)),
            patch.object(research.base.ref.old, "source", return_value=signals),
        ):
            rows = list(research.votes(market))
            self.assertEqual([x["A"] for x in rows], [0, 0, -1, 1])
            self.assertFalse(any(x["support"] for x in rows))
            prices.iloc[61:] = 1
            vol.iloc[61:] = 0
            self.assertEqual(rows, list(research.votes(market)))
            signals["signal"] = market.dates[60]
            self.assertEqual(list(research.votes(market))[2]["D"], 1)

    def test_train_only(self):
        train = pd.DataFrame(
            dict(net=[200, 150, 99], passes=[False, True, True]), index=list("ABC")
        )
        self.assertEqual(research.choose(train), "B")
        self.assertEqual(research.choose(train.assign(passes=False)), "control")

    def test_identical_paths_never_pass(self):
        days = pd.bdate_range("2025-01-02", periods=488)
        paths = []
        daily = {"day": days}
        for label in research.LABELS:
            for sec in (0, 5, 10, 15):
                daily[f"{label}/{sec}"] = np.full(len(days), 10000.0)
                for case in ("base", "strict", "slow", "double"):
                    for period in ("2025", "2026", "all"):
                        paths.append(
                            dict(
                                label=label,
                                case=case,
                                second=sec,
                                period=period,
                                net=0,
                                drawdown=0,
                                utilization=0,
                                buys=0,
                                active=0,
                                costs=0,
                                fallback=0,
                            )
                        )
        with tempfile.TemporaryDirectory() as tmp, patch.object(research, "OUT", Path(tmp)):
            (research.OUT / "inputs.json").write_text("{}")
            pd.DataFrame(paths).to_csv(research.OUT / "paths.csv", index=False)
            pd.DataFrame(daily).to_csv(research.OUT / "daily.csv", index=False)
            research.summarize()
            screen = pd.read_csv(research.OUT / "screen.csv")
            self.assertFalse(screen.passes.any())
            self.assertEqual(list(screen.loc[screen.selection, "label"]), ["control"])
            self.assertIn("ABCDE", (research.OUT / "tables.md").read_text(encoding="utf-8"))

    def test_single_lucky_week_removed(self):
        weeks = pd.DataFrame(
            {
                f"{name}/{s}": [0, 1 if name == "A" else 0, 0, 0]
                for name in ("control", "A")
                for s in range(0, 20, 5)
            }
        )
        r = research.paired(weeks, np.ones((4, 4)), "A")
        self.assertEqual((r["trimmed"], r["wins"]), (0, 4))
