"""Long-only hypotheses evaluated on completed, consecutive five-minute bars."""

from datetime import timedelta
from statistics import median

from ..domain import Signal, instant

DAY_PATTERNS = {
    "failed_breakdown": (
        "Failed breakdown",
        "Buy a high-volume recovery above the prior half-hour low.",
    ),
    "quiet_pullback": (
        "Quiet pullback",
        "Buy a rebound after a low-volume pullback in a rising market.",
    ),
    "compression_break": (
        "Compression breakout",
        "Buy a volume-backed break above a narrowing range.",
    ),
}
BAR = timedelta(minutes=5)


def setup(strategy, bars):
    prior, last = bars[:-1], bars[-1]
    volumes = [b.volume for b in prior]
    typical = median(volumes)
    if typical <= 0 or last.close <= last.open:
        return None
    if strategy == "failed_breakdown":
        floor = min(b.low for b in prior)
        if last.low < floor < last.close and last.volume >= 1.5 * typical:
            return last.low, max(b.high for b in prior)
    elif strategy == "quiet_pullback":
        peak, pullback = prior[-2:]
        if (
            peak.close > prior[0].close
            and peak.high == max(b.high for b in prior)
            and pullback.close < pullback.open
            and pullback.volume < median(volumes[:-1])
            and last.close > pullback.high
        ):
            stop = min(last.low, pullback.low)
            return stop, last.close + 1.5 * (last.close - stop)
    elif strategy == "compression_break":
        wide, tight = prior[:3], prior[3:]
        high, low = max(b.high for b in tight), min(b.low for b in tight)
        width = high - low
        if (
            0 < width <= 0.6 * (max(b.high for b in wide) - min(b.low for b in wide))
            and last.close > high
            and last.volume >= 1.5 * typical
        ):
            return low, last.close + width


def evaluate_pattern(strategy, ctx):
    if ctx.position or ctx.index < 6:
        return None
    bars = ctx.history[-7:]
    end = instant(ctx.bar.time) + BAR
    if end >= instant(ctx.bar.session_end) - timedelta(minutes=30):
        return None
    if any(
        left.session != right.session or instant(left.time) + BAR != instant(right.time)
        for left, right in zip(bars, bars[1:])
    ):
        return None
    levels = setup(strategy, bars)
    if levels:
        stop, target = levels
        if stop < ctx.bar.close < target:
            return Signal(
                1,
                DAY_PATTERNS[strategy][0],
                stop_price=stop,
                target_price=target,
                exit_mode="session",
            )
