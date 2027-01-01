"""Synthetic tests for the simulation-only information experiment."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/experiments")]
import information_039 as study

source = study.inputs


class InformationTests(unittest.TestCase):
    def test_interim_prior_year_eps_is_never_an_actual(self):
        row = dict(eps="$0.75", epsForecast="$0.18", surprise="N/A", time="time-pre-market")
        self.assertFalse(source.confirmed(row))
        row.update(time="time-not-supplied")
        self.assertFalse(source.confirmed(row))
        row.update(surprise="316.67")
        self.assertTrue(source.confirmed(row))
        row.update(surprise="315.67")
        self.assertFalse(source.confirmed(row))

    def test_two_forecasts_must_agree_on_threshold(self):
        row = dict(eps="$1.03", epsForecast="$1.00", surprise="3.00", time="time-not-supplied")
        self.assertTrue(source.confirmed(row))
        for invalid in [
            dict(epsForecast="$0.00"),
            dict(eps="$1.02", surprise="2.00"),
            dict(eps="N/A"),
            dict(time="time-after-hours"),
        ]:
            self.assertFalse(source.confirmed({**row, **invalid}))

    def test_eps_parsing(self):
        self.assertAlmostEqual(source.eps("$1.42"), 1.42)
        self.assertEqual(source.eps("($0.08)"), -0.08)
        self.assertTrue(np.isnan(source.eps("N/A")))
        self.assertTrue(np.isnan(source.eps(None)))

    def test_pre_release_boundary_accounts_for_dst(self):
        for day, hour in [("2025-01-02", 9), ("2026-07-07", 8)]:
            row = SimpleNamespace(
                timing="time-pre-market", date=day, forecast_time=f"{day}T{hour:02}:00:00Z"
            )
            self.assertFalse(study.early_forecast(row))
            row.forecast_time = f"{day}T{hour - 1:02}:59:59Z"
            self.assertTrue(study.early_forecast(row))

    def test_links_are_directed_and_peers_are_separate(self):
        industry = {"AAA": "a", "BBB": "a", "CCC": "c"}
        self.assertEqual(source.related("PG", "WMT", industry), "customer")
        self.assertEqual(source.related("WMT", "PG", industry), "supplier")
        self.assertEqual(source.related("AAA", "BBB", industry), "peer")
        self.assertIsNone(source.related("AAA", "CCC", industry))
        self.assertIsNone(source.related("AAA", "AAA", industry))

    def test_contract_selection_and_incomplete_signal(self):
        names = source.contracts("2025-01-03", 591)
        self.assertEqual(len(set(names)), 6)
        self.assertEqual(names[1], "SPY250110P00590000")
        self.assertEqual(names[4], "SPY250110C00590000")
        row = SimpleNamespace(puts=200, calls=100, short_iv=24, vix=21)
        self.assertTrue(study.fear(row))
        row.calls = np.nan
        self.assertFalse(study.fear(row))
        row.calls = 100
        row.short_iv = 21
        self.assertFalse(study.fear(row))
        self.assertFalse(study.fear(None))

    def test_disagreement_only_on_strictly_better_trend(self):
        self.assertTrue(study.disagreement(0.02, 0.04))
        self.assertFalse(study.disagreement(0.02, 0.02))
        self.assertFalse(study.disagreement(np.nan, 0.02))

    def test_portfolio_order_and_control(self):
        pair = SimpleNamespace(kind="peer")
        signals = {"B": (pair, 2), "A": ("issuer", 1), "opposite": ("unused", 3)}
        self.assertEqual(study.selected("control", signals), [])
        self.assertEqual(study.selected("ABCDE", signals), [("issuer", 1), (pair, 2)])
        self.assertEqual(study.selected("linked", signals), [])
        self.assertEqual(study.selected("peers", signals), [(pair, 2)])
        self.assertEqual(study.selected("opposite", signals), [("unused", 3)])

    def test_capped_top_up_and_shared_reservation(self):
        t = object.__new__(study.Trial)
        t.variant = "A"
        t.i = 0
        r = SimpleNamespace(rule="A", symbol="XYZ")
        t.m = SimpleNamespace(signals39={0: {"A": (r, 2)}}, opens={"XYZ": [100]})
        t.context = Mock()
        t.later = Mock()
        t.sector = Mock(return_value="example")
        t.orders = [{}]
        t.blocked = set()
        t.shadow = [SimpleNamespace(amount=6400)]
        t.schedule = [10]
        t.used = [0, 0, 500]
        with patch.object(study.prior.Trial, "allocate"):
            t.allocate()
            t.later.assert_not_called()
            t.shadow[0].amount = 6100
            t.allocate()
            self.assertEqual(t.caps, [0, 0, 900])
            t.later.assert_called_once_with(r, 2, 2, "reserve")
            self.assertEqual(t.event_goal("XYZ", 2, 1000), 600)
