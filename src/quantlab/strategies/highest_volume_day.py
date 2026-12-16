"""First regular-session breakout of a qualified premarket high."""

from datetime import timedelta

from ..domain import Signal, instant

HVD_COSTS = {"spread_bps": 40, "slippage_bps": 20, "commission": 0.01}


def evaluate(ctx):
    setup = ctx.params["_hvd"].get(ctx.bar.session)
    if ctx.position or not setup or ctx.bar.close <= setup["high"]:
        return None
    if ctx.params["require_box"] and not setup["box"]:
        return None
    if instant(ctx.decision_time) >= instant(ctx.bar.session_end) - timedelta(minutes=5):
        return None
    last = ctx.history[-2] if ctx.index else None
    if last and last.session == ctx.bar.session:
        if last.close > setup["high"] or instant(last.time) + timedelta(minutes=5) != instant(
            ctx.bar.time
        ):
            return None
    elif ctx.bar.open > setup["high"]:
        return None
    target = setup["high"] + setup["width"] if ctx.params["target_rule"] == "measured" else None
    return Signal(
        1,
        "Five-minute close above qualified premarket high",
        stop_price=setup["stop"],
        target_price=target,
        exit_mode="session",
    )
