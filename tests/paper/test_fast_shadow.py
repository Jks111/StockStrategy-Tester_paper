"""Offline tests of weekly reservation, data clocks and private reports."""

import json
import runpy
import sys
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.fast_shadow import publish, reconstruct, simulate
from quantlab.weekly_latency import replay as delayed
from quantlab.weekly_outcomes import fast_result, projection
from quantlab.weekly_watch import fingerprint


def quote(at, ask="10", size="100"):
    return dict(bid="9.99", ask=ask, size=size, bid_size="100", at=at)


def frame(sec, eligible):
    return dict(
        second=sec,
        bars={s: {"0": ["10", "10"]} for s in ("X", "Y")},
        quotes={s: quote(sec) for s in eligible},
    )


class SimulationTests(unittest.TestCase):
    def setUp(self):
        names = {"weekly_adaptive": ["X", "Y"]}
        seed = dict(
            picks=names,
            available=22002,
            order_cap=100000,
            ticker_cap=200000,
            limits={"weekly_adaptive": 30000},
            room={"weekly_adaptive": 30000},
            ticker_room={},
            held=[],
            blocked=[],
            already_started=False,
        )
        verified = dict(second=60, assets={"X": True, "Y": True})
        self.session = dict(day="2026-12-28", plan=fingerprint(names), seed=seed, frames=[verified])
        self.frames = [frame(t, ["X"] if t == 60 else ["X", "Y"]) for t in range(60, 300, 5)]
        self.tape = {"X": [quote(61, "11")], "Y": [quote(66)]}

    def test_isolate_pending_but_reserve_cash(self):
        slow = simulate(self.session, self.frames, self.tape, fast=False)
        fast = simulate(self.session, self.frames, self.tape)
        self.assertEqual((slow["checks"], slow["fills"]), (12, 0))
        self.assertEqual((fast["checks"], fast["fills"], fast["spent"]), (48, 1, 7000))
        x, y = fast["rows"]
        self.assertEqual((x["status"], y["decision"], y["fill"]), ("expired", 65, 66))
        self.assertEqual(fast["available"], 15001)
        self.assertEqual(fast["redistributed"], 0)
        live = simulate(self.session, [frame(60, ["X"]), frame(65, ["Y"])], None, closed=False)
        self.assertEqual((live["reserved"], live["available"]), (22000, 0))

    def test_wait_for_observed_eligibility_in_every_replay(self):
        self.session["frames"] = [
            dict(second=61, assets={"X": False, "Y": True}),
            dict(second=85, assets={"X": True, "Y": True}),
        ]
        tape = {"X": [quote(61), quote(86), quote(101)], "Y": [quote(66), quote(81)]}
        model = simulate(self.session, self.frames, tape)
        x, y = model["rows"]
        self.assertEqual((x["decision"], x["fill"], y["decision"]), (85, 86, 65))
        control = simulate(self.session, self.frames, tape, fast=False)
        self.assertEqual(control["rows"][0]["decision"], 100)
        profile = dict(first=60, orders={}, delay=1, ack=1)
        adjusted = delayed(self.session, self.frames, tape, [], profile)
        self.assertEqual(adjusted["rows"][0]["decision"], 85)
        self.session["frames"] = []
        folder = Path(self.enterContext(TemporaryDirectory()))
        unverified = publish(folder, self.session, [], self.frames, "audited", tape, self.frames, profile)
        self.assertEqual(unverified["unchecked"], 2)
        for key in ("fast", "control", "recorded", "adjusted"):
            self.assertEqual(unverified[key]["spent"], 0)
        self.assertEqual(unverified["submitted"], 0)

    def test_missing_audit_and_late_seed(self):
        with self.assertRaises(ValueError):
            publish(None, self.session, [], self.frames, "audited", {"X": [quote(61)]})
        self.session["seed"]["already_started"] = True
        with self.assertRaises(ValueError):
            simulate(self.session, self.frames, self.tape)

    def test_execution_delays_and_actual_cancellation_override_favorable_quotes(self):
        order = dict(amount=15000, limit=Decimal("10.10"), check=60, sent=62, ack=76, terminal=305)
        profile = dict(first=60, orders={("weekly_adaptive", "X"): order}, delay=2, ack=14)
        actual = [dict(arm="weekly_adaptive", symbol="X", spent=0, qty="0", status="canceled")]
        tape = {"X": [quote(62)], "Y": [quote(66), quote(82)]}
        result = delayed(self.session, self.frames, tape, actual, profile)
        x, y = result["rows"]
        self.assertEqual((result["matched"], result["unfilled"], x["spent"]), (1, 1, 0))
        self.assertEqual((y["decision"], y["fill"], y["spent"]), (80, 82, 7000))
        self.assertIsNone(delayed(self.session, self.frames, tape, actual, None))
        # A smaller order is not the same counterfactual trade.
        order["amount"] = 10000
        self.assertEqual(delayed(self.session, self.frames, tape, actual, profile)["matched"], 0)

    def test_share_depth_and_obey_ticker_cap(self):
        seed = self.session["seed"]
        seed["ticker_cap"] = 18000
        seed["picks"]["weekly_followers"] = ["X"]
        seed["limits"]["weekly_followers"] = 10000
        seed["room"]["weekly_followers"] = 10000
        seed["available"] = 40000
        self.session["plan"] = fingerprint(seed["picks"])
        self.tape["X"] = [quote(61, size="15"), quote(75, size="20")]
        fast = simulate(self.session, self.frames, self.tape)
        x = [r for r in fast["rows"] if r["symbol"] == "X"]
        self.assertEqual([r["fill"] for r in x], [75, 75])
        self.assertEqual(sum(r["spent"] for r in x), 18000)

    def test_no_future_quote(self):
        start = datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc)
        late = start + timedelta(seconds=60.1)
        source = Mock()
        source.pages.side_effect = [
            [("X", dict(o=10, c=10), start)],
            [("X", {"t": late.isoformat(), "bp": 9, "ap": 10, "as": 10, "bs": 10}, late)],
        ]
        frames = reconstruct(source, start, ["X"])
        self.assertNotIn("X", frames[0]["quotes"])
        self.assertEqual(frames[1]["quotes"]["X"]["at"], 60.1)
        self.assertEqual(frames[-1]["second"], 295)

    def test_live_schedule_with_a_fake_clock(self):
        script = Path(__file__).resolve().parents[2] / "scripts/fast_shadow.py"
        api = runpy.run_path(str(script))
        record = api["record"]
        tmp = Path(self.enterContext(TemporaryDirectory()))
        session = tmp / "2026-12-28.json"
        session.write_text(json.dumps(self.session))
        clock = [40.0]
        start = datetime(2026, 12, 28, 14, 30, tzinfo=timezone.utc)

        def wait(seconds):
            clock[0] += seconds

        def capture(names, opening, stamp):
            wait(0.6)
            return frame(clock[0], ["X", "Y"])

        market = Mock()
        market.frame.side_effect = capture
        from quantlab.weekly_watch import encode, write

        record.__globals__.update(
            OUT=tmp,
            now=lambda: start + timedelta(seconds=clock[0]),
            paused=lambda: False,
            scope=lambda: "one",
            time=Mock(sleep=wait),
            MarketData=lambda: market,
            actual=lambda *args: [],
            planned=lambda *args: ["X", "Y"],
            fingerprint=fingerprint,
            publish=publish,
            encode=encode,
            write=write,
        )
        record("one", "2026-12-28", start, session)
        result = json.loads((tmp / fingerprint("one") / "2026-12-28.json").read_bytes())
        self.assertEqual(market.frame.call_count, 48)
        self.assertEqual(result["polls"], 48)
        self.assertEqual(result["phase"], "provisional")
        self.assertLess(result["last"], 300)
        self.assertIsNone(result["control"])

    def test_guard_rejects_order_writes(self):
        guard = runpy.run_path(str(Path(__file__).resolve().parents[2] / "scripts/fast_shadow.py"))[
            "guard"
        ]
        host = Mock(host="data.alpaca.markets", port=443)
        guard("http.client.send", (host, b"GET /v2/stocks/quotes/latest?feed=iex HTTP/1.1\r\n"))
        with self.assertRaises(PermissionError):
            guard("http.client.send", (host, b"POST /v2/orders HTTP/1.1\r\n"))
        with self.assertRaises(PermissionError):
            guard("sqlite3.connect", ("var/research.sqlite",))

    def test_projection_and_local_files(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        folder = root / "bc-shadow" / fingerprint("test")
        report = publish(
            folder, self.session, [], self.frames, "audited", self.tape, self.frames[:3]
        )
        self.assertTrue((folder / "2026-12-28.html").exists())
        self.assertEqual(report["recordedPolls"], 3)
        self.assertIsNone(report["fast"]["net"])
        self.assertEqual(fast_result(root, "test", report["day"], report["plan"]), report)
        self.assertIsNone(fast_result(root, "other", report["day"], report["plan"]))
        self.assertIsNone(fast_result(root, "test", report["day"], "wrong"))
        slots = [dict(arm=r["arm"], symbol=r["symbol"], reason="unknown") for r in report["rows"]]
        phone = projection(report, slots, [])
        self.assertEqual(phone["fast"]["fills"], 1)
        self.assertNotIn("rows", phone)
        report["fast"]["secret"] = "bad"
        self.assertIsNone(projection(report, slots, []))
