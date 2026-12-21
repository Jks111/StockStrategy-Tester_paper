"""Retail stock tariff scenarios for 026. See the report for scope and sources."""

from dataclasses import dataclass
from math import ceil, floor


def cents(x):
    return ceil(x * 100 - 1e-10) / 100


def regulatory(day, value, shares):
    rate = 27.8 if day < "2025-05-14" else 0 if day < "2026-04-04" else 20.60
    taf = min(8.30, shares * 0.000166)
    if day >= "2026-01-01":
        taf = 0 if day >= "2026-10-01" else min(9.79, shares * 0.000195)
    return cents(value * rate / 1e6), cents(taf)


@dataclass(frozen=True)
class Broker:
    name: str
    whole: bool = False
    subscription: float = 0
    exchange: float = 0
    spacing: int = 0

    def funding(self, value, withdrawal=False):
        if self.name == "Alpaca":
            return min(40, cents(0.015 * value))
        if self.name == "IBKR":
            return max(2, cents(0.00002 * value))
        if self.name == "Tradier":
            return cents(0.003 * value) + 40 * withdrawal
        # EUR primary pays per order, USD primary assumes conversion at funding only.
        return 0 if self.exchange else cents(0.0015 * value)

    def monthly(self, events, case):
        if case == "shared_data":
            return self.subscription if self.name == "Tradier" else 0
        if self.name == "IBKR":
            return 4.50 if events or case == "sip" else 0
        if self.name == "Tradier":
            return self.subscription
        return 99 if events or case == "sip" else 0

    def quantity(self, budget, price):
        scale = 1 if self.whole else 10000 if self.spacing else 10**9
        return floor(budget * scale / price + 1e-9) / scale

    def fees(self, day, value, qty, sell, bp):
        sec, taf = regulatory(day, value, qty) if sell else (0, 0)
        commission = venue = reporting = 0.0
        if self.name == "IBKR":
            commission = min(0.01 * value, max(0.35, qty * 0.0035))
            # Model removal on every order. Exact route, clearing and rebates unknown.
            venue = 0.0032 * qty + commission * (0.000175 + 0.00056)
        if self.name == "Tradier":
            reporting = cents(0.000054 * qty)
        elif not self.spacing:
            reporting = 0.000003 * qty
        return dict(
            sec=sec,
            taf=taf,
            commission=commission,
            venue=venue,
            reporting=reporting,
            fx=cents(value * self.exchange),
            friction=value * bp,
        )


BROKERS = (
    Broker("Alpaca"),
    Broker("IBKR", whole=True),
    Broker("Trading212-EUR", exchange=0.0015, spacing=2),
    Broker("Trading212-USD", spacing=2),
    Broker("Tradier", whole=True, subscription=10),
)
