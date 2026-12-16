"""Historical bid/ask sampling and quote-level strategy simulation."""

import math
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import urlencode

from ..domain import instant
from ..strategies import fast_dollar_exit
from ..strategies.opening_ema_trailing import exit_levels, spread_fits_trail
from .providers import Alpaca, request_json

POLL = timedelta(seconds=20)
FRESH = timedelta(seconds=60)
D = Decimal


@dataclass(frozen=True)
class Quote:
    observed: datetime
    stamp: datetime
    bid: Decimal
    ask: Decimal

    def usable(self):
        return (
            timedelta(0) <= self.observed - self.stamp <= FRESH
            and self.bid.is_finite()
            and self.ask.is_finite()
            and 0 < self.bid <= self.ask
        )


def historical_updates(symbol, feed, opening, end):
    headers = Alpaca().headers
    params = dict(
        feed=feed, start=opening.isoformat(), end=end.isoformat(), limit=10000, sort="asc"
    )
    tokens = set()
    while True:
        page = request_json(
            f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes?" + urlencode(params), headers
        )
        for row in page["quotes"] or []:
            raw = row["t"]
            stamp = instant(raw)
            # An update just after a polling boundary must arrive at the following check.
            fraction = raw.partition(".")[2].rstrip("Z")
            if raw.endswith("Z") and any(c != "0" for c in fraction[6:]):
                stamp += timedelta(microseconds=1)
            yield stamp, D(str(row["bp"])), D(str(row["ap"]))
        token = page.get("next_page_token")
        if not token:
            return
        if token in tokens:
            raise ValueError("Historical quotes returned a repeated page token")
        tokens.add(token)
        params["page_token"] = token
        time.sleep(0.35)


def sample_updates(updates, opening, end):
    tick, latest = opening, None
    for stamp, bid, ask in updates:
        if latest and stamp < latest[0]:
            raise ValueError("Historical quote updates arrived out of order")
        while tick < stamp and tick < end:
            if latest:
                yield Quote(tick, *latest)
            tick += POLL
        latest = stamp, bid, ask
    while tick < end:
        if latest:
            yield Quote(tick, *latest)
        tick += POLL


def simulate(
    quotes,
    decision,
    closing,
    distance,
    filtered,
    *,
    fast=False,
    details=None,
    notional=D(1500),
    entry_spread_ok=None,
):
    """Replay one entry opportunity, including its full round trip when filled."""
    entry = peak = qty = entry_time = None
    reason = "no entry quote"
    for q in quotes:
        if q.observed >= closing:
            break
        if entry is None and q.observed > decision + FRESH:
            break
        if q.observed < decision or not q.usable():
            continue
        if entry is None:
            if q.stamp < decision:
                continue
            if filtered:
                if entry_spread_ok and not entry_spread_ok(q.bid, q.ask):
                    reason = "spread filter"
                    continue
                if fast and not fast_dollar_exit.affordable_entry(q.bid, q.ask, notional):
                    reason = "cost filter"
                    continue
                if not fast and not spread_fits_trail(q.bid, q.ask, distance):
                    reason = "spread filter"
                    continue
            entry = q.ask * D("1.0002")
            entry_time = q.observed
            peak = entry
            risk_distance = entry * fast_dollar_exit.LOSS if fast else distance
            qty = (
                D(math.floor(min(notional / entry, notional * D(".05") / risk_distance) * 10**6))
                / 10**6
            )
            if fast and details is not None:
                details.update(
                    entry_time=entry_time.isoformat(),
                    entry_ask=q.ask,
                    quantity=qty,
                    entry_bid=q.bid,
                    filled=qty * entry,
                    target=qty * entry * fast_dollar_exit.GAIN,
                    loss=qty * entry * fast_dollar_exit.LOSS,
                )
            continue
        timed_out = fast and q.observed >= entry_time + fast_dollar_exit.HOLD
        if q.stamp < entry_time and not timed_out and q.observed < closing - timedelta(minutes=5):
            continue
        peak = max(peak, q.bid)
        if fast:
            stop, target, _, _ = fast_dollar_exit.levels(entry, qty, peak)
        else:
            stop, target = exit_levels(entry, peak, distance)
        if q.observed >= closing - timedelta(minutes=5):
            reason = "session exit"
        elif timed_out:
            reason = "five-minute exit"
        elif q.bid <= stop:
            reason = "trailing stop"
        elif q.bid >= target:
            reason = "target"
        else:
            continue
        net = qty * (q.bid * D(".9998") - entry) - D(".02")
        if details is not None:
            details["hold"] = (q.observed - entry_time).total_seconds()
            details.update(exit_time=q.observed.isoformat(), exit_bid=q.bid, exit_ask=q.ask)
        return reason, net
    return ("unresolved exit" if entry is not None else reason), None
