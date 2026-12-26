import gzip
import hashlib
import json
import sqlite3
import sys
import unittest
from contextlib import closing
from datetime import timedelta
from decimal import Decimal as D
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_research import temporary

from quantlab import ac_calendar as cal
from quantlab import ac_model as model
from quantlab import ac_signals, ac_watch
from quantlab.ac_data import Sources, filing_rows, prior_days
from quantlab.domain import instant
from quantlab.strategies.weekly_peers import ADAPTIVE, FOLLOW, MIX
from quantlab.weekly_watch import VERSION, encode, fingerprint, write

DAY = "2026-12-28"
NEXT = "2026-12-29"
PREV = "2026-12-24"
NOW = instant(DAY + "T16:30:00Z")


def quote(at, ask="100", size=100):
    return dict(at=at, ask=ask, bid=str(D(ask) - D("0.01")), size=str(size), bid_size=str(size))


def frame(sec):
    return dict(second=sec, bars={"X": {"0": ["100", "100"]}}, quotes={"X": quote(sec)})


def session():
    seed = dict(
        entry=DAY,
        signal=PREV,
        available=750000,
        ticker_room={},
        blocked=[],
        held=[],
        already_started=False,
        picks={ADAPTIVE: ["X", "A", "B", "C"], MIX: ["X"], FOLLOW: ["X"]},
    )
    return dict(
        day=DAY,
        version=VERSION,
        seed=seed,
        frames=[frame(60), frame(80)],
        plan=fingerprint(seed["picks"]),
        final=True,
    )


def event(symbol="Y", sector="Energy"):
    return dict(
        arm="scheduled",
        symbol=symbol,
        sector=sector,
        exit=NEXT,
        families=["peer", "insider"],
        rule="new_B",
    )


