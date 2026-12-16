"""Historical equal-sleeve sizing for saved replays of the former paper portfolio."""

from decimal import ROUND_DOWN
from decimal import Decimal as D

from .strategies import OPTIONAL_DAY_STRATEGIES

BASE_ENTRY_FRACTION = D(".2")
CENT = D(".01")


def entry_sizing(
    strategy, sleeve, cash, used, equity, ticker_exposure, pool, *, ask=None, distance=0
):
    base = sleeve * BASE_ENTRY_FRACTION
    uplift = D(".10") if strategy.startswith("overnight") else D(".25")
    ticker_room = max(D(0), equity * D(".10") - ticker_exposure - base)
    cap = base + min(pool, base * uplift, ticker_room)
    sleeve_remaining = max(D(0), sleeve - used)
    risk_cap = sleeve * D(".01") * ask / D(str(distance)) if distance > 0 else None
    constraints = [cap, sleeve_remaining, cash]
    if risk_cap is not None:
        constraints.append(risk_cap)
    return {
        "base": base,
        "sleeve": sleeve,
        "cap": cap,
        "remaining": sleeve_remaining,
        "cash": cash,
        "risk_cap": risk_cap,
        "budget": max(D(0), min(constraints)).quantize(CENT, rounding=ROUND_DOWN),
    }


def released_budget(active, sleeve, used, minutes, remaining, weekday):
    """Share half the unused capital of strategies whose session entry window has passed."""
    expired = {"overnight_weekend"} if weekday != 4 else set()
    if minutes >= 5:
        expired.update(("mean_reversion", "profit_target"))
    if minutes >= 10:
        expired.add("opening_ema")
    if remaining <= 30:
        expired.update(OPTIONAL_DAY_STRATEGIES)
    if remaining <= 0.5:
        expired.update(("overnight", "overnight_weekend"))
    donors = sorted(set(active) & expired)
    pool = sum(max(D(0), sleeve - used[s]) for s in donors) / D(2)
    return donors, pool
