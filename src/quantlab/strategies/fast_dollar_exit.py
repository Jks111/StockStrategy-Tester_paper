"""Opening EMA paper experiment with net-dollar exits and a short holding deadline."""

from datetime import timedelta
from decimal import Decimal as D

from .opening_ema_trailing import evaluate as evaluate

ID = "fast_dollar_exit"
HOLD = timedelta(minutes=5)
GAIN = D(".002")
LOSS = D(".0015")
SLIPPAGE = D(".0002")
FEES = D(".02")
DESCRIPTION = dict(
    id=ID,
    name="Opening EMA · fast dollar exits",
    family="quote_replay",
    timeframe="5Min",
    defaults={"ema_length": 12},
    description="Use the filled notional for a 0.20% net target and a 0.15% trailing loss budget. Exit after five minutes.",
)


def sale_value(bid, qty):
    return qty * bid * (1 - SLIPPAGE) - FEES


def affordable_entry(bid, ask, budget):
    fill = ask * (1 + SLIPPAGE)
    qty = budget / fill
    friction = budget - sale_value(bid, qty)
    return friction <= budget * LOSS / 2


def levels(fill, qty, bid):
    notional = fill * qty
    gain, loss = notional * GAIN, notional * LOSS
    proceeds_per_dollar = qty * (1 - SLIPPAGE)
    target = (notional + gain + FEES) / proceeds_per_dollar
    stop = max((notional - loss + FEES) / proceeds_per_dollar, bid - loss / proceeds_per_dollar)
    return stop, target, gain, loss