class DataTests(unittest.TestCase):
    def test_calendar_requires_explicit_timing_and_complete_sections(self):
        page = b"""<title>Earnings Calendar: December 28, 2026</title>
            1 before the open and 2 after the close
            <h2>Reporting Before the Open</h2><ul><li class="cal-ssr-item"><span class="cal-ssr-ticker">A</span></li></ul>
            <h2>Reporting After the Close</h2><ul><li class="cal-ssr-item is-unconfirmed"><span class="cal-ssr-ticker">B</span></li>
            <li class="cal-ssr-item"><span class="cal-ssr-ticker">C</span></li></ul>"""
        self.assertEqual(cal.parse_calendar(page, DAY, "AMC"), ["C"])
        self.assertEqual(cal.parse_calendar(page, DAY, "BMO"), ["A"])
        with self.assertRaises(ValueError):
            cal.parse_calendar(page, NEXT, "AMC")
        with self.assertRaises(ValueError):
            cal.parse_calendar(page.replace(b"2 after", b"3 after"), DAY, "AMC")
        self.assertFalse(cal.targets(PREV))
        self.assertEqual(cal.targets(DAY), [(DAY, "AMC"), (NEXT, "BMO")])

    def test_late_stale_and_results_rejected(self):
        end = cal.cutoff(DAY)
        with patch.object(cal, "parse_calendar", return_value=[]):
            for seen, stamp in [(end, end - timedelta(hours=97)), (NOW, NOW)]:
                with self.assertRaises(ValueError):
                    cal.snapshot(DAY, lambda: seen, lambda url: (b"page", stamp))
        for t in (NOW, end - timedelta(hours=97), end):
            commit = [{"sha": "1" * 40, "commit": {"committer": {"date": t.isoformat()}}}]
            fetch = Mock(
                side_effect=[
                    (encode(commit), NOW),
                    (encode({"date": DAY, "data": [{"eps": 0}]}), NOW),
                ]
            )
            with self.assertRaises(ValueError):
                cal.archived(DAY, lambda: NOW, fetch)

    def test_pre_cutoff_capture_survives_restart(self):
        with temporary() as d, patch.object(cal, "parse_calendar", return_value=["Y"]):
            before = cal.cutoff(DAY) - timedelta(hours=1)
            obj = cal.collect(Path(d), DAY, lambda: before, lambda url: (b"ok", before))
            self.assertEqual(
                cal.collect(Path(d), DAY, lambda: NOW, Mock(side_effect=AssertionError)), obj
            )

    def test_edgar_window_holiday_and_after_cutoff(self):
        stamp = ["2026-12-24T17:59:59Z", "2026-12-24T18:00:00Z", "2026-12-28T14:15:01Z"]
        data = dict(form=["8-K"] * 3, acceptanceDateTime=stamp, items=["7.01", "2.02", "8.01"])
        self.assertEqual(filing_rows(data, DAY, prior_days(DAY)), {DAY: ["earn"]})

    def test_data_only_and_page_limit(self):
        source = Sources(None, lambda: NOW, lambda wait: None)
        with patch("quantlab.ac_data.MarketData") as provider:
            provider.return_value.read.return_value = dict(quotes={}, next_page_token="loop")
            with self.assertRaises(ValueError):
                list(source.pages("quotes", ["X"], NOW, NOW))
            self.assertEqual(provider.return_value.read.call_count, 2)
        with (
            patch(
                "quantlab.ac_data.credentials", return_value={"SEC_USER_AGENT": "agent@example.com"}
            ),
            patch("quantlab.ac_data.read", side_effect=AssertionError),
        ):
            with self.assertRaises(ValueError):
                source.filings(DAY, {"X": ["2000", 1, "Tech"]}, prior_days(DAY))

    def test_filing_cache_separate_and_reusable(self):
        recent = dict(form=["8-K"], items=["2.02"], acceptanceDateTime=["2026-12-28T14:00:00Z"])
        body = encode(dict(cik="1", filings=dict(recent=recent)))
        with (
            temporary() as d,
            patch(
                "quantlab.ac_data.credentials", return_value={"SEC_USER_AGENT": "name@invalid.test"}
            ),
            patch("quantlab.ac_data.read", return_value=(body, NOW)) as read,
        ):
            source = Sources(Path(d), lambda: NOW, lambda wait: None)
            for _ in range(2):
                result = source.filings(DAY, {"Y": ["2000", 1, "Tech"]}, prior_days(DAY))
                self.assertEqual(result[DAY]["1"], ["earn"])
            self.assertEqual(read.call_count, 1)
            self.assertTrue(read.call_args.args[0].startswith("https://data.sec.gov/submissions/"))


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.state = dict(history={}, opportunities={})

    def test_confidence_uses_prior_exits_and_matching_regime_only(self):
        self.state["history"] = {
            "mix|1": [[PREV, 0.01]] * 5 + [[DAY, -1]],
            "mix|0": [[PREV, -0.01]] * 6,
        }
        score = model.confidence(self.state, "mix", True, DAY)
        self.assertEqual((score["n"], score["factor"]), (5, 1))
        self.assertEqual(model.confidence(self.state, "mix", False, DAY)["factor"], 0.75)
        self.state["history"]["mix|1"] = [[PREV, -1]] * 6 + [[PREV, 0.01]] * 12
        score = model.confidence(self.state, "mix", True, DAY)
        self.assertEqual((score["n"], score["factor"]), (12, 1.5))
        self.assertEqual(model.size(20000, 2, score, True), 75000)
        self.assertEqual(model.size(20000, 1, score, True), 30000)
        self.assertEqual(model.size(50000, 2, score, True), 100000)
        self.assertEqual(model.size(50000, 2, score, False), 50000)

    def test_group_depth_reservations_and_ticker_cap(self):
        for depth, total in [(19, 0), (20, 200000)]:
            rows = model.weekly(
                session(), {"X": [quote(61, size=depth)]}, self.state, True, {}, True
            )
            self.assertEqual(sum(r["spent"] for r in rows), total)
            self.assertEqual(sum(r["amount"] for r in rows), 200000)
            self.assertLessEqual(max(r["amount"] for r in rows), 100000)
        s = session()
        s["seed"]["available"] = 50000
        rows = model.weekly(s, {"X": [quote(61)]}, self.state, True, {}, True)
        self.assertEqual(sum(r["spent"] for r in rows), 50000)
        s["seed"]["blocked"] = ["X"]
        self.assertFalse(
            any(r["spent"] for r in model.weekly(s, {"X": [quote(61)]}, self.state, True, {}, True))
        )

    def test_patient_entry_one_second_delay_and_no_future_quotes(self):
        s = session()
        s["seed"]["picks"] = {MIX: ["X"]}
        tape = {"X": [quote(80, "99"), quote(80.99, "101"), quote(90, "99")]}
        row = model.weekly(s, tape, self.state, False, {}, True)[0]
        self.assertEqual((row["decision"], row["fill"], D(row["avg"])), (80, 90, D("99.80")))
        s["frames"][1]["quotes"]["X"]["at"] = 81
        self.assertFalse(model.weekly(s, tape, self.state, False, {}, True)[0]["spent"])
        self.assertIsNone(model.event_limit([quote(1)], 100))
        self.assertIsNone(model.event_limit([quote(-6)], 100))
        self.assertIsNone(model.event_limit([quote(0, "102")], 100))

    def test_event_budget_and_same_sector_exclusion(self):
        plan = dict(events=[event(), event("Z"), event("T", "Retail")], environment=-1)
        tape = {s: [quote(0)] for s in "YZT"}
        opens = dict.fromkeys(tape, 100)
        rows = model.event_rows(DAY, plan, [], self.state, True, True, tape, opens, set())
        self.assertEqual([r["spent"] for r in rows], [62500, 0, 37500])
        self.state["opportunities"]["scheduled"] = [[PREV, 0.01]] * 10
        rows = model.event_rows(DAY, plan, [], self.state, True, True, tape, opens, set())
        self.assertEqual([r["spent"] for r in rows], [93750, 0, 93750])
        held = [dict(arm=MIX, symbol="X", sector="Tech", spent=740000)]
        self.assertFalse(
            any(
                r["spent"]
                for r in model.event_rows(
                    DAY, plan, held, self.state, True, True, tape, opens, set()
                )
            )
        )

    def test_missed_and_matched_partial_fill_savings(self):
        rows = [
            dict(arm=MIX, symbol="X", spent=20000, qty="2", avg="100"),
            dict(arm=MIX, symbol="Y", spent=20000, qty="2", avg="100"),
        ]
        actual = [
            dict(arm=MIX, symbol="X", spent=5050, qty=".5", avg="101"),
            dict(arm=MIX, symbol="Z", spent=10000, qty="1", avg="100"),
        ]
        result = model.compare(rows, actual)
        self.assertEqual(
            [result[k] for k in ("matched", "misses", "extra", "saving")], [1, 1, 1, 50]
        )

    def test_exit_uses_current_bid_and_checks_depth_for_full_dwell(self):
        self.assertEqual(model.exit_bid([quote(0, "99"), quote(0.9, "100")], D(5)), D("99.99"))
        self.assertIsNone(model.exit_bid([quote(1), quote(1.05, size=1)], D(5)))
        self.assertIsNone(model.exit_bid([quote(59.95)], D(1)))
        self.assertIsNone(model.exit_bid([quote(-5)], D(1)))

    def test_weekly_transfer_stays_inside_arm_and_preserves_cents(self):
        rows = model.weekly_rows(
            {MIX: ["X", "A", "B", "C"], FOLLOW: ["X", "D"], ADAPTIVE: ["X", "E"]}
        )
        before = [r["base"] for r in rows]
        model.transfer(rows, {"X"}, {"A"})
        self.assertGreater(rows[2]["base"], before[2])
        self.assertEqual(sum(r["base"] for r in rows), sum(before))
        for i, r in enumerate(rows):
            if r["arm"] != MIX:
                self.assertEqual(r["base"], before[i])


