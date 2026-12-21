# 026 · Which broker fits a $10,000 portfolio?

**Keep the paper worker on Alpaca. Investigate cheaper consolidated data before changing brokers.** Across both years, Alpaca led the paper-style portfolio on profit and average capital use. Tradier Pro had the smallest closing drawdown. In the experimental portfolio Tradier led on profit and drawdown under standalone data prices, while Alpaca deployed the most money. No alternative met the predeclared requirement to improve both profit and use over Alpaca in both years with drawdown within 10%.

These are 180 simulations on the same recorded bid/ask quotes across 488 US sessions. Each portfolio’s highest-profit standard account in 2025 also led in 2026 through December 11. The second year has been examined repeatedly. Both years are exploratory. Results compare retail tariff and order constraints, not observed executions at the four brokers.

## Paper-style portfolio

| Account | 2025 | 2026 | Net | Use | Drawdown | Overnight | Buys | Buy days | Active days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Alpaca | $631.51 | $1,221.84 | $1,853.35 | 39.61% | $1,404.89 | 32.44% | 1,476 | 245 | 487 |
| Trading 212 USD | $257.83 | $1,146.69 | $1,404.52 | 38.06% | $1,396.45 | 31.16% | 1,438 | 249 | 487 |
| Tradier | $428.53 | $796.69 | $1,225.22 | 28.27% | $1,059.91 | 22.90% | 1,014 | 149 | 486 |
| IBKR | $155.56 | $685.09 | $840.65 | 28.27% | $1,126.73 | 22.90% | 1,014 | 149 | 486 |
| Trading 212 EUR | −$366.87 | $582.31 | $215.45 | 38.04% | $1,537.40 | 31.15% | 1,438 | 249 | 487 |

| Account | Commission and venue | Regulatory and reporting | Plans and data | Transfers and FX | 8 bp buffer | Total costs |
|---|---:|---:|---:|---:|---:|---:|
| Alpaca | $0.00 | $23.28 | $0.00 | $80.00 | $673.09 | $776.37 |
| Trading 212 USD | $0.00 | $22.46 | $0.00 | $32.14 | $649.14 | $703.74 |
| Tradier | $0.00 | $35.67 | $240.00 | $103.90 | $451.17 | $830.74 |
| IBKR | $744.72 | $15.42 | $0.00 | $4.00 | $451.17 | $1,215.32 |
| Trading 212 EUR | $0.00 | $22.46 | $0.00 | $1,229.30 | $648.85 | $1,900.61 |

Alpaca made $628.13 more than Tradier but had $344.98 more drawdown. Removing the week ending May 8, 2026 from their paired daily profit changes reverses the lead to a $20.71 shortfall. Whole-share accounts skipped 479 requests below one share and could not buy the $100 Friday positions. The smaller drawdowns came with materially less exposure. Combining scheduled orders raised Tradier to $1,653.10 and 30.95% use with $1,131.94 drawdown. On Alpaca this change added only $2.90.

## Experimental weekly, insider and earnings portfolio

| Account | 2025 | 2026 | Net | Use | Drawdown | Overnight | Buys | Buy days | Active days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tradier | $1,405.78 | $1,916.52 | $3,322.30 | 33.77% | $635.76 | 25.23% | 979 | 268 | 484 |
| IBKR | $1,083.42 | $1,762.33 | $2,845.76 | 33.77% | $672.75 | 25.23% | 979 | 268 | 484 |
| Alpaca | $488.60 | $1,415.25 | $1,903.85 | 42.62% | $963.17 | 32.65% | 1,346 | 337 | 487 |
| Trading 212 USD | $354.31 | $1,453.76 | $1,808.07 | 42.07% | $940.39 | 32.19% | 1,338 | 339 | 487 |
| Trading 212 EUR | −$564.54 | $655.60 | $91.07 | 41.96% | $1,141.63 | 32.12% | 1,332 | 337 | 487 |

