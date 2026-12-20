import json
import sys
import unittest
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_research import temporary

from quantlab.domain import instant
from quantlab.paper_basket import STRATEGY_LIMITS, PaperBasket, shared_budget
from quantlab.storage import Store
from quantlab.strategies.insiders import RECOVERY
from quantlab.weekly_trial import Book, quote_limit, replay
from quantlab.weekly_watch import MarketData, WeeklyWatch, comparison, snapshot
from quantlab.worker_weekly import ADAPTIVE, JOINT, MIX

DAY = "2026-12-14"
OPEN = instant(DAY + "T14:30:00Z")


def seed(names="XY", picks=None):
    plan = dict(entry=DAY, signal="2026-12-11", picks=picks or {MIX: list(names)})
    funds = shared_budget(dict(equity="10000", cash="10000"), 10, D(0))
    return snapshot(plan, STRATEGY_LIMITS, funds, {}, {}, {}, set(), {})


def quote(sec, ask="100", size=100):
    return dict(at=sec, ask=str(ask), bid=str(D(ask) - D("0.02")), size=str(size), bid_size="100")


def frame(sec, names="XY", qs=None, close="100"):
    bars = {s: {"0": ["100", close]} for s in names}
    return dict(
        second=sec, bars=bars, quotes=qs if qs is not None else {s: quote(sec) for s in names}
    )


def run(frames, at=300, tape=None, **kwargs):
    return replay(dict(seed=seed(**kwargs), frames=frames), at, tape)


