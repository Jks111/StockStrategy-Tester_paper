"""Daily, long-only range trades using boundaries frozen before the signal bar."""

from math import log10

from ..domain import Signal


def mobius(rows):
    """Return the number of the last ten 10-bar CHOP readings above 61.8."""
    if len(rows) < 20:
        return None
    rows = rows[-20:]
    hits = 0
    for i in range(10):
        window = rows[i + 1 : i + 11]
        width = max(b.high for b in window) - min(b.low for b in window)
        path = sum(
            max(b.high, prev.close) - min(b.low, prev.close) for prev, b in zip(rows[i:], window)
        )
        hits += bool(width > 0 and path > 0 and log10(path / width) > 0.618)
    return hits


def visits_both_edges(prior, low, high):
    """Each half of the lookback must reach both outer quarters of the range."""
    width = high - low
    middle = len(prior) // 2
    for half in (prior[:middle], prior[middle:]):
        if (
            min(b.low for b in half) > low + 0.25 * width
            or max(b.high for b in half) < high - 0.25 * width
        ):
            return False
    return True


def range_levels(history):
    rows = history[-21:]
    if len(rows) < 21:
        return None
    prior, today = rows[:-1], rows[-1]
    low, high = min(b.low for b in prior), max(b.high for b in prior)
    width = high - low
    if low <= 0 or not 0.03 <= width / low <= 0.15 or not low <= today.close <= high:
        return None
    if sum(b.close * b.volume for b in prior) / 20 < 10_000_000:
        return None
    path = sum(abs(b.close - a.close) for a, b in zip(prior, prior[1:]))
    if path == 0 or abs(prior[-1].close - prior[0].close) > 0.25 * path:
        return None
    if not visits_both_edges(prior, low, high):
        return None
    return low, high


def evaluate(ctx):
    if ctx.position:
        return None
    levels = range_levels(ctx.history)
    if levels is None:
        return None
    low, high = levels
    width = high - low
    if ctx.params.get("require_mobius") and mobius(ctx.history) != 10:
        return None
    if ctx.bar.close <= low + 0.25 * width:
        return Signal(
            1,
            "Closed in lower quarter of repeated 20-session range",
            target_price=low + 0.80 * width,
            stop_price=low - 0.10 * width,
            max_bars=int(ctx.params["hold_bars"]),
        )
    return None