| Account | Commission and venue | Regulatory and reporting | Plans and data | Transfers and FX | 8 bp buffer | Total costs |
|---|---:|---:|---:|---:|---:|---:|
| Tradier | $0.00 | $36.45 | $240.00 | $110.21 | $693.78 | $1,080.44 |
| IBKR | $734.29 | $16.92 | $108.00 | $4.00 | $693.78 | $1,556.99 |
| Alpaca | $0.00 | $23.38 | $2,376.00 | $80.00 | $880.94 | $3,360.32 |
| Trading 212 USD | $0.00 | $23.10 | $2,376.00 | $32.74 | $873.82 | $3,305.66 |
| Trading 212 EUR | $0.00 | $23.01 | $2,376.00 | $1,642.97 | $869.58 | $4,911.56 |

Tradier and IBKR bought the same 7,576 whole shares across 979 purchases. Their $476.54 net difference is explained by costs. Compared to Alpaca, Tradier earned $1,418.45 more but kept about $885 more idle on an average morning. The $99 monthly data charge dominates the ranking. With consolidated quotes already available at zero incremental cost, Alpaca reached $4,282.80, 42.63% use and $765.17 drawdown. Trading 212 USD also rose to $4,180.84 in this scenario. Confirm access, price and licensing before assuming this saving. The EUR account had $1,642.97 of conversion costs on trades alone.

### What happens when multiple strategies share an order?

Tradier’s pooled experimental portfolio earned $1,500.23 in 2025 and $2,291.49 in 2026. **Combined net was $3,791.72, utilization 36.18%, overnight exposure 27.18% and drawdown $647.62.** There were 796 buys over 267 buy days and 484 active sessions. Compared with separate Tradier tickets that added $469.42, raised utilization 2.41 percentage points and increased drawdown 1.9%. Profit stayed higher with stricter quotes, double the buffer, five seconds of latency and ten seconds later. However, the week ending May 8 accounted for $435.52 of the gain. Pooling allowed a two-share MU purchase that earned $353.71. Without that week only $33.90 remained. Keep the idea under observation.

Alpaca with an existing data subscription beat pooled Tradier by $491.08. That leaves roughly $20.46 per month for a replacement feed before the advantage disappears, holding trades fixed. This is an approximate break-even calculation. Different coverage or timing could change the signals. Do not select a broker on this difference alone.

## Robustness checks

The comparison includes 13 original scenarios. After inspecting the first replay, five additional diagnostics isolate raw price returns and stress pooled execution. Rows represent separate assumptions. The offset shifts order observation by ten seconds, the latency test changes transmission from one to five seconds, and the missed-week case omits every fourth weekly entry. The shared-data case removes only incremental feed charges. Tradier’s $10 monthly plan stays in place. All figures below are pre-tax net dollars after modeled costs.

## Paper-style net across scenarios

| Scenario | Alpaca | IBKR | Tradier | Trading 212 EUR | Trading 212 USD |
|---|---:|---:|---:|---:|---:|
| Standard | $1,853.35 | $840.65 | $1,225.22 | $215.45 | $1,404.52 |
| 5 s latency | $1,567.93 | $597.90 | $979.02 | $55.77 | $1,236.20 |
| Stricter depth | $1,752.07 | $778.88 | $1,163.63 | −$159.74 | $1,022.50 |
| Double buffer | $1,185.81 | $389.48 | $775.40 | −$429.20 | $761.13 |
| Pooled orders | $1,856.25 | $1,394.78 | $1,653.10 | $214.07 | $1,404.81 |
| SPY permitted | $1,875.55 | $840.65 | $1,225.22 | $188.24 | $1,421.80 |
| SIP weekly asks | −$628.19 | $321.72 | $1,110.99 | −$3,289.99 | −$1,094.78 |
| No incremental data cost | $1,853.35 | $840.65 | $1,225.22 | $215.45 | $1,404.52 |
| Hold sale proceeds | $1,853.35 | $840.65 | $1,225.22 | $215.45 | $1,404.52 |
| 10 s later | $1,866.46 | $830.58 | $1,221.50 | $511.31 | $1,698.80 |
| Zero extra buffer | $2,521.24 | $1,291.82 | $1,675.03 | $859.54 | $2,048.24 |
| Miss every fourth week | $1,879.63 | $474.63 | $691.26 | $686.23 | $1,608.83 |
| EUR cash revalued | $1,853.35 | $840.65 | $1,225.22 | $249.15 | $1,404.52 |
| Raw prices | $1,734.14 | $748.36 | $1,133.21 | $100.04 | $1,289.29 |
| Pooled double buffer | $1,188.70 | $899.26 | $1,159.07 | −$434.02 | $759.12 |
| Pooled 10 s later | $1,869.49 | $1,390.58 | $1,649.16 | $573.42 | $1,775.98 |
| Pooled stricter depth | $1,754.96 | $1,325.64 | $1,584.18 | −$96.05 | $1,088.79 |
| Pooled 5 s latency | $1,570.80 | $1,153.81 | $1,409.36 | $84.90 | $1,263.72 |

