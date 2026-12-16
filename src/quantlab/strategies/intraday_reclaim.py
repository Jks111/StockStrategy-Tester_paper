"""Recurring long entries on a modest recovery after a pullback."""

from datetime import timedelta
from decimal import Decimal
from statistics import median

from ..domain import Signal, instant

ID = "intraday_reclaim"
DESCRIPTION = dict(
    id=ID,
    name="Intraday pullback reclaim",
    family="quote_replay",
    timeframe="5Min",
    defaults={},
    description="Scan five completed bars for a pullback in a rising market and buy a modest recovery with a narrow spread.",
)
BAR = timedelta(minutes=5)


def narrow_spread(bid, ask):
    return 0 < bid <= ask and (ask - bid) * 10000 <= (ask + bid) / Decimal(2)


def evaluate(ctx):
    if ctx.position or ctx.index < 4:
        return None
    bars = ctx.history[-5:]
    if any(
        a.session != b.session or instant(a.time) + BAR != instant(b.time)
        for a, b in zip(bars, bars[1:])
    ):
        return None
    a, b, peak, pullback, last = bars
    if instant(last.time) + BAR >= instant(last.session_end) - timedelta(minutes=30):
        return None
    recovery_ceiling = last.open * 1.0015
    if ctx.params.get("scale_pullback"):
        window = ctx.history[-8:]
        if len(window) != 8 or any(
            p.session != q.session or instant(p.time) + BAR != instant(q.time)
            for p, q in zip(window, window[1:])
        ):
            return None
        typical = median(bar.high - bar.low for bar in window[:-2])
        if typical <= 0 or peak.close - pullback.close < typical / 2:
            return None
        recovery_ceiling = last.open + typical
    if (
        a.close < b.close < peak.close
        and pullback.close < min(pullback.open, peak.close)
        and last.low >= pullback.low
        and last.open < last.close <= recovery_ceiling
        and last.close > (pullback.open + pullback.close) / 2
        and (not ctx.params.get("require_headroom") or peak.high >= last.close * 1.0025)
    ):
        return Signal(
            1, "Rising closes followed by a pullback and a modest recovery", exit_mode="session"
        )
