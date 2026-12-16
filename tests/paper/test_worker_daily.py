import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab import worker_daily
from quantlab.paper_basket import PaperBasket
from quantlab.storage import Store


class WorkerDailyTests(unittest.TestCase):
    def test_partial_fills_cross_helsinki_midnight_and_use_prior_cost(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder)
            PaperBasket(store)
            with store.connect() as db:
                db.executemany("INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
                    ("in", "paper", "overnight", "GPI", "2026-11-19", "buy", "filled", "3", "104", 0, "Entry"),
                    ("out", "paper", "overnight", "GPI", "2026-11-19", "sell", "filled", "2", "120", 0, "Exit"),
                ])
                for stamp, kind, message, context in [
                    ("2026-11-19T21:58:00+00:00", "signal", "Entry", {"side": "buy"}),
                    ("2026-11-19T21:59:00+00:00", "intent", "Entry", {"order_id": "in", "side": "buy"}),
                    ("2026-11-19T21:59:30+00:00", "broker", "partially_filled",
                     {"order_id": "in", "filled_qty": "2", "average_fill": "100"}),
                    ("2026-11-19T22:00:30+00:00", "broker", "partially_filled",
                     {"order_id": "in", "filled_qty": "2", "average_fill": "100"}),
                    ("2026-11-19T22:01:00+00:00", "broker", "filled",
                     {"order_id": "in", "filled_qty": "3", "average_fill": "104"}),
                    ("2026-11-19T22:04:00+00:00", "submitted", "Exit", {"order_id": "out", "side": "sell"}),
                    ("2026-11-19T22:05:00+00:00", "broker", "filled",
                     {"order_id": "out", "filled_qty": "2", "average_fill": "120"}),
                    ("2026-11-19T22:06:00+00:00", "decision", "Waiting for a fresh quote", {}),
                    ("2026-11-19T22:07:00+00:00", "decision", "Waiting for a fresh quote", {}),
                ]:
                    db.execute("""INSERT INTO worker_journal(time,kind,strategy,symbol,message,context)
                                  VALUES (?,?,?,?,?,?)""",
                               (stamp, kind, "overnight", "GPI", message, json.dumps(context)))
            first = worker_daily.save_report(store, "paper", "2026-11-19")["report"]
            second = worker_daily.save_report(store, "paper", "2026-11-20")["report"]
            self.assertEqual((first["summary"]["signals"], first["summary"]["submitted"]), (1, 1))
            self.assertEqual((first["summary"]["buys"], first["summary"]["sells"]), (1, 0))
            self.assertEqual(first["holdings"][0]["cost"], 200)
            self.assertEqual((second["summary"]["buys"], second["summary"]["sells"]), (1, 1))
            self.assertEqual(second["fills"][0]["price"], 112)
            self.assertEqual(second["summary"]["realized"], 40)
            self.assertAlmostEqual(second["summary"]["net"], 39.98)
            self.assertEqual(second["holdings"][0]["cost"], 112)
            self.assertEqual(second["decisions"], [["Waiting for a fresh quote", 2]])
            loaded = worker_daily.saved_report(Store(folder), None, "2026-11-20")
            self.assertEqual(loaded["report"], second)
            self.assertEqual([row["day"] for row in loaded["saved"]], ["2026-11-20", "2026-11-19"])
            worker_daily.save_report(store, None, "2026-11-20")
            self.assertEqual(store.overview()["counts"]["worker_daily_reports"], 2)
