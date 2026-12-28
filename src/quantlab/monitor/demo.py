"""Fictional, in-memory fixture for a loopback-only design preview."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal


def example():
    now = datetime.now(timezone.utc)

    def at(seconds):
        return (now - timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")

    lots = []
    for ticker, name, qty, price, bid, age in (
        ("NVDA", "Weekly · Followers alone", "12.751625", 153.72, 161.93, 10),
        ("NVDA", "Price mean reversion", "2.1435", 159.42, 161.93, 10),
        ("AAPL", "Weekly · Coordinated selection and exits", "8.5048219", 231.80, 229.18, 12),
        ("MSFT", "Weekly · Four-week adaptive", "3.6532", 421.83, 430.92, 12),
        ("SPY", "Weekend close to open", "1.890725", 598.12, 608.65, 17),
        ("AMZN", "Price mean reversion", "3.82561", 225.74, 221.28, 16),
    ):
        lots.append(
            dict(
                symbol=ticker,
                strategy=name,
                qty=qty,
                entry=price,
                bid=bid,
                quoteTime=at(age),
                pnl=float(Decimal(qty)) * (bid - price),
            )
        )
    activity = [
        dict(
            symbol=lots[i]["symbol"],
            strategy=lots[i]["strategy"],
            time=at(age),
            action=action,
            side=side,
            reason=reason,
        )
        for i, age, action, side, reason in (
            (0, 12, "held", None, "Monitoring exit conditions"),
            (3, 70, "skipped", None, "Outside the opening price band"),
            (1, 237, "filled", "buy", "Price below rolling mean"),
            (1, 265, "submitted", "buy", "Price below rolling mean"),
            (5, 800, "waiting", None, "Waiting for a valid market quote"),
            (2, 1650, "expired", "buy", "Order expired"),
        )
    ]
    return dict(
        version=1,
        demo=True,
        time=at(0),
        heartbeat=at(9),
        state="active",
        step=None,
        open=True,
        nextOpen=at(-81000),
        nextClose=at(-9900),
        lots=lots,
        activity=activity,
    )
