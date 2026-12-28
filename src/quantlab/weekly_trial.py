"""Pure weekly entry comparison. Amounts in integer cents, prices as decimal strings.

Each replay starts with an independent copy of the pre-entry cash snapshot. No broker
objects, paper ledger writes or order submission functions belong in this module.
"""

from collections import defaultdict
from decimal import ROUND_DOWN
from decimal import Decimal as D

from .worker_weekly import weekly_limit, within_open_band

CUTOFF = 300
POLICIES = ("original", "selective")


def cents(value):
    return int((D(str(value)) * 100).to_integral_value(rounding=ROUND_DOWN))


def price(value):
    return D(str(value)).quantize(D("0.01"), rounding=ROUND_DOWN)


def good(q, now, age=60):
    if not q or not 0 <= now - q["at"] < age:
        return False
    bid, ask = D(q["bid"]), D(q["ask"])
    return (
        bid.is_finite()
        and ask.is_finite()
        and 0 < bid <= ask
        and D(q["size"]) > 0
        and D(q["bid_size"]) > 0
    )


def quote_limit(mode, opening, first_close, last, ask, second):
    """The slow path uses only the last *completed* minute at this poll."""
    if second < 60 or second >= CUTOFF or not within_open_band(opening, ask):
        return None
    if mode in ("original", "fast"):
        return weekly_limit(opening)
    if not last:
        return None
    if first_close > opening and ask >= first_close:
        return weekly_limit(opening)
    if second < 80:
        return None
    return min(weekly_limit(opening), price(last * D("0.998")))


def slots(seed, mode, opens):
    result = []
    for arm, names in seed["picks"].items():
        if not names:
            continue
        base = seed["limits"][arm] // len(names)
        valid = sum(s in opens for s in names)
        for symbol in names:
            requested = base
            if mode == "selective":
                requested = seed["limits"][arm] // valid if symbol in opens else 0
            status = "waiting"
            if symbol in seed["blocked"] or arm + "|" + symbol in seed["held"]:
                status = "held"
            elif not requested:
                status = "missing"
            result.append(
                dict(
                    arm=arm,
                    symbol=symbol,
                    base=base,
                    target=requested,
                    status=status,
                    reason=status,
                    amount=0,
                    spent=0,
                    qty="0",
                    extra=0,
                )
            )
    return result


