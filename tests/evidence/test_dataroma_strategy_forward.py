import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import dataroma_strategy_forward as study
from quantlab.domain import Bar
from quantlab.engine import DEFAULT_RISK
from quantlab.storage import Store


class StrategyForwardTests(unittest.TestCase):
    def test_freezes_winner_before_entry_and_measures_each_close_once(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Store(temp)
            spec = {"strategy": "overnight", "risk": DEFAULT_RISK,
                    "params": {"weekday": "all"}, "symbols": ["GPI"]}
            winner_id = store.create_run(spec)
            hold_id = store.create_run({"strategy": "buy_hold", "risk": {**DEFAULT_RISK, "position_fraction": 1}})
            result = {
                "symbol": "GPI", "name": "Close to next open", "strategy": "overnight",
                "start": "2026-11-03", "end": "2026-11-30", "trades": 2, "status": "complete",
                "net_pnl": 10, "run_id": winner_id,
                "comparisons": [{"symbol": "GPI", "net_pnl": 20, "run_id": hold_id}],
            }
            store.save_stock_batch("batch", {"study": "dataroma", "feed": "sip",
                                             "symbols": ["GPI"], "outcomes": [result]})
            cohort = study.enroll(store, "batch", datetime.fromisoformat("2026-12-01T21:00:00+00:00"))
            self.assertEqual(cohort["entry_session"], "2026-12-02")
            self.assertEqual(cohort["exits"], {"1": "2026-12-02", "5": "2026-12-08", "20": "2026-12-30"})
            self.assertEqual(study.enroll(
                store, "batch", datetime.fromisoformat("2026-12-03T22:00:00+00:00"),
            ), cohort)
            schedule = study.sessions("XNYS", cohort["entry_session"], cohort["exits"]["20"])
            bars = [
                Bar("GPI", ts.isoformat(), price, price, price, price, 100, day, close.isoformat())
                for day, (opens, close) in schedule.items()
                for ts, price in ((opens, 100 if day == cohort["entry_session"] else 110),
                                  (close - timedelta(minutes=5), 110))
            ]
            with patch.object(study, "Alpaca") as alpaca:
                download = alpaca.return_value.history
                first_close = schedule[cohort["entry_session"]][1]
                study.measure(store, first_close + timedelta(minutes=15))
                download.assert_not_called()
                download.return_value = [bars[0]]
                due = study.measure(store, first_close + timedelta(minutes=16))
                self.assertEqual(due["measured"], 0)
                self.assertEqual(len(due["pending"]), 1)
                download.return_value = bars
                self.assertEqual(study.measure(store, first_close + timedelta(minutes=16))["measured"], 1)
                first = study.report(store)[0]["pairs"][0]["returns"]["1"]
                self.assertEqual((first["open_positions"], first["closed_trades"]), (1, 0))
                self.assertAlmostEqual(first["hold_return"], 100 * (1.1 / 1.0004 - 1))
                final = schedule[cohort["exits"]["20"]][1] + timedelta(minutes=16)
                self.assertEqual(study.measure(store, final)["measured"], 2)
                self.assertEqual(study.measure(store, final)["measured"], 0)
            pair = study.report(store)[0]["pairs"][0]
            self.assertEqual(pair["winner"]["run_id"], winner_id)
            self.assertEqual(pair["returns"]["1"], first)
            self.assertEqual(pair["returns"]["5"]["closed_trades"], 4)
            self.assertEqual(pair["returns"]["20"]["closed_trades"], 19)
