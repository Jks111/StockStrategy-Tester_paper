# Verification record

This file describes software validation, not financial evidence. All exercised strategy results use fabricated starter data.

## Automated checks

The suite passed all **145 tests**. The integration sweep completed **22 sample-compatible strategies and 200 parameter variants** in an isolated synthetic workspace. Highest Volume Day uses separate automated fixtures for consolidated premarket volume and dated market-cap data. Ruff lint and JavaScript syntax checks also passed.

- Unit and local HTTP tests cover next-open execution, gap-through-stop pricing, adverse stop/target ordering, delayed trailing stops, flat-price costs, net cash targets, short collateral/equity accounting, portfolio position limits, drawdown entry halts, terminal liquidation and retained replay positions.
- Insider checks cover filing-time rather than transaction-price entry, missing availability, future events, amendments, preclose cutoff, unknown CSV codes, XML transaction codes and read-only legacy database import.
- Data/experiment checks cover dataset provenance hashes, finite prices, duplicates, exchange-calendar/pagination normalization, heldout dates, single final evaluation, grid prevalidation, maximum batch size, separate walk-forward windows and deterministic revealed prefixes.
- CAPM regression is checked against an artificial series with known beta 2 and zero intercept.
- Local HTTP checks cover missing mutation tokens, cross-origin rejection, Host checks against DNS rebinding, blocked static traversal, no live order route and CSV exports.
- Regression tests cover simultaneous holdout initialization and final reservation, replay dates for the selected symbols, and session-based chart ranges that preserve both endpoints when sampled.
- `scripts/verify_sample.py` exercises sample-compatible strategies and 200 regression parameter variants. A normal invocation records runs in SQLite and saves `var/verification.json`.

## Browser verification

The local dashboard was checked in the Codex in-app browser using an isolated synthetic workspace. Checks covered daily and intraday chart ranges, rapid range and dataset changes, backtest submission and results, navigation with browser Back, and retrying a failed replay step. Charts, Strategies, Stock backtest, Worker and Settings were checked at a 390 px viewport for horizontal page overflow. An earlier validation imported eight snapshots from the original InsiderData database in read-only mode. Their snapshot dates remain separate from transaction and publication dates.

## Alpaca Paper connection and Worker

The configured credentials successfully read the paper account balance through QuantLab's Worker endpoint. The paper market clock, positions, open orders and an IEX SPY quote also returned HTTP 200. Other provider entitlements and historical downloads use mocked fixtures.

An isolated browser fixture exercised a failed balance read and retry, automatic Worker reconnection after HTTP 503, a buying-power rejection, an order timeout followed by a confirmed fill without resubmission, and stopping monitoring. Automated tests also cover authentication failure, malformed acknowledgments and duplicate client-order IDs.

An authorized one-share Alpaca Paper order went through the Worker's exact-quantity path and produced one submission and one recorded fill. Two fresh Worker processes verified the persisted fill and the matching broker position. Regression tests cover concurrent fill reconciliation, an unconfirmed submission across restart and suppression of stale or pre-fill quotes in open P/L. Synthetic profitability is not evidence of an edge. Accurate intraday and overnight financial validation still requires appropriate quotes, execution/auction assumptions, corporate actions, historical membership, delivery timestamps and unseen future observations.

## Provider references

- [Alpaca historical stock bars](https://docs.alpaca.markets/us/reference/stockbars)
- [SEC EDGAR API documentation](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [Trading 212 authentication and environments](https://docs.trading212.com/api/section/authentication)
- [Trading 212 demo account summary](https://docs.trading212.com/api/accounts/getaccountsummary)

These references informed the read-only adapters. Broker/API terms need a fresh review before adding any execution component.