class Book:
    """One reservation per strategy slot. Cumulative fills never increase free cash."""

    def __init__(self, seed, mode, opens):
        self.mode = mode
        self.rows = slots(seed, mode, opens)
        self.first = {}
        self.initial = seed["available"]
        self.free = self.initial
        self.maximum = seed["order_cap"]
        self.arms = seed["room"].copy()
        self.tickers = defaultdict(lambda: seed["ticker_cap"], seed["ticker_room"])

    def submit(self, row, limit, now):
        s, a = row["symbol"], row["arm"]
        amount = min(row["target"], self.maximum, self.free - 1, self.arms[a], self.tickers[s])
        if amount < 100:
            row.update(status="budget", reason="budget")
            return
        self.free -= amount + 1
        self.arms[a] -= amount
        self.tickers[s] -= amount
        row.update(
            status="pending",
            reason="submitted",
            amount=amount,
            limit=str(limit),
            decision=now,
            extra=max(0, amount - row["base"]),
        )

    def pending(self):
        return [r for r in self.rows if r["status"] in ("pending", "partial", "cancel requested")]

    def request_expiry(self):
        for r in self.rows:
            if r["status"] == "waiting":
                r["status"] = "skipped"
            elif r["status"] in ("pending", "partial"):
                r.update(status="cancel requested", reason="cutoff")

    def confirm_expiry(self, row):
        if row["status"] != "cancel requested":
            return
        unused = row["amount"] - row["spent"]
        self.free += unused + int(not row["spent"])
        self.arms[row["arm"]] += unused
        self.tickers[row["symbol"]] += unused
        row.update(status="part expired" if row["spent"] else "expired", reason="cutoff")

    def fill(self, row, ask, shares, second, arrival=False, partial=True):
        """Consume depth once, in frozen plan order. A resting bid pays its limit."""
        limit = D(row["limit"])
        if (
            row["status"] not in ("pending", "partial", "cancel requested")
            or ask > limit
            or ask <= 0
            or second < row["decision"] + 1
            or second >= CUTOFF
        ):
            return D(0)
        remaining = row["amount"] - row["spent"]
        capacity = cents(shares * ask)
        if capacity < remaining and not partial:
            return D(0)
        spend = min(remaining, capacity)
        if spend <= 0:
            return D(0)
        px = ask if arrival else limit
        qty = D(spend) / 100 / px
        spent = row["spent"] + spend
        total = D(row["qty"]) + qty
        status = "filled" if spent == row["amount"] else "partial"
        if status == "partial" and row["status"] == "cancel requested":
            status = "cancel requested"
        row.update(
            spent=spent,
            qty=str(total),
            avg=str(D(spent) / 100 / total),
            fill=second,
            offer=str(ask),
            status=status,
            reason=status,
        )
        return D(spend) / 100 / ask

    def decide_verified(self, frame, observations):
        """Fast study only. Use eligibility known at the poll, never a later answer."""
        snapshot = next((f for f in reversed(observations) if f["second"] <= frame["second"]), {})
        self.decide(dict(frame, assets=snapshot.get("assets", {})), require_eligibility=True)

    def decide(self, frame, *, require_eligibility=False):
        now = frame["second"]
        blocked = self.mode == "original" and (
            bool(self.pending()) or any(r.get("fill", -1) + 0.5 > now for r in self.rows)
        )
        for row in self.rows:
            if row["status"] != "waiting":
                continue
            s = row["symbol"]
            if require_eligibility and frame["assets"].get(s) is not True:
                # Retry on a later poll if the live worker verifies eligibility.
                row["reason"] = "ineligible" if frame["assets"].get(s) is False else "unverified"
                continue
            if frame.get("assets", {}).get(s) is False:
                row.update(status="ineligible", reason="ineligible")
                continue
            bars = frame["bars"].get(s, {})
            if "0" in bars:
                self.first.setdefault(s, bars["0"])
            first = self.first.get(s)
            q = frame["quotes"].get(s)
            if not first:
                row["reason"] = "missing"
                continue
            if not good(q, now):
                row["reason"] = "quote"
                continue
            op, close = map(D, first)
            ask = D(q["ask"])
            if not within_open_band(op, ask):
                row["reason"] = "band"
                continue
            if blocked:
                row["reason"] = "pending elsewhere"
                continue
            last = first if now < 120 else bars.get(str(int(now // 60) - 1))
            limit = quote_limit(self.mode, op, close, D(last[1]) if last else None, ask, now)
            if limit is None:
                row["reason"] = "waiting for close" if now >= 80 else "waiting 20s"
                continue
            row.update(
                eligible=frame.get("assets", {}).get(s),
                open=first[0],
                close=first[1],
                anchor=last[1] if last else None,
                ask=q["ask"],
                quote_time=q["at"],
            )
            self.submit(row, limit, now)

    def report(self):
        fees = sum(r["amount"] > 0 and r["status"] != "expired" for r in self.rows)
        spent = sum(r["spent"] for r in self.rows)
        reserved = sum(r["amount"] - r["spent"] for r in self.pending())
        if self.free < 0 or spent + reserved + fees + self.free != self.initial:
            raise ValueError("Unbalanced observation")
        return dict(
            rows=self.rows,
            spent=spent,
            reserved=reserved,
            available=self.free,
            fees=fees,
            submitted=sum(r["amount"] > 0 for r in self.rows),
            fills=sum(r["spent"] > 0 for r in self.rows),
            redistributed=sum(max(0, r["spent"] - r["base"]) for r in self.rows),
        )


def sample(book, frame, used):
    # Repeated snapshots of a single quote cannot supply a second fill.
    for s, q in frame["quotes"].items():
        if not good(q, frame["second"], 5) or q["at"] <= used.get(s, -1):
            continue
        used[s] = q["at"]
        depth = D(q["size"])
        for r in book.pending():
            if r["symbol"] == s:
                depth -= book.fill(r, D(q["ask"]), depth, q["at"])


def confirmed(book, quotes, start, end):
    """Reconcile the preceding interval only, without using future evidence at a poll.

    Require a two-sided consolidated offer continuously covering the entire symbol
    for 100 ms. One full group per ticker, no double counting displayed shares.
    """
    groups = defaultdict(list)
    for r in book.pending():
        groups[r["symbol"]].append(r)
    for s, rows in groups.items():
        limit = min(D(r["limit"]) for r in rows)
        amount = sum(r["amount"] for r in rows)
        arrival = max(r["decision"] + r.get("route_delay", 1) for r in rows)
        # A continuous offer may straddle a poll. Revisit only the final 100 ms.
        first = max(start - 0.1, arrival)
        stamp = None
        right = first
        worst = D(0)
        tape = quotes.get(s, [])
        for i, q in enumerate(tape):
            when = q["at"]
            if when >= end:
                break
            until = min(end, tape[i + 1]["at"] if i + 1 < len(tape) else end, when + 5)
            if until <= first or until <= when:
                continue
            ask = D(q["ask"])
            size = D(q["size"])
            left = max(when, first)
            if not good(q, left, 5) or ask > limit or cents(size * ask) < amount:
                stamp = None
                continue
            if stamp is None or left > right:
                stamp, worst = left, ask
            worst = max(worst, ask)
            right = until
            if stamp + 0.1 < until:
                for r in rows:
                    book.fill(r, worst, size, stamp, arrival=stamp == arrival, partial=False)
                break


def replay(session, now, tape=None):
    frames = session["frames"]
    if not frames:
        return {}
    opens = {s for s, bars in frames[0]["bars"].items() if "0" in bars}
    result = {}
    for mode in POLICIES:
        book = Book(session["seed"], mode, opens)
        last = 0
        used = {}
        for frame in frames:
            second = frame["second"]
            if second > now or second >= CUTOFF or second < 60 or second <= last:
                continue
            if tape is None:
                sample(book, frame, used)
            else:
                confirmed(book, tape, last, second)
            book.decide(frame)
            last = second
        if now >= CUTOFF:
            if tape is not None:
                confirmed(book, tape, last, CUTOFF)
            # A closed simulation tape confirms expiry after every eligible fill.
            # Real broker cancellations can race fills beyond the cutoff.
            book.request_expiry()
            for row in book.pending():
                book.confirm_expiry(row)
        result[mode] = book.report()
    return result