## Experimental net across scenarios

| Scenario | Alpaca | IBKR | Tradier | Trading 212 EUR | Trading 212 USD |
|---|---:|---:|---:|---:|---:|
| Standard | $1,903.85 | $2,845.76 | $3,322.30 | $91.07 | $1,808.07 |
| 5 s latency | $1,984.93 | $2,920.96 | $3,390.66 | $7.84 | $1,693.57 |
| Stricter depth | $1,796.90 | $2,778.64 | $3,243.92 | −$262.68 | $1,423.59 |
| Double buffer | $1,026.83 | $2,151.97 | $2,630.60 | −$727.44 | $934.58 |
| Pooled orders | $1,906.53 | $3,440.42 | $3,791.72 | $137.44 | $1,848.32 |
| SPY permitted | $1,908.59 | $2,845.76 | $3,322.30 | $49.98 | $1,813.72 |
| SIP weekly asks | $1,010.67 | $2,266.32 | $2,946.88 | −$1,461.77 | $835.47 |
| No incremental data cost | $4,282.80 | $2,953.76 | $3,322.30 | $2,564.40 | $4,180.84 |
| Hold sale proceeds | $1,906.12 | $2,845.76 | $3,322.30 | $58.06 | $1,809.97 |
| 10 s later | $1,156.47 | $2,100.95 | $2,566.04 | −$580.28 | $1,044.31 |
| Zero extra buffer | $2,787.96 | $3,539.54 | $4,014.01 | $1,052.91 | $2,680.76 |
| Miss every fourth week | $1,922.87 | $2,551.59 | $2,909.31 | $315.36 | $1,787.96 |
| EUR cash revalued | $1,903.85 | $2,845.76 | $3,322.30 | $295.55 | $1,808.07 |
| Raw prices | $1,772.86 | $2,732.79 | $3,209.68 | −$41.67 | $1,678.95 |
| Pooled double buffer | $1,029.65 | $2,710.65 | $3,064.14 | −$682.89 | $975.55 |
| Pooled 10 s later | $1,159.14 | $2,664.29 | $3,011.95 | −$575.51 | $1,054.95 |
| Pooled stricter depth | $1,799.54 | $3,372.07 | $3,713.48 | −$78.91 | $1,613.45 |
| Pooled 5 s latency | $1,987.61 | $3,490.87 | $3,836.78 | $99.08 | $1,789.41 |

## Evidence and checks

The new cache adds 641 windows covering 2,542 symbol windows and 9,809,674 SIP updates. Fourteen symbol windows were empty. Every simulated sale across all 180 portfolios matched displayed bid depth. No fallback price was needed. Both whole-share brokers exited the exact quantities acquired. The lowest modeled cash balance was $1,599.47. Skipped and expired buys remain in the comparison. The paper-style and research replays for Alpaca had 3 and 324 expirations respectively. The experimental portfolio includes patient weekly bids that often do not fill.

## What the simulation models

Both books start with $10,000 and run continuously across the year boundary. These are **counterfactual retail account configurations** at recent advertised prices on January 2, 2025 through December 11, 2026 market history. Archived broker eligibility, actual routing and fill logs are unavailable. All dates have already been studied. The paper-style book uses the [018 fixed rules](EXECUTION_018.md). The separate research book uses the [025 BD combination](PORTFOLIO_025.md) including changed weekly weights, selective pricing, and scheduled earnings with peer and insider signals. Its result cannot isolate the effect of earnings alone. Both source replays must independently reproduce their old totals before repricing.

