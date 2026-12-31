"""Synthetic tests of study 038. No broker, files or archived data required."""

import sys
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import cooperation_038 as study


@dataclass(frozen=True)
class Plan:
    arm: str
    ticker: str
    end: int


def trade(net, sender="", regime="1010", day="2025-03-10"):
    return study.Evidence(day, 100, net, {sender} if sender else set(), regime)


class CooperationTests(unittest.TestCase):
    def test_strictly_prior_trailing_year(self):
        rows = [
            trade(1, day=d)
            for d in ["2025-03-09", "2025-03-10", "2026-03-08", "2026-03-09", "2026-03-10"]
        ]
        self.assertEqual(study.settled(rows, "2026-03-09"), rows[1:3])

    def test_confirmation_and_warning_require_evidence(self):
        positive = [trade(2, "joint")] * 6
        negative = [trade(-2, "mix")] * 6
        rows = positive + negative
        self.assertEqual(study.learn(rows, {"joint", "mix"}, "1010"), (1, -1, 0))
        self.assertEqual(study.learn(rows, {"joint"}, "0000"), (1, 0, 0))
        self.assertEqual(study.learn(rows, {"mix"}, "0000"), (0, -1, 0))
        self.assertEqual(study.learn(rows[1:], {"joint", "mix"}, "0000"), (0, 0, 0))
        self.assertEqual(
            study.learn([trade(0.20, "mix")] * 6 + [trade(0)] * 6, {"mix"}, "0000"), (0, 0, 0)
        )

    def test_specialization_excludes_other_states(self):
        rows = [trade(1)] * 7 + [trade(-100, regime="1111")] * 8
        self.assertEqual(study.learn(rows, set(), "1010"), (0, 0, 0))
        self.assertEqual(study.learn(rows, set(), "1111"), (0, 0, -1))
        self.assertEqual(study.learn(rows + [trade(1)], set(), "1010"), (0, 0, 1))

    def test_replacement_does_not_change_joint_or_original(self):
        plans = [
            Plan("adaptive", "A", 5),
            Plan("adaptive", "B", 5),
            Plan("mix", "C", 5),
            Plan("joint", "D", 3),
        ]
        scores = {(a, s): 0 for a in ["mix", "adaptive"] for s in "ABC"}
        scores["adaptive", "A"] = -1
        scores["adaptive", "B"] = 3
        self.assertEqual(study.swap(plans, scores), plans)
        scores["adaptive", "C"] = 1
        self.assertEqual(study.swap(plans, scores), [Plan("adaptive", "C", 5), *plans[1:]])
        self.assertEqual(plans[0].ticker, "A")

    def test_only_spare_cash_for_reversal(self):
        trial = object.__new__(study.Trial)
        trial.changes = "E"
        trial.i = 0
        trial.m = SimpleNamespace(reversal38={0: [("r", 1, 2)]})
        trial.schedule = [10]
        trial.context = Mock()
        trial.later = Mock()
        trial.used = [0, 0, 100]
        trial.r_count = 1
        trial.shadow = [SimpleNamespace(amount=5000)]
        with patch.object(study.prior.Trial, "allocate"):
            trial.allocate()
            trial.later.assert_not_called()
            trial.shadow[0].amount = 4999
            trial.allocate()
            trial.later.assert_called_once_with("r", 1, 2, "reserve")
            self.assertEqual(trial.caps, [0, 0, 901])
            self.assertEqual(trial.start, 10)

    def test_joint_screen(self):
        table = pd.DataFrame(
            [[50, 50, 100], [51, 50, 100], [50, 51, 100], [51, 51, 111], [51, 51, 110]],
            index=["control", "A", "B", "C", "D"],
            columns=["net", "utilization", "drawdown"],
        )
        self.assertEqual(list(study.qualify(table)), [False, False, False, False, True])
