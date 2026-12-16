"""Long breakout from an hour of repeated support and resistance."""

from datetime import timedelta
from statistics import median

from ..domain import Signal, instant


def evaluate(ctx):
    params = ctx.params
    current = ctx.history[-1]
    if ctx.position:
        params.pop("_breakout_setup", None)
        return None
    setup = params.pop("_breakout_setup", None)
    if setup:
        ceiling, width, previous, remaining, session = setup
        if (current.session == session and instant(current.time) - previous == timedelta(minutes=5)
                and current.close > ceiling and current.high < ceiling + width
                and instant(current.time) + timedelta(minutes=10) < instant(current.session_end)):
            if current.low <= ceiling:
                return entry_signal(ceiling, width, params, "Retest held old range high")
            if remaining > 1:
                params["_breakout_setup"] = (ceiling, width, instant(current.time), remaining - 1, session)
                return None
    bars = ctx.history[-13:]
    if len(bars) != 13:
        return None
    prior, trigger = bars[:-1], bars[-1]
    stamp = instant(trigger.time)
    if (prior[0].session != trigger.session
        or stamp - instant(prior[0].time) != timedelta(hours=1)
        or stamp + timedelta(minutes=10) >= instant(trigger.session_end)):
        return None
    floor = min(b.low for b in prior)
    ceiling = max(b.high for b in prior)
    width = ceiling - floor
    if not 0.004 <= width / floor <= 0.04:
        return None
    for half in (prior[:6], prior[6:]):
        if min(b.low for b in half) > floor + .25 * width or max(b.high for b in half) < ceiling - .25 * width:
            return None
    if trigger.close <= ceiling or trigger.volume < 1.5 * median(b.volume for b in prior):
        return None
    if params.get("require_retest"):
        if trigger.high < ceiling + width:
            params["_breakout_setup"] = (ceiling, width, stamp, 6, trigger.session)
        return None
    return entry_signal(ceiling, width, params, "Volume breakout above repeated hourly range")


def entry_signal(ceiling, width, params, reason):
    return Signal(1, reason,
                  stop_price=ceiling - params.get("stop_range_fraction", .25) * width, target_price=ceiling + width,
                  exit_mode="session")
