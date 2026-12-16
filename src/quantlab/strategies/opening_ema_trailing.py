"""Opening EMA entry with a fixed-dollar trail and target anchored to the fill."""

from ..domain import Signal
from ..features import atr
from .opening_ema import evaluate as opening_signal

ID = "opening_ema_trailing"
ATR_ID = "opening_ema_atr_trailing"
TRAILING_STRATEGIES = (ID, ATR_ID)
MAX_SPREAD_DIVISOR = 10


def spread_fits_trail(bid, ask, distance):
    """Keep the displayed entry spread within one tenth of the per-share stop distance."""
    return 0 < bid <= ask and (ask - bid) * MAX_SPREAD_DIVISOR <= distance


def exit_levels(entry, peak, distance=None):
    if distance is None:
        distance = entry * 2 / 100
    return max(entry, peak) - distance, entry + distance * 5 / 2


def evaluate(ctx):
    if ctx.position:
        return None
    signal = opening_signal(ctx)
    if signal and signal.side == 1:
        return Signal(1, signal.reason, exit_mode="session")


def evaluate_atr(ctx):
    signal = evaluate(ctx)
    if signal:
        volatility = atr(ctx.history)
        if volatility and volatility > 0:
            return Signal(1, signal.reason, stop_distance=2 * volatility, exit_mode="session")
