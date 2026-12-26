"""Passive delayed GC observation. A single isolated writer per local app."""

import gzip
import hashlib
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D
from statistics import mean
from threading import Event, Thread

from . import ac_calendar, ac_data, ac_signals
from . import ac_model as model
from .calendars import schedule, sessions
from .data.providers import NY, credentials, sec_contact_ready
from .domain import instant
from .strategies.weekly_peers import JOINT, broken
from .weekly_trial import cents
from .weekly_watch import VERSION, actual, encode, fingerprint, write
from .worker_weekly import week_dates

BOOKS = ("control", "gc")
SEED = "412df5c3fd086ed262560e69223fdcef53e3c3d2899f73df029eee7b2c9de6ab"


def new_state(root, day):
    seed = root / "seed.json"
    initial = dict(through=None, history={}, opportunities={})
    if seed.is_file():
        payload = seed.read_bytes()
        if hashlib.sha256(payload).hexdigest() != SEED:
            raise ValueError("Unverified confidence seed")
        if json.loads(payload)["through"] < day:
            initial = json.loads(payload)
    return dict(version=1, **initial, days={}, open={k: [] for k in (*BOOKS, "probes")})


def holdings(db, account, day):
    # A read-only cost snapshot for the common sleeves, including canceled partial fills.
    with closing(
        sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
    ) as conn:
        rows = conn.execute(
            """SELECT strategy,symbol,side,qty,avg,day FROM paper_basket_orders
                           WHERE account=? AND day<=? ORDER BY day,rowid""",
            (account, day),
        ).fetchall()
    lots = defaultdict(list)
    sold = set()
    for arm, s, side, qty, avg, d in rows:
        amount = D(qty or 0)
        if amount <= 0:
            continue
        if side == "buy":
            if D(avg or 0) <= 0:
                raise ValueError("Missing paper cost")
            lots[arm, s].append([amount, D(avg)])
        else:
            if d == day:
                sold.add(s)
            for lot in lots[arm, s]:
                take = min(amount, lot[0])
                amount -= take
                lot[0] -= take
    return [
        dict(arm=a, symbol=s, spent=cents(sum(q * p for q, p in seq)))
        for (a, s), seq in lots.items()
        if any(q > 0 for q, _ in seq)
    ], sold


def seed_session(path, day):
    session = json.loads(path.read_bytes())
    if (
        session["version"] != VERSION
        or session["day"] != day
        or session["seed"]["entry"] != day
        or session["seed"]["already_started"]
        or not session.get("final")
        or not session["frames"]
        or session["plan"] != fingerprint(session["seed"]["picks"])
    ):
        raise ValueError("Invalid weekly snapshot")
    raw = gzip.decompress(path.with_suffix(".json.gz").read_bytes())
    if hashlib.sha256(raw).hexdigest() != session["audit"]["sha"]:
        raise ValueError("Unverified SIP tape")
    return session, json.loads(raw)


def open_lots(state, book, day, rows, trend, info):
    for r in rows:
        if r["spent"]:
            s = r["symbol"]
            sector = info.get(s, [None, None, "other"])[2]
            state["open"][book].append(
                dict(
                    symbol=s,
                    sector=r.get("sector", sector),
                    entry=day,
                    exit=r.get("exit", week_dates(day)[-1]),
                    arm=r["arm"],
                    trend=trend,
                    qty=r["qty"],
                    spent=r["spent"],
                )
            )


def joint_due(state, day, px):
    first = week_dates(day)[0]
    if day == first or first not in state["days"]:
        return set()
    entry = state["days"][first]
    failed = set()
    for leader, follower, peers in entry["groups"]:
        names = [leader, *peers, "SPY"]
        p = px.loc[entry["signal"] :, names]
        if p.empty or p.isna().any().any():
            raise ValueError("Missing coordinated closing prices")
        relative = (p / p.iloc[0]).sub(p.SPY / p.SPY.iloc[0], axis=0)
        if any(broken(row, leader, peers) for _, row in relative.iloc[1:].iterrows()):
            failed.update([leader, follower])
    return failed


