"""031 GC forward shadow. Integer USD cents. Never imports an order or account client."""

from collections import Counter, defaultdict
from decimal import Decimal as D
from math import ceil
from statistics import mean

from .strategies.weekly_peers import ADAPTIVE, FOLLOW, JOINT, MIX
from .weekly_trial import Book, confirmed, good, price
from .worker_weekly import weekly_limit, within_open_band

WEEKLY = {
    ADAPTIVE: ("adaptive", 300000),
    MIX: ("mix", 180000),
    FOLLOW: ("followers", 150000),
    JOINT: ("joint", 120000),
}
EVENTS = ("older", "scheduled")


def confidence(state, arm, trend, day):
    key = f"{arm}|{int(trend)}"
    returns = [v for end, v in state["history"].get(key, []) if end < day][-12:]
    avg = mean(returns) if returns else 0
    factor = 1 if len(returns) < 6 or avg == 0 else (1.5 if avg > 0 else 0.75)
    return dict(n=len(returns), mean=avg, factor=factor)


def size(base, votes, score, boosted):
    multiplier = D("2.5") if votes >= 2 else D(1)
    return min(100000, int(base * multiplier * D(str(score["factor"]))) if boosted else base)


def transfer(rows, ready, missing):
    for r in sorted(rows, key=lambda x: -x["votes"]):
        if r["symbol"] not in ready or r["votes"] < 3:
            continue
        room = min(100000 - r["base"], r["initial"] // 2)
        for donor in sorted(rows, key=lambda x: x["votes"]):
            if donor["arm"] == r["arm"] and donor["symbol"] in missing and donor["votes"] < 3:
                take = min(room, donor["base"])
                donor["base"] -= take
                r["base"] += take
                room -= take


def weekly_rows(picks):
    counts = Counter(s for names in picks.values() for s in set(names))
    rows = []
    for arm, (_, budget) in WEEKLY.items():
        names = picks.get(arm, [])
        if len(set(names)) != len(names):
            raise ValueError("Duplicate weekly symbol")
        total = sum(3 + counts[s] for s in names)
        for s in names:
            base = min(100000, budget * (3 + counts[s]) // total)
            rows.append(dict(arm=arm, symbol=s, votes=counts[s], base=base, initial=base))
    return rows


def filled(rows, tape, end):
    # Reuse the weekly observer's one-second delay, 100 ms dwell and group depth test.
    class Pending:
        def pending(self):
            return [r for r in rows if r["status"] == "pending"]

        fill = Book.fill

    book = Pending()
    confirmed(book, tape, 0, end)
    for r in rows:
        if r["status"] == "pending":
            r["status"] = "expired"


def reserve(row, amount, limit, second, minimum):
    row.update(status="budget", spent=0, qty="0", limit=str(limit), decision=second, amount=0)
    if amount >= minimum:
        row.update(status="pending", amount=amount)


def weekly(session, tape, state, trend, vol, boosted):
    seed = session["seed"]
    day = seed["entry"]
    rows = weekly_rows(seed["picks"])
    funds = min(seed["available"], 750000)
    rooms = defaultdict(lambda: 200000, seed["ticker_room"])
    for r in rows:
        s, a = r["symbol"], r["arm"]
        blocked = s in seed["blocked"] or a + "|" + s in seed["held"]
        r.update(
            status="blocked" if blocked else "waiting",
            spent=0,
            qty="0",
            amount=0,
            score=confidence(state, WEEKLY[a][0], trend, day),
        )
    for f in session["frames"]:
        sec = f["second"]
        if not 60 <= sec < 300:
            continue
        ready, missing = {}, set()
        for r in rows:
            if r["status"] != "waiting":
                continue
            s = r["symbol"]
            bars = f["bars"].get(s, {})
            q = f["quotes"].get(s)
            if f.get("assets", {}).get(s) is False:
                r["status"] = "ineligible"
                continue
            if not bars.get("0") or not good(q, sec):
                missing.add(s)
                continue
            op = D(bars["0"][0])
            ask = D(q["ask"])
            if not within_open_band(op, ask):
                missing.add(s)
                continue
            cap = weekly_limit(op)
            if r["votes"] >= 3:
                ready[s] = cap
                continue
            last = bars.get(str(int(sec // 60) - 1))
            if last and sec >= 80:
                bp = (
                    20
                    + 5 * (2 - r["votes"])
                    + 500 * (vol.get(s, 0.02) - 0.02)
                    - 5 * (funds >= 375000)
                )
                bp = min(40, max(5, round(bp)))
                ready[s] = min(cap, price(D(last[1]) * (10000 - bp) / 10000))
        waiting = [r for r in rows if r["status"] == "waiting"]
        transfer(waiting, ready, missing)
        for s, limit in ready.items():
            for r in waiting:
                if r["symbol"] != s:
                    continue
                target = size(r["base"], r["votes"], r["score"], boosted)
                r["target"] = target
                reserve(r, min(funds, rooms[s], target), limit, sec, 100)
                funds -= r["amount"]
                rooms[s] -= r["amount"]
    for r in rows:
        if r["status"] == "waiting":
            r["status"] = "no signal"
    filled(rows, tape, 300)
    return rows


def event_limit(tape, opening, second=0):
    q = next((x for x in reversed(tape) if x["at"] <= second), None)
    if not opening or not good(q, second, 5):
        return None
    ask, bid, op = D(q["ask"]), D(q["bid"]), D(str(opening))
    if not within_open_band(op, ask) or (ask - bid) > ask * D("0.002"):
        return None
    return min(price(ask * D("1.0005")), weekly_limit(op))


def event_rows(day, plan, live, state, trend, boosted, tape, opens, blocked):
    used = Counter()
    sectors = Counter()
    occupied = set(blocked)
    active = set()
    for x in live:
        used[x["arm"]] += x["spent"]
        sectors[x["sector"]] += x["spent"]
        occupied.add(x["symbol"])
        if x["arm"] in EVENTS:
            active.add(x["sector"])
    cap = dict(older=200000, scheduled=100000)
    recent = {}
    for arm in EVENTS:
        seq = [v for end, v in state["opportunities"].get(arm, []) if end < day][-20:]
        recent[arm] = mean(seq) if len(seq) >= 10 else 0
    winner = None
    if (
        sum(used[a] for a in WEEKLY) <= 350000
        and max(recent.values()) > 0
        and len(set(recent.values())) > 1
    ):
        winner = max(recent, key=recent.get)
        cap[winner] += 100000
    rows = []
    for event in plan["events"]:
        arm, s, sector = event["arm"], event["symbol"], event["sector"]
        score = confidence(state, arm, trend, day)
        base = 100000 if arm == "older" else (25000 if plan["environment"] < 0 else 50000)
        if arm == winner:
            base = min(100000, base * 3 // 2)
        target = size(base, len(event["families"]), score, boosted)
        r = dict(
            **event,
            base=base,
            target=target,
            score=score,
            spent=0,
            amount=0,
            qty="0",
            votes=len(event["families"]),
        )
        rows.append(r)
        limit = event_limit(tape.get(s, []), opens.get(s))
        if s in occupied or sector in active or len(active) >= 4 or sector == "other":
            r["status"] = "blocked"
        elif not limit:
            r["status"] = "no signal"
        else:
            room = min(
                target,
                cap[arm] - used[arm],
                300000 - sum(used[k] for k in EVENTS),
                750000 - sum(used[k] for k in (*WEEKLY, *EVENTS)),
                870000 - sum(used.values()),
                250000 - sectors[sector],
            )
            reserve(r, room, limit, 0, 15000)
            if r["amount"]:
                occupied.add(s)
                active.add(sector)
                used[arm] += room
                sectors[sector] += room
    filled(rows, tape, 60)
    return rows


def exit_bid(quotes, qty):
    for i, q in enumerate(quotes):
        start = max(1, q["at"])
        if i + 1 < len(quotes) and quotes[i + 1]["at"] <= start:
            continue
        if start + 0.1 >= 60:
            break
        if not good(q, start + 0.1, 5):
            continue
        worst = D(q["bid"])
        for j in range(i, len(quotes)):
            x = quotes[j]
            if not good(x, max(start, x["at"]), 5) or D(x["bid_size"]) < qty:
                break
            worst = min(worst, D(x["bid"]))
            if j + 1 == len(quotes) or quotes[j + 1]["at"] > start + 0.1:
                return worst
    return None


def net(row, bid):
    cost = row["spent"] / 100
    qty = float(row["qty"])
    value = float(bid) * qty
    # Forward portion of 026's Alpaca direct-cost scenario, after October 2026.
    return (
        value - cost - 0.0008 * (value + cost) - 0.000006 * qty - ceil(value * 20.60 / 10000) / 100
    )


def compare(rows, paper):
    actual = {(r["arm"], r["symbol"]): r for r in paper}
    matched = misses = extra = 0
    delta = D(0)
    details = []
    for row in rows:
        p = actual.pop((row["arm"], row["symbol"]), {})
        if row["spent"] and p.get("spent"):
            matched += 1
            delta += min(D(p["qty"]), D(row["qty"])) * (D(p["avg"]) - D(row["avg"]))
        elif p.get("spent"):
            misses += 1
        elif row["spent"] and row["arm"] in WEEKLY:
            extra += 1
        details.append(dict(**row, paper=p))
    for p in actual.values():
        if p["spent"]:
            misses += 1
            details.append(
                dict(arm=p["arm"], symbol=p["symbol"], spent=0, status="paper only", paper=p)
            )
    return dict(
        rows=details,
        matched=matched,
        misses=misses,
        extra=extra,
        saving=round(float(delta) * 100),
        paper=sum(r["spent"] for r in paper),
    )
