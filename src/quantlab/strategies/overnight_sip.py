"""Exploratory long-only signals using completed venue-specific nighttime bars."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from ..domain import Signal, instant
from ..extended import trade_date

NY = ZoneInfo("America/New_York")

DEFINITIONS = (
    (
        "sip_night_momentum",
        "23/5 · Overnight momentum",
        "overnight_sip",
        "5Min",
        {},
        "Buy a strong first half hour with sufficient printed volume and a close near the range high.",
    ),
    (
        "sip_night_reversal",
        "23/5 · Overnight reversal",
        "overnight_sip",
        "5Min",
        {},
        "Buy a rebound after an early overnight selloff with sufficient printed volume.",
    ),
)


def evaluate(strategy, ctx):
    started = instant(ctx.bar.time).astimezone(NY)
    if ctx.position:
        move = ctx.bar.close / ctx.position.entry - 1
        if move <= -0.005 or move >= 0.01:
            return Signal(0, "Overnight move threshold")
        # Retry an unfilled exit during later bars and before the next day's opening signal.
        if (
            time(3, 35) <= started.time() < time(21)
            or trade_date(instant(ctx.position.entry_time)).isoformat() != ctx.bar.session
        ):
            return Signal(0, "Scheduled overnight exit")
        return None

    midnight = datetime.fromisoformat(ctx.bar.session).replace(tzinfo=NY)
    opened = midnight - timedelta(hours=3)
    momentum = strategy == "sip_night_momentum"
    count = 6 if momentum else 9
    step = timedelta(minutes=5)
    if started != opened + (count - 1) * step:
        return None
    bars = ctx.history[-count:]
    if len(bars) != count or any(
        instant(bar.time) != opened + index * step for index, bar in enumerate(bars)
    ):
        return None
    if sum(bar.volume for bar in bars) < 500:
        return None
    first, last = bars[0].open, bars[-1].close
    low, high = min(bar.low for bar in bars), max(bar.high for bar in bars)
    if momentum and last >= first * 1.003 and last >= high - 0.25 * (high - low):
        return Signal(1, "Overnight momentum after the first 30 minutes")
    if not momentum and low <= first * 0.994 and last >= low * 1.002 and last < first:
        return Signal(1, "Overnight rebound after an opening selloff")
    return None
