"""Forward weekly observation. Isolated files, data-only requests, no execution interface."""

import gzip
import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
from threading import Event, Lock, Thread
from time import monotonic
from urllib.parse import urlencode

from .calendars import schedule
from .data.providers import NY, Alpaca, request_json
from .domain import instant
from .strategies.insiders import POOL
from .strategies.weekly_peers import JOINT, NAMES
from .weekly_outcomes import fast_result, read_weekly
from .weekly_trial import CUTOFF, cents, good, replay
from .worker_weekly import week_dates

VERSION = "selective-019-v1"


def snapshot(plan, limits, funds, strategies, tickers, held, blocked, recorded):
    """Only copy pre-entry inputs. No data fetching, simulation or persistence here."""
    picks = {a: list(names) for a, names in plan["picks"].items() if a in NAMES and names}
    remaining = {a: max(0, cents(limits[a] - strategies.get(a, 0))) for a in picks}
    other = 0
    for arm, limit in limits.items():
        if arm not in NAMES:
            group = POOL if arm == "mean_reversion" else (arm,)
            other += max(0, cents(limit - sum(strategies.get(a, 0) for a in group)))
    return dict(
        entry=plan["entry"],
        signal=plan["signal"],
        picks=picks,
        available=max(0, min(sum(remaining.values()), cents(funds["available"]) - other)),
        limits={a: cents(limits[a]) for a in picks},
        room=remaining,
        ticker_cap=cents(funds["ticker_cap"]),
        order_cap=cents(funds["maximum_order"]),
        ticker_room={s: max(0, cents(funds["ticker_cap"] - v)) for s, v in tickers.items()},
        held=[a + "|" + s for (a, s), v in held.items() if v > 0],
        blocked=sorted(blocked),
        already_started=any(a in NAMES for a, _ in recorded),
    )


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def stamp(value, opening):
    return round((instant(value) - opening).total_seconds(), 6)


def normalize(raw, opening):
    bid, ask, size, bs = map(str, (raw["bp"], raw["ap"], raw.get("as", 0), raw.get("bs", 0)))
    if not all(math.isfinite(float(x)) for x in (bid, ask, size, bs)) or min(D(size), D(bs)) < 0:
        raise ValueError("Invalid quote")
    return dict(at=stamp(raw["t"], opening), bid=bid, ask=ask, size=size, bid_size=bs)