class Feed:
    def __init__(self, *args):
        pass

    def frames(self, day, names):
        return [frame(60), frame(80)]

    def history(self, day, names, days):
        def row(s, i):
            close = 103 if s in {"P", "Q"} and i >= len(days) - 2 else 100
            return dict(o=close, c=close, v=1000000)

        return {s: {d: row(s, i) for i, d in enumerate(days)} for s in names}

    def filings(self, day, info, days):
        return {days[-2]: {"3": ["earn"], "4": ["earn"]}}

    def opens(self, day, names):
        return dict.fromkeys(names, 100)

    def tape(self, day, minute, names):
        return {s: [quote(0, "100" if minute == 16 else "104")] for s in names}


class ForwardTests(unittest.TestCase):
    def setUp(self):
        tmp = temporary()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        store = SimpleNamespace(root=root, db=root / "paper.sqlite")
        with closing(sqlite3.connect(store.db)) as db:
            db.execute(
                "create table paper_basket_orders(account,strategy,symbol,day,side,status,qty,avg)"
            )
            db.executemany(
                "insert into paper_basket_orders values (?,?,?,?,?,?,?,?)",
                [
                    ("local", MIX, "X", DAY, "buy", "canceled", "0.5", "102"),
                    ("local", "mean_reversion", "OLD", PREV, "buy", "filled", "2", "100"),
                    ("unrelated", MIX, "X", DAY, "buy", "filled", "7", "105"),
                ],
            )
            db.commit()
        self.now = NOW
        self.account = "local"
        self.observer = ac_watch.ACWatch(store, lambda: self.account, lambda: self.now, Feed)
        self.observer.refresh_calendar = Mock()
        self.observer.calendar_for = lambda d: dict(
            rows=[["Y", DAY, "AMC"]] if d == DAY else [], day=d
        )
        self.folder = self.observer.root / fingerprint("local")
        self.info = {s: ["2000-01-01", i + 1, "Energy"] for i, s in enumerate("XYPQ")}
        fake = patch.object(ac_signals, "universe", return_value=self.info)
        fake.start()
        self.addCleanup(fake.stop)
        cred = patch.object(
            ac_watch, "credentials", return_value={"SEC_USER_AGENT": "agent@invalid.test"}
        )
        cred.start()
        self.addCleanup(cred.stop)
        path = root / "weekly-observations" / fingerprint("local") / (DAY + ".json")
        payload = encode({"X": [quote(61)], **{s: [quote(60)] for s in "ABC"}})
        obj = session()
        obj["audit"] = dict(sha=hashlib.sha256(payload).hexdigest())
        write(path, encode(obj))
        write(path.with_suffix(".json.gz"), gzip.compress(payload))
        write(root / "weekly-paper" / (DAY + ".json"), encode(dict(**obj["seed"], groups=[])))
        self.before = self.inputs()

    def inputs(self):
        root = self.observer.var
        return {
            p: p.read_bytes()
            for p in root.rglob("*")
            if p.is_file() and self.observer.root not in p.parents
        }

    def test_idle_pause_and_lost_context(self):
        self.account = None
        self.observer.tick()
        self.observer.refresh_calendar.assert_not_called()
        self.assertFalse(self.observer.root.exists())
        self.observer.context = Mock(side_effect=["local", None])
        with self.assertRaises(InterruptedError):
            self.observer.tick()
        self.assertFalse((self.folder / "state.json").exists())
        self.assertEqual(self.before, self.inputs())

    def test_late_start_never_uses_later_holdings_for_events(self):
        self.observer.tick()
        self.assertIn("09:45", self.observer.status)
        self.assertEqual(self.observer.view("local")["comparison"]["gc_cost"], 220000)

    def test_forward_restart_and_read_only_ownership(self):
        observer = self.observer
        self.now = instant(DAY + "T14:45:45Z")
        observer.tick()
        self.now = NOW
        observer.tick()
        path = self.folder / "state.json"
        saved = path.read_bytes()
        observer.tick()
        self.assertEqual(path.read_bytes(), saved)
        result = observer.view("local")["comparison"]
        self.assertEqual(result["paper_cost"], 25100)
        self.assertEqual(result["shared"], 20000)
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["gc_cost"], 270000)
        self.assertNotIn("comparison", observer.view("unrelated"))
        self.assertEqual(result["rows"][-1]["symbol"], "Y")
        self.assertEqual(result["rows"][-1]["spent"], 50000)
        self.now = instant(NEXT + "T21:16:00Z")
        observer.tick()
        state = json.loads(path.read_bytes())
        self.assertEqual(len(state["history"]["scheduled|0"]), 1)
        self.assertGreater(state["history"]["scheduled|0"][0][1], 0)
        self.assertEqual(len(state["opportunities"]["scheduled"]), 1)
        self.assertEqual(observer.view("local")["comparison"]["closed"], 1)
        self.assertEqual(self.inputs(), self.before)
        self.assertNotIn(b"local", path.read_bytes())

    def test_calendar_outage_preserves_weekly_book(self):
        self.observer.calendar_for = Mock(side_effect=ValueError("private message"))
        self.observer.tick()
        result = self.observer.view("local")
        self.assertNotIn("private message", str(result))
        self.assertIn("Weekly only", result["message"])
        self.assertEqual(result["comparison"]["gc_cost"], 220000)
        self.assertEqual(self.inputs(), self.before)

    def test_reject_modified_tape(self):
        path = next((self.observer.var / "weekly-observations").rglob("*.gz"))
        write(path, gzip.compress(b"{}"))
        with self.assertRaises(ValueError):
            self.observer.tick()
        self.assertFalse((self.folder / "state.json").exists())

    def test_sec_failure_leaves_weekly_comparison_and_retries_once(self):
        self.now = instant(DAY + "T14:45:59Z")
        self.observer.tick()
        self.now = NOW
        with patch.object(Feed, "filings", side_effect=OSError("test")):
            with self.assertRaises(OSError):
                self.observer.tick()
        partial = self.observer.view("local")["comparison"]
        self.assertEqual(partial["gc_cost"], 220000)
        self.observer.tick()
        rows = self.observer.view("local")["comparison"]["rows"]
        self.assertEqual(len(rows), len(partial["rows"]) + 1)
        self.assertEqual(self.before, self.inputs())

    def test_shutdown_and_close_window_suspend_market_requests(self):
        self.observer.sources = Mock(side_effect=AssertionError)
        self.now = instant(DAY + "T20:45:00Z")
        self.observer.tick()
        self.assertFalse(self.observer.root.exists())
        self.observer.stop.set()
        self.observer.run()
        self.observer.sources.assert_not_called()