class EntryTests(unittest.TestCase):
    def test_existing_recovery_uses_the_same_pool_as_mean_reversion(self):
        funds = shared_budget(dict(equity="10000", cash="2550"), 10, D("450"))
        plan = dict(entry=DAY, signal="2026-12-11", picks={MIX: ["X"]})
        s = snapshot(plan, STRATEGY_LIMITS, funds, {RECOVERY: D("450")}, {}, {}, set(), {})
        self.assertEqual(s["available"], 50000)

    def test_known_ineligible_and_corrected_first_bar(self):
        delayed = frame(60, qs={})
        later = frame(80)
        later["assets"] = {"X": True, "Y": False}
        later["bars"]["X"]["0"] = ["104", "105"]
        result = run([delayed, later])["selective"]["rows"]
        self.assertEqual(result[0]["open"], "100")
        self.assertTrue(result[0]["eligible"])
        self.assertEqual(result[1]["status"], "ineligible")

    def test_selective_rule_and_band(self):
        def limit(sec, close, ask, last="100"):
            return quote_limit("selective", D(100), D(close), D(last), D(ask), sec)

        self.assertEqual(limit(60, "100.1", "100.1"), 101)
        self.assertIsNone(limit(59, "100.1", "100.1"))
        self.assertIsNone(limit(60, "100.1", "100"))
        self.assertIsNone(limit(79.99, "100", "100"))
        self.assertEqual(limit(80, "100", "100", "100.019"), D("99.81"))
        self.assertEqual(limit(85, "100", "100", "105"), 101)
        self.assertIsNone(limit(85, "100", "101.01"))
        self.assertIsNone(limit(85, "100", "98.99"))
        self.assertIsNone(limit(300, "100", "100"))

    def test_frozen_redistribution_late_bar_cannot_spend_twice(self):
        frames = [frame(80, "XY"), frame(100, "XYZ")]
        result = run(frames, 100, names="XYZ")
        new = result["selective"]
        self.assertEqual([r["target"] for r in new["rows"]], [90000, 90000, 0])
        self.assertEqual(new["rows"][-1]["status"], "missing")
        self.assertEqual(new["reserved"], 179998)
        self.assertEqual(new["available"], 0)
        self.assertEqual(result["original"]["rows"][0]["target"], 60000)
        audited = run(frames, tape={s: [quote(81, "99.5")] for s in "XYZ"}, names="XYZ")
        self.assertEqual(audited["selective"]["redistributed"], 59998)
        self.assertEqual(audited["selective"]["fills"], 2)

    def test_only_proposed_allows_pending_other_stock(self):
        frames = [
            frame(80, qs={"X": quote(80)}),
            frame(100, qs={"X": quote(100, "102"), "Y": quote(100)}),
        ]
        result = run(frames, 100)
        self.assertEqual(result["original"]["submitted"], 1)
        self.assertEqual(result["selective"]["submitted"], 2)
        self.assertEqual(result["selective"]["reserved"], 179998)
        self.assertEqual(result, run(frames + frames[1:], 100))
        released = run([frames[0], frame(100, qs={"X": quote(99), "Y": quote(100)})], 100)
        self.assertEqual(released["original"]["submitted"], 2)
        self.assertEqual(released["original"]["fills"], 1)

    def test_partial_depth_use_and_cutoff_release(self):
        result = run([frame(80), frame(100, qs={"X": quote(100, "99.5", 1)})], 100)["selective"]
        self.assertEqual(result["rows"][0]["status"], "partial")
        self.assertEqual(result["spent"], 9950)
        self.assertEqual(result["reserved"], 179998 - 9950)
        result = run([frame(80), frame(100, qs={"X": quote(100, "99.5", 1)})])["selective"]
        self.assertEqual(result["available"], 180000 - 9950 - 1)
        self.assertEqual(result["reserved"], 0)
        self.assertEqual(result["rows"][0]["status"], "part expired")

    def test_fill_reported_during_cancel_keeps_remaining_reservation_until_confirmation(self):
        book = Book(seed("X"), "selective", "X")
        book.decide(frame(80, "X"))
        row = book.rows[0]
        book.request_expiry()
        self.assertEqual(book.report()["reserved"], 100000)
        book.fill(row, D("99.50"), D("1"), 299)
        self.assertEqual(book.report()["reserved"], 90050)
        book.confirm_expiry(row)
        book.confirm_expiry(row)
        self.assertEqual(book.fill(row, D("99.50"), D("1"), 299.5), 0)
        self.assertEqual(book.report()["available"], 180000 - 9950 - 1)
        self.assertEqual(book.report()["reserved"], 0)

    def test_depth_and_ticker_cap_aggregate_across_baskets(self):
        picks = {MIX: ["X"], ADAPTIVE: ["X"], JOINT: ["X"]}
        result = run([frame(80)], at=80, picks=picks)["selective"]
        self.assertEqual([r["amount"] for r in result["rows"]], [100000, 100000, 0])
        book = run([frame(80)], picks=picks, tape={"X": [quote(82, "99.7", 15)]})
        self.assertEqual(book["selective"]["fills"], 0)
        now = run([frame(80), frame(100, qs={"X": quote(100, "99.7", 15)})], at=100, picks=picks)
        self.assertEqual(now["selective"]["spent"], 149550)

    def test_tape_cannot_use_stale_crossed_or_brief_offers(self):
        crossed = quote(83, "99.5")
        crossed["bid"] = "104"
        tape = {
            "X": [
                quote(75, "99.1"),
                quote(80.1, "99"),
                quote(80.9, "101"),
                quote(82, "99.2"),
                quote(82.01, "101"),
                crossed,
                quote(299.95, "99.6"),
            ]
        }
        result = run([frame(80, "X")], tape=tape, names="X")
        self.assertEqual(result["selective"]["fills"], 0)
        self.assertEqual(result["original"]["fills"], 1)

    def test_confirmed_arrival_improvement_and_resting_bid(self):
        tape = {"X": [quote(81, "99.50"), quote(81.05, "99.60")], "Y": [quote(90, "99.6")]}
        result = run([frame(80)], tape=tape)
        x, y = result["selective"]["rows"]
        self.assertEqual(D(x["avg"]), D("99.60"))
        self.assertEqual(D(y["avg"]), D("99.80"))
        self.assertEqual(replay({"frames": []}, 300), {})

    def test_offer_across_poll_cannot_release_another_order_early(self):
        frames = [frame(80, qs={"X": quote(80)}), frame(100)]
        tape = {"X": [quote(99.95, "99.50"), quote(100.06, "101.50")]}
        result = run(frames, tape=tape)["original"]
        self.assertEqual(result["fills"], 1)
        self.assertEqual(result["submitted"], 1)
        tape["X"][0]["bid_size"] = "0"
        self.assertEqual(run(frames, tape=tape)["original"]["fills"], 0)

    def test_no_fill_with_future_quote_or_incomplete_bar(self):
        invalid = frame(125, qs={"X": quote(126), "Y": quote(125)})
        result = run([invalid])["selective"]
        self.assertEqual(result["submitted"], 0)
        self.assertEqual([r["reason"] for r in result["rows"]], ["quote", "waiting for close"])

    def test_existing_exposure_keeps_budget_and_holds(self):
        s = seed("XYZ")
        s.update(available=50000, blocked=["Y"], held=[MIX + "|Z"], ticker_room={"X": 30000})
        book = Book(s, "selective", "XYZ")
        book.decide(frame(80, "XYZ"))
        self.assertEqual(book.free, 19999)
        self.assertEqual(book.report()["reserved"], 30000)
        self.assertEqual([r["status"] for r in book.rows], ["pending", "held", "held"])

    def test_comparison_counts_only_matched_shares(self):
        models = run([frame(80)], tape={"X": [quote(81, "99.50")], "Y": [quote(81)]})
        session = dict(
            models=models, seed=seed(), frames=[frame(80)], day=DAY, plan="hash", version="v1"
        )
        result = comparison(session, [dict(arm=MIX, symbol="X", avg="100", qty="1", spent=10000)])
        self.assertEqual(result["saving"], 50)
        self.assertEqual(result["missed"], 1)
        self.assertIsNone(result["models"]["selective"]["net"])


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.store = Store(self.enterContext(temporary()))
        PaperBasket(self.store)
        self.now = OPEN + timedelta(seconds=80)
        self.source = Mock()
        self.source.frame.return_value = frame(80)
        self.source.audit.return_value = {"X": [quote(81, "99.5")], "Y": [quote(81)]}
        self.context = ("fixture", seed(), set(), None, {})
        self.watch = self.fresh()

    def fresh(self):
        return WeeklyWatch(self.store, lambda: self.context, lambda: self.source, lambda: self.now)

    def test_persistence_audit_mark_and_isolation(self):
        self.watch.tick()
        data = self.watch.view("fixture")["comparison"]
        self.assertEqual(data["polls"], 1)
        self.assertFalse(data["audit"])
        self.assertIsNone(self.watch.view("other")["comparison"])
        self.watch = self.fresh()
        self.watch.tick()
        self.assertEqual(self.watch.view("fixture")["comparison"]["polls"], 1)
        self.now = OPEN + timedelta(seconds=300)
        self.watch.tick()
        self.assertTrue(self.watch.view("fixture")["comparison"]["final"])
        self.source.audit.assert_not_called()
        self.now = OPEN + timedelta(minutes=21)
        self.watch = self.fresh()
        self.watch.tick()
        view = self.watch.view("fixture")["comparison"]
        self.assertEqual(view["audit"]["coverage"], 2)
        self.assertEqual(view["models"]["selective"]["fills"], 1)
        self.now = OPEN + timedelta(minutes=386)
        self.source.quotes.return_value = {"X": quote(386 * 60, 101)}
        self.watch.tick()
        summary = self.watch.view("fixture")["comparison"]["models"]
        self.assertGreater(summary["selective"]["net"], 0)
        self.assertIsNone(summary["original"]["net"])
        self.source.audit.assert_called_once()
        with self.store.connect() as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM paper_basket_orders").fetchone()[0], 0
            )
            self.assertEqual(db.execute("SELECT COUNT(*) FROM worker_journal").fetchone()[0], 0)
        self.assertNotIn("fixture", json.dumps(view))

    def test_actual_partial_fills_are_account_scoped_and_marked_at_same_bid(self):
        with self.store.connect() as db:
            for cid, account in [("a", "fixture"), ("b", "other")]:
                db.execute(
                    "INSERT INTO paper_basket_orders VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (cid, account, MIX, "X", DAY, "buy", "canceled", "1", "100", 0, "partial"),
                )
        self.watch.tick()
        self.now = OPEN + timedelta(minutes=386)
        self.source.quotes.return_value = {s: quote(386 * 60, "101.02") for s in "XY"}
        self.watch.tick()
        view = self.watch.view("fixture", DAY)["comparison"]
        self.assertEqual(view["paper_spent"], 10000)
        self.assertEqual(view["paper_net"], 81)
        self.assertEqual(view["saving"], 50)
        self.assertEqual(
            view["net_change"],
            view["models"]["selective"]["net"] - view["models"]["original"]["net"],
        )
        with self.assertRaises(ValueError):
            self.watch.view("fixture", "../other")

    def test_stopped_or_paused_during_request_discards_result(self):
        def pause(*args):
            self.watch.control("pause")
            return frame(80)

        self.source.frame.side_effect = pause
        self.watch.tick()
        self.assertIsNone(self.watch.view("fixture")["comparison"])
        self.watch = self.fresh()
        self.assertFalse(self.watch.enabled)
        self.watch.tick()
        self.source.frame.assert_called_once()
        self.watch.control("resume")
        self.assertTrue(self.fresh().enabled)
        self.context = None
        self.watch.tick()
        self.source.frame.assert_called_once()
        with self.assertRaises(ValueError):
            self.watch.control("submit")

    def test_paused_history_does_not_show_outdated_reservations(self):
        self.watch.tick()
        self.watch.control("pause")
        self.now = OPEN + timedelta(days=7)
        view = self.watch.view("fixture")["comparison"]
        self.assertTrue(view["final"])
        self.assertEqual(view["models"]["selective"]["reserved"], 0)
        self.source.audit.assert_not_called()

    def test_does_not_invent_clean_start_after_purchases(self):
        self.context[1]["already_started"] = True
        self.watch.tick()
        self.source.frame.assert_not_called()
        self.assertIn("pre-entry", self.watch.message)

    def test_slow_download_does_not_extend_window(self):
        def delayed(*args):
            self.now = OPEN + timedelta(seconds=300)
            return frame(80)

        self.source.frame.side_effect = delayed
        self.watch.tick()
        self.assertFalse(self.watch.view("fixture")["days"])

    def test_bars_quotes_and_audit_use_data_only(self):
        with (
            patch("quantlab.weekly_watch.Alpaca") as credentials,
            patch("quantlab.weekly_watch.request_json") as read,
        ):
            credentials.return_value.headers = {}
            q = {"t": "2026-12-14T14:31:19Z", "bp": 99, "ap": 100, "as": 20, "bs": 30}
            read.side_effect = [
                {
                    "bars": {
                        "X": [
                            {"t": "2026-12-14T14:30:00Z", "o": 100, "c": 101},
                            {"t": "2026-12-14T14:31:00Z", "o": 101, "c": 999},
                        ]
                    }
                },
                {"quotes": {"X": q}},
                {"quotes": {"X": [q]}, "next_page_token": "next"},
                {"quotes": {"X": [dict(q, t="2026-12-14T14:31:20Z")]}},
            ]
            client = MarketData()
            self.assertEqual(
                client.frame(["X"], OPEN, self.now)["bars"], {"X": {"0": ["100", "101"]}}
            )
            self.assertEqual(len(client.audit(["X"], OPEN, lambda: False)["X"]), 2)
            for call in read.call_args_list:
                self.assertTrue(call.args[0].startswith("https://data.alpaca.markets/v2/stocks/"))
            self.assertIn("feed=sip", read.call_args_list[-1].args[0])