- **Common evidence.** The same frozen plans, IEX opening prices, quote eligibility and completed minute bars drive weekly orders. Start at 09:31 New York time, poll every 20 seconds, stop before 09:35. Check fills on historical US consolidated quotes. Weekly siblings must fit the displayed size together. Use 1 second latency and require 100 ms of continuous full size. The stricter case doubles the depth requirement, requires 500 ms of liquidity and one cent through each limit. Marketable limits receive the worst qualifying ask during confirmation. A resting bid pays its limit. Check simultaneous exit size at the worst displayed qualifying bid, using adjusted daily price scales for marks and corporate actions. The spread is in the transaction prices. The separate 8 basis points per side allow for residual implementation costs. Explicit fees replace the old penny allowance.
- **Other orders.** Use the frozen 006 mean-reversion and Friday schedules, with the original stop minute reconstructed from completed bars, plus the 014 insider priorities and opportunity switches. Preserve original signal and trigger times across brokers, even where a different fill might change a live stop. Insider eligibility uses the first qualifying prior IEX minute close plus 8 bp inside the opening band in the first 15 minutes. Limit its quote replay to 60 seconds from that decision. Friday and mean purchases use market orders sized from the observed ask with 1% headroom for quantity orders. Scheduled weekly and insider exits start five minutes before close, joint failures at the next open, event exits 15 minutes before close. Match the first qualifying bid in 60 seconds. The fallback uses open or close less 0.5%. No fractional shorting, margin, after-hours or forced purchase of an unfilled slot.
- **Cash.** Protect $1,300 including the manual budget. Cap weekly plus events at $7,500, insider and mean at $900, Friday at $300 and combined ticker purchases at $2,000. Events compete for at most $3,000 across four sectors. Size the shared sleeve on its pre-weekly reserve. Weekly plans have priority for simultaneous ticker conflicts. Do not reuse a 09:31 sale during the weekly window. Block re-entry in a ticker already sold. The settled-cash stress withholds all same-session proceeds. Other runs assume unleveraged reuse after confirmed fills. This is a conservative phase-based approximation of concurrent polling. A zero-share order leaves cash in reserve. The pooling test combines identical tickers within the three scheduled weekly arms. It allows a single combined ticket above $1,000 within the $2,000 ticker limit and pre-existing individual sleeve budgets. The current worker would require a separately approved change to allow that. It excludes Joint even if the historical sales coincided, since its early decision was unknown at entry.
- **Measurement.** Use is the mean cost invested after morning trades per original $10,000. It excludes late Friday purchases. Overnight is after closing trades. Active days include carried positions and entry days. Maximum drawdown is the largest dollar decline from a prior closing peak including the starting balance. Annual net is the change in account equity. Annual peaks restart at the opening balance. Fixed fees come out of the account when incurred. Totals include one funding and one withdrawal, pre-tax. Only the currency sensitivity revalues idle EUR cash in dollars, using the previous session's ECB fix carried forward, last available December 4, 2026. Other results hold exchange rates constant to separate trading and conversion expenses from currency exposure.

## Tariffs and limits used