def settle(state, feed, day, minute, symbols=None):
    groups = defaultdict(list)
    for book, positions in state["open"].items():
        for r in positions:
            if minute == 0:
                due = r["arm"] == JOINT and r["symbol"] in symbols
            else:
                due = r["exit"] == day and minute == (-5 if r["arm"] in model.WEEKLY else -15)
            if due:
                groups[book, r["symbol"], r["entry"] if book == "probes" else None].append(r)
    if not groups:
        return
    tape = feed.tape(day, minute, {s for _, s, _ in groups})
    for (book, s, _), group in groups.items():
        returns = []
        for batch in [[r] for r in group] if book == "probes" else [group]:
            bid = model.exit_bid(tape.get(s, []), sum(D(r["qty"]) for r in batch))
            for r in batch:
                state["open"][book].remove(r)
                result = model.net(r, bid) if bid is not None else None
                if book != "probes":
                    record = state["days"][r["entry"]]
                    row = next(x for x in record[book] if x["arm"] == r["arm"] and x["symbol"] == s)
                    row.update(closed=day, bid=str(bid) if bid else None, net=result)
                if result is None:
                    # An unpriced exit is censored, never a zero-return training sample.
                    continue
                ret = result * 100 / r["spent"]
                if book == "control":
                    arm = model.WEEKLY[r["arm"]][0] if r["arm"] in model.WEEKLY else r["arm"]
                    key = f"{arm}|{int(r['trend'])}"
                    state["history"][key] = (state["history"].get(key, []) + [[day, ret]])[-12:]
                if book == "probes":
                    returns.append(min(0.10, max(-0.10, ret)))
        if returns:
            arm = group[0]["arm"]
            seq = state["opportunities"].get(arm, [])
            state["opportunities"][arm] = (seq + [[day, mean(returns)]])[-20:]


def probes(plan, tape, opens):
    # Independent $750 opportunities train the group budget even if the sleeve was full.
    for event in plan["events"]:
        s = event["symbol"]
        for sec in range(0, 51, 10):
            limit = model.event_limit(tape.get(s, []), opens.get(s), sec)
            if limit:
                row = event.copy()
                model.reserve(row, 75000, limit, sec, 15000)
                model.filled([row], tape, 60)
                if row["spent"]:
                    yield row


def capital(record, state, held):
    shared = [r for r in held if r["arm"] not in model.WEEKLY]
    common = sum(r["spent"] for r in shared)
    record["paper_cost"] = sum(r["spent"] for r in held)
    record["shared"] = common
    for book in BOOKS:
        record[book + "_cost"] = common + sum(r["spent"] for r in state["open"][book])
    return shared


def enter_events(state, record, day, plan, tape, opens, shared, blocked, info):
    trend = record["trend"]
    for book in BOOKS:
        live = state["open"][book] + shared
        rows = model.event_rows(day, plan, live, state, trend, book == "gc", tape, opens, blocked)
        record[book].extend(rows)
        open_lots(state, book, day, rows, trend, info)
    open_lots(state, "probes", day, probes(plan, tape, opens), trend, info)


