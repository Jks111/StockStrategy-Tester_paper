"""Replay the Paper Worker's fast opening trade over a saved stock snapshot."""

from datetime import timedelta
from decimal import Decimal

from .calendars import sessions
from .data.quote_replay import historical_updates, sample_updates, simulate
from .domain import Context, instant
from .strategies import fast_dollar_exit


def replay(symbol, bars, start, end, feed, risk):
    equity = Decimal(str(risk["capital"]))
    initial = equity
    position_fraction = Decimal(str(risk["position_fraction"]))
    expected = sessions("XNYS", start, end)
    opening_bars = {instant(bar.time): index for index, bar in enumerate(bars)}
    details = []
    for day, (opens, closes) in expected.items():
        index = opening_bars.get(opens)
        if index is None or index < 14:
            raise ValueError(f"{symbol} {day}: opening candle or EMA warmup unavailable")
        context = Context(bars, index, [], fast_dollar_exit.DESCRIPTION["defaults"])
        if not fast_dollar_exit.evaluate(context):
            continue
        decision = opens + timedelta(minutes=5)
        stop_at = min(closes, opens + timedelta(minutes=12))
        order = {}
        ticks = list(sample_updates(historical_updates(symbol, feed, decision, stop_at), decision, stop_at))
        if not any(tick.usable() and tick.observed <= decision + timedelta(minutes=1) for tick in ticks):
            raise ValueError(f"{symbol} {day}: fresh opening bid/ask quotes unavailable")
        reason, net = simulate(
            ticks, decision, closes, Decimal(0), True, fast=True, details=order,
            notional=equity * position_fraction,
        )
        if reason == "unresolved exit":
            raise ValueError(f"{symbol} {day}: quote replay could not resolve the exit")
        details.append({"session": day, "outcome": reason, "net_pnl": float(net) if net is not None else None})
        if net is not None:
            equity += net
    return {
        "status": "complete", "net_pnl": round(float(equity - initial), 2),
        "trades": sum(row["net_pnl"] is not None for row in details),
        "quote_sessions": details,
        "assumptions": ["Historical bid/ask quotes sampled every 20 seconds. Entries use the cost filter, "
                        "modeled slippage and fees, and a five-minute hold limit."],
    }
