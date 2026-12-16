"""Repeated support and resistance in a rolling hour of regular-session bars."""

from datetime import timedelta

from ..domain import Signal, instant
from .sideways_range import visits_both_edges


def evaluate(ctx):
    if ctx.position:
        return None
    bounce = ctx.params.get("confirm_bounce", False)
    count = 14 if bounce else 13
    bars = ctx.history[-count:]
    if len(bars) != count:
        return None
    current = bars[-1]
    stamp = instant(current.time)
    if stamp - instant(bars[0].time) != timedelta(minutes=5 * (count - 1)) or stamp + timedelta(
        minutes=10
    ) >= instant(current.session_end):
        return None
    prior = bars[:12]
    low, high = min(b.low for b in prior), max(b.high for b in prior)
    width = high - low
    boundary = low + .25 * width
    if not 0.004 <= width / low <= 0.04 or not low <= bars[12].close <= boundary:
        return None
    if bounce and not boundary < current.close < low + .80 * width:
        return None
    if not visits_both_edges(prior, low, high):
        return None
    return Signal(
        1,
        "Confirmed rebound above lower quarter" if bounce else "Lower quarter of repeated intraday range",
        stop_price=low - 0.10 * width,
        target_price=low + 0.80 * width,
        exit_mode="session",
    )


def ratchet(position, close, move_target=True):
    """Advance both working prices for the next bar on a new closing high."""
    gain = close - position.peak
    if gain > 0:
        position.stop += 0.75 * gain
        if move_target:
            position.target += 0.50 * gain
        position.peak = close