class ACWatch:
    """Consumes copies of the weekly observer's inputs. No callback into the order loop."""

    def __init__(self, store, context, clock=lambda: datetime.now(UTC), sources=ac_data.Sources):
        self.var = store.root
        self.root = store.root / "ac-shadow"
        self.db = store.db
        self.context = context
        self.clock = clock
        self.sources = sources
        self.stop = Event()
        self.status = "Waiting for automatic paper monitoring"
        self.calendar = "Waiting for calendar"
        self.next_calendar = {}

    def start(self):
        Thread(target=self.run, name="ac-shadow", daemon=True).start()

    def run(self):
        while not self.stop.wait(30):
            try:
                self.tick()
            except InterruptedError:
                self.status = "Observation suspended"
            except Exception:
                # Exceptions may contain headers, paths or query parameters.
                self.status = "Shadow inputs unavailable. Retrying in five minutes."
                self.stop.wait(270)

    def calendar_for(self, day):
        return ac_calendar.collect(self.root, day, self.clock)

    def refresh_calendar(self, now):
        today = now.astimezone(NY).date()
        days = sorted(sessions("XNYS", today.isoformat(), (today + timedelta(days=9)).isoformat()))
        for d in days:
            if not ac_calendar.targets(d) or ac_calendar.cutoff(d) < now:
                continue
            if ac_calendar.cutoff(d) - now > ac_calendar.MAX_AGE or now < self.next_calendar.get(
                d, now
            ):
                return
            self.next_calendar[d] = now + timedelta(minutes=30)
            try:
                obj = self.calendar_for(d)
                self.calendar = (
                    f"{d} · {obj['source']} · {len(obj['rows'])} scheduled · {obj['asof'][:16]} UTC"
                )
            except Exception:
                self.calendar = f"{d} · Calendar unavailable. Will retry."
            return

    def tick(self):
        account = self.context()
        if not account:
            self.status = "Paused or waiting for automatic paper monitoring"
            return
        now = self.clock()
        day = now.astimezone(NY).date().isoformat()
        hours = schedule("XNYS", int(day[:4])).get(day)
        folder = self.root / fingerprint(account)
        snapshot = folder / "capital" / f"{day}.json"
        # Freeze the common holdings before the simulated 09:46 decision. A late restart
        # may still compare the weekly legs but must not reuse later sales for event capacity.
        if hours and hours[0] + timedelta(minutes=15) <= now < hours[0] + timedelta(minutes=16):
            held, sold = holdings(self.db, account, day)
            seen = self.clock()
            if (
                seen < hours[0] + timedelta(minutes=16)
                and self.context() == account
                and not self.stop.is_set()
            ):
                write(
                    snapshot, encode(dict(held=held, sold=sorted(sold), observed=seen.isoformat()))
                )
            return
        self.refresh_calendar(now)
        if not hours or now < hours[0] + timedelta(minutes=34):
            self.status = "Waiting for delayed SIP data after 10:04 New York"
            return
        if hours[1] - timedelta(minutes=20) <= now < hours[1]:
            self.status = "Waiting for the closing window to finish"
            return
        path = folder / "state.json"
        state = json.loads(path.read_bytes()) if path.exists() else new_state(self.root, day)
        if state["version"] != 1 or max(state["days"], default=day) > day:
            raise ValueError("Incompatible shadow history")

        def wait(seconds):
            if self.stop.wait(seconds) or self.context() != account:
                raise InterruptedError
            current = self.clock()
            if (
                current.astimezone(NY).date().isoformat() != day
                or hours[1] - timedelta(minutes=20) <= current < hours[1]
            ):
                raise InterruptedError

        def save():
            wait(0)
            write(path, encode(state))

        feed = self.sources(self.root / "market", self.clock, wait)
        for end in sorted({r["exit"] for seq in state["open"].values() for r in seq}):
            close = schedule("XNYS", int(end[:4]))[end][1]
            if now >= close + timedelta(minutes=13):
                for minute in (-15, -5):
                    settle(state, feed, end, minute)
                save()
        record = state["days"].get(day)
        if record and record.get("finished"):
            self.status = record["status"]
            return
        first = week_dates(day)[0]
        observation = self.var / "weekly-observations" / fingerprint(account) / f"{first}.json"
        plan_path = self.var / "weekly-paper" / f"{first}.json"
        plan = json.loads(plan_path.read_bytes()) if plan_path.is_file() else {}
        if first not in state["days"] and (
            day != first or (plan.get("picks", True) and not observation.is_file())
        ):
            self.status = "Missing weekly observation. Waiting for a complete entry week."
            return
        if not plan or plan.get("entry") != first:
            self.status = "Waiting for the dated weekly plan"
            return
        self.status = "Checking completed sessions and prior exits"
        info = ac_signals.universe(self.var)
        days = ac_data.prior_days(day)
        previous = state.get("universe", {})
        removed = (
            {s: v for s, v in previous.items() if s not in info}
            if state.get("last") == days[-1]
            else {}
        )
        data = feed.history(day, sorted(set(info) | set(removed) | {"SPY"}), days)
        prices = ac_signals.prices(data, days)
        px = prices[0]
        trend, vol = ac_signals.market(px)
        observed = self.clock()
        if snapshot.exists():
            saved = json.loads(snapshot.read_bytes())
            observed = instant(saved["observed"])
            if not hours[0] + timedelta(minutes=15) <= observed < hours[0] + timedelta(minutes=16):
                raise ValueError("Wrong capital snapshot")
            held, sold = saved["held"], set(saved["sold"])
        else:
            held, sold = holdings(self.db, account, day)
        if record is None:
            record = state["days"][day] = dict(
                trend=trend,
                control=[],
                gc=[],
                status="Weekly comparison ready",
                observed=observed.isoformat(),
            )
            if day == first:
                record.update(signal=plan["signal"], groups=plan["groups"], weekly=[])
                if observation.exists():
                    session, tape = seed_session(observation, day)
                    seed = session["seed"]
                    if seed["signal"] != plan["signal"] or any(
                        seed["picks"].get(a) != v for a, v in plan["picks"].items()
                    ):
                        raise ValueError("Changed weekly plan")
                    names = sorted({s for seq in seed["picks"].values() for s in seq})
                    if not all(tape.get(s) for s in names):
                        raise ValueError("Incomplete consolidated tape")
                    frames = feed.frames(day, names)
                    for frame in frames:
                        prior = [f for f in session["frames"] if f["second"] <= frame["second"]]
                        frame["assets"] = prior[-1].get("assets", {}) if prior else {}
                    session = dict(session, frames=frames)
                    record.update(
                        weekly=names,
                        polls=len(session["frames"]),
                        audit=session["audit"],
                    )
                    for book in BOOKS:
                        rows = model.weekly(session, tape, state, trend, vol, book == "gc")
                        record[book] = rows
                        open_lots(state, book, day, rows, trend, info)
            else:
                failed = joint_due(state, day, px)
                settle(state, feed, day, 0, failed)
                record["failed"] = sorted(failed)
            record["removed"] = removed
            state.update(universe=info, last=day)
            capital(record, state, held)
            save()
        if record["trend"] != trend or state["universe"] != info:
            raise ValueError("Changed shadow inputs")
        try:
            cal = self.calendar_for(day)
        except Exception:
            cal = None
        record["calendar"] = cal
        agent = credentials().get("SEC_USER_AGENT", "")
        if not sec_contact_ready(agent):
            record.update(
                status="Weekly only · SEC_USER_AGENT needs a valid contact for event signals",
                finished=True,
            )
        elif not cal:
            record.update(
                status="Weekly only · no fresh pre-cutoff earnings calendar", finished=True
            )
        elif not snapshot.exists():
            record.update(status="Weekly only · missing 09:45 capital snapshot", finished=True)
        elif px.iloc[-1].count() < 0.95 * len(info) or sum(
            v[2] != "other" for v in info.values()
        ) < 0.90 * len(info):
            record.update(
                status="Weekly only · insufficient market or sector coverage", finished=True
            )
        else:
            self.status = "Weekly ready · collecting dated SEC filings for the event comparison"
            self.events(state, record, day, days, info, feed, prices, held, sold)
        self.status = record["status"]
        save()
        if self.clock() >= hours[1] + timedelta(minutes=13):
            for minute in (-15, -5):
                settle(state, feed, day, minute)
            save()

    def events(self, state, record, day, days, info, feed, prices, held, sold):
        filings = feed.filings(day, info, days)
        combined = {**info, **record["removed"]}
        other = {s for s, v in info.items() if "other" in filings.get(day, {}).get(str(v[1]), [])}
        opens = feed.opens(day, other | {"SPY"}) if other else {}
        weekly = state["days"][week_dates(day)[0]]["weekly"]
        plan = ac_signals.generate(
            day,
            info,
            prices,
            filings,
            record["calendar"],
            ac_signals.insider_votes(self.var, day, days),
            weekly,
            ac_signals.network(self.var, day),
            record["removed"],
            opens,
        )
        names = {r["symbol"] for r in plan["events"]}
        opens.update(feed.opens(day, names) if names else {})
        tape = feed.tape(day, 16, names)
        shared = capital(record, state, held)
        for r in shared:
            r["sector"] = combined.get(r["symbol"], [None, None, "other"])[2]
        enter_events(
            state,
            record,
            day,
            plan,
            tape,
            opens,
            shared,
            sold | set(record.get("failed", [])),
            combined,
        )
        capital(record, state, held)
        record.update(
            eligible=plan["eligible"],
            environment=plan["environment"],
            finished=True,
            status=f"Delayed comparison · {plan['eligible']} eligible stocks · {len(names)} event candidates",
        )

    def view(self, account, day=None):
        result = dict(message=self.status, calendar=self.calendar)
        if not account:
            return result
        path = self.root / fingerprint(account) / "state.json"
        if not path.exists():
            return result
        state = json.loads(path.read_bytes())
        days = state["days"]
        if not days:
            return result
        first = day or week_dates(max(days))[0]
        if first not in days:
            return result
        week = [d for d in week_dates(first) if d in days]
        latest = days[week[-1]]
        rows = [dict(**r, day=d) for d in week for r in days[d]["gc"]]
        comparison = model.compare(rows, actual(self.db, account, first))
        settled = [r for r in rows if "closed" in r]
        net = (
            sum(r["net"] for r in settled)
            if settled and all(r["net"] is not None for r in settled)
            else None
        )
        result.update(
            comparison=dict(
                **comparison,
                day=week[-1],
                status=latest["status"],
                through=state["through"],
                calendar=latest.get("calendar"),
                paper_cost=latest["paper_cost"],
                gc_cost=latest["gc_cost"],
                control_cost=latest["control_cost"],
                shared=latest["shared"],
                observed=latest["observed"],
                closed=len(settled),
                net=net,
                missing=sum(r["net"] is None for r in settled),
            )
        )
        return result