| Profile | Treatment |
|---|---|
| Alpaca | [Fractional notional day limits](https://docs.alpaca.markets/us/docs/fractional-trading) to nine decimal places. Standard retail routing at zero commission. [Local conversion](https://files.alpaca.markets/disclosures/library/BrokFeeSched.pdf) at 1.5% capped at $40 each way. No wire on top. Free IEX for the paper-style book. The event book needs live consolidated data at [the advertised $99 monthly rate](https://docs.alpaca.markets/us/docs/about-market-data-api). |
| Interactive Brokers | [TWS API whole shares](https://www.interactivebrokers.com/docs/tws-api/order-types/limitations). [Tiered](https://interactivebrokers.ie/en/pricing/commissions-stocks.php?region=americas) $0.0035 per share, $0.35 minimum, 1% cap, $0.0002 clearing per share, NYSE and FINRA pass-through of 0.0735% of commission together. Use a [$0.003 per-share removal assumption](https://investors.interactivebrokers.com/en/index.php?f=936) without rebates. [Manual FX](https://www.interactivebrokers.ie/en/pricing/commissions-spot-currencies.php) at 0.2 bp with a $2 minimum each way. Assume free bank transfer and [three nonprofessional Level 1 subscriptions](https://interactivebrokers.ie/en/pricing/market-data-pricing.php) at $4.50 combined per month when needed. |
| Trading 212 Invest | [Primary currency only](https://docs.trading212.com/api/section/general-information/api-limitations), [live limit orders](https://helpcentre.trading212.com/hc/en-us/articles/14584770928157-Trading-212-API-key), [one every two seconds](https://docs.trading212.com/api/orders/placelimitorder.md), no automatic duplicate retries. During the weekly window reserve that route for weekly limits. Assume four decimal quantity precision and eligible fractional names. [0.15% FX](https://helpcentre.trading212.com/hc/en-us/articles/360018909758-What-is-the-FX-fee-Invest-Stocks-ISA) on every purchase and sale with EUR primary. USD primary scenario assumes equivalent conversion cost at funding and withdrawal only. Availability to a specific Finnish account is unverified. Assume the same external Alpaca feed as above. |
| Tradier Pro | [Disclosure](https://s3.us-east-1.amazonaws.com/documents.tradierbrokerage.com/tbi/tbi_fractional_share_disclosure-02182025.pdf) restricts fractional participation to advisers and excludes limits. Use whole shares. [Pro pricing](https://tradier.com/pricing) at $10 per month with no stock commissions, $0.000054 per share reporting and processing rounded up to cents per side, $40 outgoing international wire. External conversion assumed at 0.30% each way. [Consolidated data included](https://docs.tradier.com/brokerage-api/market-data). |

Use the [2025 SEC schedule](https://www.sec.gov/rules-regulations/fee-rate-advisories/2025-2) and [2026 change](https://www.sec.gov/rules-regulations/fee-rate-advisories/2026-2) on sales by trade date. Apply $27.80 per million through May 13, 2025, zero through April 3, 2026, then $20.60. [FINRA activity fees](https://www.finra.org/sites/default/files/2024-11/sr-finra-2024-019.pdf) at $0.000166 per sold share capped at $8.30 in 2025, $0.000195 capped at $9.79 in 2026 through September, then zero following the published Q4 schedule. Round each up separately to cents. Use the posted $0.000003 per share CAT rate on both sides at Alpaca and IBKR without account-level rounding. Assume no additional CAT debit at Trading 212. Exact monthly rounding, historical venue rates and pass-through treatment can differ.

Assume access to the common free IEX signals at all brokers, a functioning authenticated session, and no existing positions. The main run blocks SPY purchases across brokers as a conservative [EEA retail ETF scenario](https://www.interactivebrokers.ie/support/faq/content/priips-regulation-1136192471). It keeps SPY as a signal. Historical fractional eligibility, individual symbol restrictions, API approval, data redistribution and non-display entitlements, order queue priority, hidden liquidity, fill improvements, partial executions, cancellation races, outages and individual FX quotes cannot be verified from consolidated quotes. No tax, idle interest, stock lending, external bank charges beyond stated assumptions, ADR custody charges, separately withheld dividends or hosting expenses. The main replay holds share quantities constant and records the difference implied by adjusted price scales as a separate return adjustment. This is a corporate-action proxy and can include small differences between sources. The raw-price stress excludes it. Verify [Alpaca individual eligibility](https://alpaca.markets/support/countries-alpaca-is-available) before treating it as available. None of these simulations certifies a live account.

## Reproduction

From the repository root with the archived 006–025 data in place, run the historical-data collector once. The broker replay then runs offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_026.py
.\.venv\Scripts\python.exe -B scripts/experiments/brokers_026.py
```

[Research plan and results](../QUANTLAB_EXPERIMENT_LOG.md) · [Quote collector](../../scripts/experiments/quotes_026.py) · [Replay](../../scripts/experiments/brokers_026.py) · [Tariffs](../../scripts/experiments/fees_026.py). The local directory `var/experiments/ql-cycle-026/` holds the cache, manifest, summaries, daily paths and the main and pooled trade and order ledgers.
