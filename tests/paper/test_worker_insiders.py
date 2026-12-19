import json
import sys
import unittest
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]
from datetime import UTC, datetime

import pandas as pd
from insider_shadows import step
from prepare_insider_portfolio import candidates, classify
from test_research import temporary

from quantlab.paper_basket import PaperBasket
from quantlab.storage import Store
from quantlab.worker_insiders import (
    PULLBACK,
    RECOVERY,
    horizon,
    limit,
    previous,
    valid,
)


def pick(ticker="XYZ", strategy=RECOVERY):
    return dict(
        strategy=strategy,
        ticker=ticker,
        filed="2026-12-11",
        value=125000,
        relative20=-0.07,
        reason="Eligible",
        accepted="2026-12-11T19:00:00+00:00",
        seen="2026-12-14T22:00:00+00:00",
        accession="0001000000-26-123456",
        weak=True,
        solvent=True,
        red=3,
        available=4,
    )


def plan(day, rows):
    return dict(
        entry=day,
        signal=previous(day),
        coverage=503,
        generated=previous(day) + "T23:00:00+00:00",
        picks=rows,
        candidates=rows,
        prices={"OLD": {"excess3": -0.04}},
    )


class PaperTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(self.enterContext(temporary()))
        self.folder = self.store.root / "portfolio-insiders"
        self.folder.mkdir()
        (self.folder / "paper.enabled").touch()
        self.save("2026-12-15", [pick()])
        self.orders = []
        self.broker = Mock()
        self.broker.get.side_effect = self.get
        self.broker.history.return_value = []
        self.broker.order.side_effect = self.orders.append
        self.broker.quotes.side_effect = lambda names: dict(
            quotes={s: dict(t=self.clock, bp=99, ap=100) for s in names}
        )
        self.clock = "2026-12-15T14:32:00+00:00"
        self.positions = []
        self.worker = self.restart()

    def save(self, day, rows):
        (self.folder / (day + ".json")).write_text(json.dumps(plan(day, rows)))

    def restart(self):
        w = PaperBasket(self.store)
        w.weekly.opening_prices = lambda *args: {s: D(100) for s in args[-1]}
        return w

    def get(self, path):
        if path == "/account":
            return dict(id="paper", equity="10000", cash="8500")
        if path == "/clock":
            return dict(is_open=True, timestamp=self.clock)
        if path == "/positions":
            return self.positions
        if path.startswith("/assets/"):
            return dict(tradable=True, status="active", fractionable=True)
        if path.startswith("/orders:"):
            return self.fill
        return []

    def seed(self, t="OLD", day="2026-12-07", s=PULLBACK):
        self.positions.append(dict(symbol=t, qty="3"))
        with self.store.connect() as db:
            db.execute(
                "INSERT INTO paper_basket_orders VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (t, "paper", s, t, day, "buy", "filled", "3", "100", 5, "fixture"),
            )

    def test_limit_no_reentry_and_restart(self):
        self.worker.cycle(self.broker)
        (order,) = self.orders
        self.assertEqual(order["symbol"], "XYZ")
        self.assertEqual(order["type"], "limit")
        self.assertEqual(D(order["notional"]), 450)
        self.fill = dict(status="filled", filled_qty="4.5", filled_avg_price="100")
        self.positions.append(dict(symbol="XYZ", qty="4.5"))
        self.restart().cycle(self.broker)
        self.assertEqual(len(self.orders), 1)

    def test_insider_window_outlasts_weekly_cutoff(self):
        self.clock = "2026-12-15T14:44:20+00:00"
        self.worker.cycle(self.broker)
        self.assertEqual([o["symbol"] for o in self.orders], ["XYZ"])
        self.fill = dict(id="late", status="new", filled_qty="0", filled_avg_price=None)
        self.worker.cycle(self.broker)
        self.broker.cancel.assert_not_called()
        self.clock = "2026-12-15T14:45:00+00:00"
        self.worker.cycle(self.broker)
        self.broker.cancel.assert_called_once_with("late")

    def test_slot_priority(self):
        self.save("2026-12-15", [pick("NNN", PULLBACK), pick("XYZ"), pick("AAA", PULLBACK)])
        self.worker.cycle(self.broker)
        self.assertEqual(
            [(o["symbol"], D(o["notional"])) for o in self.orders],
            [("XYZ", 450), ("NNN", 300), ("AAA", 150)],
        )

    def test_missing_or_late_plan_or_opening_bar(self):
        self.worker.weekly.opening_prices = lambda *args: {}
        self.worker.cycle(self.broker)
        self.clock = "2026-12-15T14:45:00+00:00"
        self.restart().cycle(self.broker)
        self.clock = "2026-12-16T14:32:00+00:00"
        self.restart().cycle(self.broker)
        self.assertEqual(self.orders, [])

    def test_partial_sale_then_confirm_before_next_open(self):
        self.seed()
        self.seed("DEF", s=RECOVERY)
        self.seed("AAPL", s="mean_reversion")
        self.worker.cycle(self.broker)
        self.assertEqual([(x["symbol"], x["side"]) for x in self.orders], [("OLD", "sell")])
        self.fill = dict(status="partially_filled", filled_qty="1", filled_avg_price="100")
        self.positions[0]["qty"] = "2"
        self.restart().cycle(self.broker)
        self.assertEqual(len(self.orders), 1)
        self.fill = dict(status="filled", filled_qty="3", filled_avg_price="100")
        self.positions.pop(0)
        self.restart().cycle(self.broker)
        self.assertEqual(len(self.orders), 1)
        self.save("2026-12-16", [])
        self.clock = "2026-12-16T14:32:00+00:00"
        self.restart().cycle(self.broker)
        self.assertEqual(len(self.orders), 2)
        self.assertEqual(self.orders[1]["symbol"], "XYZ")
        self.assertEqual(D(self.orders[1]["notional"]), 300)

    def test_tenth_close_does_not_depend_on_feed(self):
        self.seed(day="2026-12-02")
        self.clock = "2026-12-15T20:56:00+00:00"
        (self.folder / "paper.enabled").unlink()
        self.restart().cycle(self.broker)
        self.assertEqual([(x["symbol"], x["side"]) for x in self.orders], [("OLD", "sell")])

    def test_no_sale_if_target_out_of_band(self):
        for s in ["OLD", "NNN", "DDD"]:
            self.seed(s)
        self.worker.weekly.opening_prices = lambda *args: {"XYZ": D("88")}
        self.worker.cycle(self.broker)
        self.assertFalse(self.orders)

    def test_incomplete_plan(self):
        self.assertFalse(valid(plan("2026-12-15", [dict(pick(), solvent=False)]), "2026-12-15"))
        self.assertFalse(
            valid(plan("2026-12-15", [dict(pick(), seen="2026-12-16T04:30:00Z")]), "2026-12-15")
        )
        self.assertEqual(horizon("2026-12-02")[-1], "2026-12-15")

    def test_real_shared_ceiling(self):
        for t in (RECOVERY, PULLBACK, "mean_reversion"):
            self.assertEqual(
                limit(dict(cap=D(500)), t, "A", {PULLBACK: D(751)}, {"B", "C"})["budget"], 0
            )

    def test_shadow_only_uses_following_session_prices(self):
        signal = plan("2026-12-15", [pick()])
        next_day = plan("2026-12-16", [])
        next_day["prices"]["XYZ"] = {"open": [100], "close": [105]}
        state = dict(realized=0, net=0, high=0, drawdown=0, held={}, closed=[])
        step(state, "selective", signal, next_day)
        self.assertAlmostEqual(state["net"], 450 * (1.05 * 0.9992 / 1.0008 - 1) - 0.02)
        self.assertFalse(self.orders)

    def test_filing_values_and_timestamps(self):
        source = dict(
            reporting_owners=[dict(roles=["officer"])],
            transaction_code="P",
            ownership="D",
            form="4",
            filing_indicates_10b5_1_plan=False,
            equity_swap="0",
            security="Common Stock",
            accepted_at_utc="2026-12-11T19:00:00Z",
            accession="one",
            transaction_date="2026-12-10",
            reported_value_usd="60000",
            issuer_cik="101",
        )
        row = dict(
            source_record=source,
            source_id="1",
            first_observed_at_utc="2026-12-14T20:00:00Z",
            filed="2026-12-11",
            ticker="X",
            source_url="u",
        )
        later = datetime(2026, 12, 15, tzinfo=UTC)
        self.assertFalse(candidates([row, row], later))
        rows = [row, dict(row, source_id="2")]
        self.assertEqual(candidates(rows, later)[0]["value"], 120000)
        self.assertFalse(candidates(rows, datetime(2026, 12, 13, tzinfo=UTC)))
        for k, v in [
            ("form", "4/A"),
            ("ownership", "I"),
            ("equity_swap", "1"),
            ("filing_indicates_10b5_1_plan", True),
        ]:
            self.assertFalse(
                candidates([dict(r, source_record=dict(source, **{k: v})) for r in rows], later)
            )

    def test_signal_selection(self):
        prices = pd.DataFrame({"X": [100] * 63 + [95], "SPY": [100] * 64})
        row = dict(ticker="X")

        def score():
            return dict(weak=True, solvent=True, notice=False)

        self.assertEqual(
            classify(row, list(range(64)), prices, prices * 1e6, 0, False, score), "Eligible"
        )
        self.assertEqual(row["strategy"], RECOVERY)