class MarketData:
    """Only fixed historical and latest-quote endpoints. No trading account methods."""

    def __init__(self):
        self.headers = Alpaca().headers

    def read(self, endpoint, **params):
        return request_json(
            "https://data.alpaca.markets/v2/stocks/" + endpoint + "?" + urlencode(params),
            self.headers,
        )

    def quotes(self, names, opening):
        raw = self.read("quotes/latest", symbols=",".join(names), feed="iex")["quotes"]
        return {s: normalize(q, opening) for s, q in (raw or {}).items() if s in names and q}

    def frame(self, names, opening, now):
        bars = self.read(
            "bars",
            symbols=",".join(names),
            start=opening.isoformat(),
            end=now.isoformat(),
            feed="iex",
            adjustment="raw",
            timeframe="1Min",
            limit=10000,
        )
        if bars.get("next_page_token"):
            raise ValueError("Incomplete minute bars")
        elapsed = (now - opening).total_seconds()
        completed = defaultdict(dict)
        for s, rows in (bars["bars"] or {}).items():
            for r in rows:
                when = stamp(r["t"], opening)
                if s in names and 0 <= when and when % 60 == 0 and when + 60 <= elapsed:
                    if not all(0 < float(v) < math.inf for v in (r["o"], r["c"])):
                        raise ValueError("Invalid minute bar")
                    completed[s][str(int(when // 60))] = [str(r["o"]), str(r["c"])]
        quotes = self.quotes(names, opening)
        return dict(bars=dict(completed), quotes=quotes)

    def audit(self, names, opening, stopped):
        params = dict(
            symbols=",".join(names),
            feed="sip",
            sort="asc",
            limit=10000,
            start=(opening + timedelta(seconds=55)).isoformat(),
            end=(opening + timedelta(seconds=CUTOFF)).isoformat(),
            asof="-",
        )
        tape = {s: [] for s in names}
        seen = set()
        for _ in range(60):
            if stopped():
                raise InterruptedError
            page = self.read("quotes", **params)
            for s, rows in (page["quotes"] or {}).items():
                for raw in rows:
                    q = normalize(raw, opening)
                    if tape[s] and q["at"] < tape[s][-1]["at"]:
                        raise ValueError("Quotes out of order")
                    tape[s].append(q)
            token = page.get("next_page_token")
            if not token:
                if not any(tape.values()):
                    raise ValueError("No quotes received")
                return tape
            if token in seen:
                break
            seen.add(token)
            params["page_token"] = token
        raise ValueError("Incomplete quote history")


def actual(db, account, day):
    # Read confirmed cumulative fills, including partially filled canceled orders.
    with closing(
        sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
    ) as conn:
        rows = conn.execute(
            """SELECT strategy,symbol,qty,avg,status FROM paper_basket_orders
                WHERE account=? AND day=? AND side='buy' ORDER BY rowid""",
            (account, day),
        ).fetchall()
    by_slot = {}
    for arm, symbol, qty, avg, status in rows:
        if arm not in NAMES:
            continue
        slot = by_slot.setdefault((arm, symbol), dict(arm=arm, symbol=symbol, qty="0", spent=0))
        slot["status"] = status
        if D(qty or 0) > 0 and D(avg or 0) > 0:
            previous = D(slot["qty"])
            total = previous + D(qty)
            mean = (previous * D(slot.get("avg", 0)) + D(qty) * D(avg)) / total
            slot.update(qty=str(total), avg=str(mean), spent=cents(total * mean))
    return list(by_slot.values())


def comparison(session, paper):
    """Match only common shares and mark both policies at the same observed bids."""
    actual_rows = {(x["arm"], x["symbol"]): x for x in paper}
    models = session["models"]
    original = {(x["arm"], x["symbol"]): x for x in models["original"]["rows"]}
    improvement = D(0)
    matched = 0
    misses = 0
    details = []
    for r in models["selective"]["rows"]:
        key = r["arm"], r["symbol"]
        old = original[key]
        live = actual_rows.get(key, {})
        change = None
        if live.get("spent") and r["spent"]:
            matched += 1
            gain = min(D(live["qty"]), D(r["qty"])) * (D(live["avg"]) - D(r["avg"]))
            improvement += gain
            change = cents(gain)
        if old["spent"] and not r["spent"] and r["status"] == "expired":
            misses += 1
        details.append(dict(**r, actual=live, original=old, saving=change))
    summary = {}
    for mode, model in {**models, "paper": {"rows": paper}}.items():
        marks = session.get("marks", {})
        net = D(0)
        missing = 0
        for r in model["rows"]:
            if not r["spent"]:
                continue
            mark = marks.get(r["arm"] + "|" + r["symbol"])
            if not mark:
                missing += 1
                continue
            cash = D(r["spent"]) / 100
            net += D(r["qty"]) * D(mark["bid"]) * D("0.9992") - cash * D("1.0008") - D("0.02")
        summary[mode] = {k: v for k, v in model.items() if k != "rows"}
        summary[mode].update(
            net=cents(net) if not missing and session.get("marked") else None, missing=missing
        )
    paper_net = summary.pop("paper")["net"]
    a, b = summary["original"]["net"], summary["selective"]["net"]
    return dict(
        paper_net=paper_net,
        net_change=b - a if a is not None and b is not None else None,
        day=session["day"],
        signal=session["seed"]["signal"],
        version=session["version"],
        plan=session["plan"],
        polls=len(session["frames"]),
        last=session["frames"][-1]["second"],
        audit=session.get("audit"),
        unchecked=sum(r["amount"] > 0 and r.get("eligible") is None for r in details),
        missing_opens=sum(r["status"] == "missing" for r in details),
        final=session.get("final", False),
        mark=session.get("marked"),
        matched=matched,
        saving=cents(improvement),
        missed=misses,
        models=summary,
        rows=details,
        paper_fills=sum(x["spent"] > 0 for x in paper),
        paper_spent=sum(x["spent"] for x in paper),
    )


def write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(payload)
    tmp.replace(path)


def encode(data):
    return json.dumps(data, allow_nan=False, separators=(",", ":")).encode()


class WeeklyWatch:
    """One local writer. A failed or paused observation can never stop a paper check."""

    def __init__(self, store, context, market=MarketData, clock=lambda: datetime.now(timezone.utc)):
        self.root = store.root / "weekly-observations"
        self.db = store.db
        self.context = context
        self.market = market
        self.clock = clock
        self.lock = Lock()
        self.stop = Event()
        self.generation = 0
        self.thread = None
        self.enabled = not (self.root / "paused").exists()
        self.message = "Waiting for a weekly entry session"
        self.next_poll = 0
        self.next_audit = 0
        self.next_mark = 0

    def start(self):
        self.thread = Thread(target=self.run, name="weekly-observer", daemon=True)
        self.thread.start()

    def control(self, action):
        if action not in ("pause", "resume"):
            raise ValueError("Choose pause or resume")
        with self.lock:
            self.generation += 1
            paused = self.root / "paused"
            if action == "pause":
                self.enabled = False
                write(paused, b"Observation paused")
            else:
                paused.unlink(missing_ok=True)
                self.enabled = True
                self.message = "Waiting for an eligible observation"

    def run(self):
        while not self.stop.wait(1):
            try:
                self.tick()
            except Exception:
                # A provider exception may include sensitive URL details.
                self.message = (
                    "Observation unavailable. Check data access and local storage. Retrying."
                )
                self.stop.wait(10)

    def tick(self):
        if not self.enabled or self.stop.is_set():
            return
        generation = self.generation
        state = self.context()
        if not state:
            return
        account, seed, failed, checked, assets = state
        now = self.clock()
        day = now.astimezone(NY).date().isoformat()
        hours = schedule("XNYS", int(day[:4])).get(day)
        if not hours or now < hours[0]:
            return
        opening, closing = hours
        entry = week_dates(day)[0]
        path = self.root / fingerprint(account) / f"{entry}.json"

        def stale():
            current = self.context()
            return (
                self.stop.is_set()
                or not self.enabled
                or generation != self.generation
                or not current
                or current[0] != account
            )

        def save(message):
            with self.lock:
                if not stale():
                    write(path, encode(session))
                    self.message = message

        elapsed = (now - opening).total_seconds()
        live = entry == day and 60 <= elapsed < CUTOFF
        if live and monotonic() < self.next_poll:
            return
        if not live and elapsed < CUTOFF:
            return
        if (
            not live
            and monotonic() < self.next_audit
            and (
                now < closing - timedelta(minutes=5)
                or now >= closing
                or monotonic() < self.next_mark
            )
        ):
            return
        session = json.loads(path.read_bytes()) if path.is_file() else None
        if session and (session["version"] != VERSION or session["day"] != entry):
            raise ValueError("Incompatible observation")
        if live:
            if not session:
                if not seed or seed["entry"] != entry or not seed["picks"]:
                    return
                if seed["already_started"]:
                    self.message = "No clean pre-entry snapshot. Waiting for the next weekly plan."
                    return
                session = dict(
                    day=entry,
                    version=VERSION,
                    seed=seed,
                    plan=fingerprint(seed["picks"]),
                    feed="iex",
                    opening=opening.isoformat(),
                    exit_day=week_dates(entry)[-1],
                    frames=[],
                    models={},
                    marks={},
                )
            if session.get("final"):
                return
            if seed and seed["entry"] == entry and fingerprint(seed["picks"]) != session["plan"]:
                self.message = "Plan changed during entry. New decisions suspended."
                return
            self.next_poll = monotonic() + 20
            names = sorted({s for seq in session["seed"]["picks"].values() for s in seq})
            frame = self.market().frame(names, opening, now)
            second = (self.clock() - opening).total_seconds()
            if second >= CUTOFF or second < elapsed or stale():
                return
            if session["frames"] and second - session["frames"][-1]["second"] < 19:
                return
            frame.update(
                second=second,
                requested=elapsed,
                assets={s: assets[s] for s in names if s in assets},
            )
            session["frames"].append(frame)
            session["models"] = replay(session, second)
            save("Observing weekly entries on IEX")
            return
        if not session:
            self.next_audit = monotonic() + 15
            return
        if not session.get("final"):
            session.update(final=True, models=replay(session, CUTOFF))
            save("Window closed. Waiting for delayed consolidated quotes.")
        start = schedule("XNYS", int(entry[:4]))[entry][0]
        names = sorted({s for seq in session["seed"]["picks"].values() for s in seq})
        if (
            not session.get("audit")
            and now >= start + timedelta(minutes=21)
            and monotonic() >= self.next_audit
        ):
            self.next_audit = monotonic() + 300
            tape = self.market().audit(names, start, stale)
            if stale():
                return
            raw = encode(tape)
            models = replay(session, CUTOFF, tape)
            with self.lock:
                if stale():
                    return
                write(path.with_suffix(".json.gz"), gzip.compress(raw, compresslevel=2, mtime=0))
            session.update(
                provisional=session["models"],
                models=models,
                audit=dict(
                    feed="sip",
                    sha=hashlib.sha256(raw).hexdigest(),
                    coverage=sum(bool(v) for v in tape.values()),
                    symbols=len(names),
                    updates=sum(map(len, tape.values())),
                ),
            )
            save("Consolidated quote check complete")
        elif session.get("audit") or now < start + timedelta(minutes=21):
            self.next_audit = monotonic() + 15
        # Track identical liquidation marks for both simulated books. Never use a later
        # session as a substitute for a missed exit.
        if (
            closing - timedelta(minutes=5) <= now < closing
            and monotonic() >= self.next_mark
            and session.get("marks_complete") != day
        ):
            self.next_mark = monotonic() + 20
            quotes = self.market().quotes(names, opening)
            second = (self.clock() - opening).total_seconds()
            if second >= (closing - opening).total_seconds():
                return
            final = day == week_dates(entry)[-1]
            for arm, symbols in session["seed"]["picks"].items():
                for s in symbols:
                    key = arm + "|" + s
                    prior = session["marks"].get(key, {})
                    if prior.get("exit") or prior.get("day") == day:
                        continue
                    q = quotes.get(s)
                    if good(q, second):
                        session["marks"][key] = dict(
                            day=day,
                            bid=q["bid"],
                            at=q["at"],
                            exit=final or (arm == JOINT and checked == day and s in failed),
                        )
                    else:
                        session["marks"].pop(key, None)
            session["marked"] = day
            if len(session["marks"]) == sum(map(len, session["seed"]["picks"].values())):
                session["marks_complete"] = day
            save("Closing bid comparison recorded")

    def view(self, account, day=None):
        result = dict(
            enabled=self.enabled,
            message=self.message if self.enabled else "Observation paused",
            days=[],
            comparison=None,
        )
        if not account:
            return result
        folder = self.root / fingerprint(account)
        paths = {p.stem: p for p in sorted(folder.glob("????-??-??.json"), reverse=True)}
        result["days"] = list(paths)
        if day and day not in paths:
            raise ValueError("Unknown observation date")
        if paths:
            session = json.loads(paths[day or next(iter(paths))].read_bytes())
            # A paused session can outlive its entry week. Expire the display copy only.
            if not session.get("final") and self.clock() >= instant(session["opening"]) + timedelta(
                seconds=CUTOFF
            ):
                session.update(final=True, models=replay(session, CUTOFF))
            result["comparison"] = comparison(session, actual(self.db, account, session["day"]))
            result["simulation"] = fast_result(
                self.root.parent, account, session["day"], session["plan"]
            )
            uri = self.db.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.25)) as db:
                db.execute("PRAGMA query_only=ON")
                db.execute("BEGIN")
                result["weekly"] = read_weekly(
                    db, account, self.root.parent, session["day"], self.clock()
                )
        return result
