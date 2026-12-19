# 018 · Historical quote replay for weekly baskets and Quiet Continuation

19 December 2026 · Simulation only · $10,000 per portfolio · January 2, 2025 through December 11, 2026

**Keep the existing weekly rules.** A 20-second wait and a bid 0.20% below the last completed minute close improved both years in hindsight. It also left over 80% of starting capital idle on average. No candidate met the predeclared selection rules. The 2025 selection therefore carried the baseline into 2026. All dates had been examined in earlier research.

## What changed when we checked actual offers?

The old minute-bar portfolio in [017](QUIET_017.md) earned $4,164.28 after costs with 1,763 weekly buys. The replay using historical bid/ask quotes and a 20-second polling schedule earned **$2,184.03** with 1,215 weekly buys. Both are simulations. The change includes signal availability, timing, pricing and associated cash constraints. The difference cannot be attributed to slippage alone.

The audit below asks two questions about the old buy records. Would a submitted limit have encountered an adequate consolidated offer before expiry? Was the signal also eligible on the appropriate feed at the prior model's decision time? The replay then runs independently from all planned entries, allowing later polls even if the first signal fails.

| Old entry proxy | Earlier buys | Supported by ask and size | Also eligible at decision |
| --- | ---: | ---: | ---: |
| Weekly opening band | 1,763 | 1,738 | 722 |
| Quiet 10 bp, minute open | 126 | 109 | 100 |
| Quiet 10 bp, through minute low | 189 | 156 | 142 |
| Quiet 10 bp, delayed low | 168 | 142 | 116 |

For weekly buys, the last column fell from 449 of 878 in 2025 to 273 of 885 in 2026. Many stocks had a seller within the limit but lacked an eligible IEX quote when the bar model indicated a buy. Quiet's minute-open fills had sufficient offers for 32 of 42 and 77 of 84 respectively.

Across 2,392 weekly strategy slots on 100 scheduled dates, the current replay had 434 missing opening references or price mappings, 740 without an eligible signal, two blocked by pending buys, one rejected for budget and 1,215 fills. Each slot is a strategy allocation. Multiple slots can share a stock. Missing inputs count as skipped opportunities. They do not prove a live order would be rejected.

## Net portfolio results

All rows include the other portfolio strategies. Dollar figures include modeled fees and implementation costs. Drawdown uses daily closing equity. Day use measures capital invested at cost after morning trading as a percentage of starting cash. Active days include holdings and trades, out of 488 sessions. Buy counts in the last two columns cover the tested strategies only.

| Change | 2025 | 2026 | Net | Max drawdown | Day use | Overnight | Active | Weekly | Quiet |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current weekly, no Quiet | $736.15 | $1,447.89 | $2,184.03 | $1,379.05 | 40.34% | 33.17% | 487 | 1,215 | 0 |
| Weekly 10 bp immediately | $1,168.80 | $531.11 | $1,699.91 | $535.17 | 20.45% | 17.27% | 476 | 533 | 0 |
| Weekly dynamic immediately | $904.18 | $832.11 | $1,736.30 | $443.48 | 17.11% | 14.62% | 473 | 421 | 0 |
| Weekly 20 bp after 20s | $1,297.62 | $1,515.41 | $2,813.03 | $572.66 | 18.59% | 15.80% | 473 | 472 | 0 |
| Add Quiet at opening cap | $561.67 | $1,353.00 | $1,914.67 | $1,534.71 | 51.57% | 38.78% | 487 | 1,214 | 387 |
| Add Quiet at 10 bp | $548.84 | $1,952.62 | $2,501.46 | $1,451.02 | 46.20% | 36.10% | 487 | 1,215 | 203 |
| Add Quiet at 15 bp | $614.06 | $1,932.52 | $2,546.58 | $1,487.06 | 45.19% | 35.59% | 487 | 1,215 | 168 |
| Add Quiet at dynamic bid | $566.50 | $1,825.69 | $2,392.19 | $1,455.67 | 44.26% | 35.13% | 487 | 1,215 | 135 |
| Both at 15 bp immediately | $1,166.14 | $1,123.45 | $2,289.60 | $656.26 | 25.34% | 19.56% | 478 | 519 | 176 |

The current portfolio entered 1,594 positions on 247 days across all strategies. Weekly 20 bp after 20 seconds entered 851 on 236 days. Quiet 15 bp entered 1,762 on 351 days, including 168 Quiet trades on 128 dates. Its $362.54 pooled gain versus leaving spare cash idle includes a **$122.09 loss of profit in 2025**. No Quiet or combined bid beat the current portfolio in both years. Unrounded values determine totals and differences.

## Why weekly results moved

- **Price and selection.** On 470 matching weekly positions with identical ticker, strategy, entry date, exit date and amount, the 20 bp delayed rule earned $2,406.40 versus $1,871.22. It skipped 745 positions worth a net loss of $77.22 and added two earning $16.60. Its $629 gain is mostly better prices on common trades. The primary 10 bp rule also improved common trades by $421.10 but skipped $905.23 in net winners.
- **Timing.** Immediate weekly discounts of 5, 10, 15, 20, 25 and 30 bp held to cutoff earned $1,677, $1,700, $1,781, $1,948, $1,634 and $1,787 respectively. The 20 bp bid held to cutoff earned $2,813 when delayed 20 seconds and $1,950 when delayed 60 seconds. Keeping the 20-second wait but expiring after 20 or 60 seconds reduced net to $1,958 or $2,159. Strong dependence on one polling interval weakens the case.
- **Idle capital.** The 20 bp delayed case had 315 expired orders and 380 eligible slots blocked by earlier pending buys. It invested less than $3,000 on 418 days versus 107 currently. Even the most active weekly discount used only 23.99% on average. Just three weekly variants beat both years, all waiting 20 seconds and holding to cutoff. The 30 bp and dynamic bids earned $2,687.72 and $2,683.21, with 2026 gains under $10 each.
- **One basket at a time.** Changing only one weekly strategy to the primary 10 bp policy can affect later polls across all baskets. Only Mix increased pooled net, by $169.53. Its 2026 result trailed by $87.86. None improved both years.

| Basket changed | 2025 portfolio | 2026 portfolio | Net | Drawdown | Day use |
| --- | ---: | ---: | ---: | ---: | ---: |
| Adaptive | $815.32 | $659.78 | $1,475.10 | $912.28 | 28.30% |
| Mix | $993.54 | $1,360.03 | $2,353.56 | $1,040.59 | 31.68% |
| Followers | $854.43 | $780.47 | $1,634.89 | $959.80 | 30.53% |
| Joint | $691.33 | $963.02 | $1,654.35 | $1,071.00 | 31.29% |

## Robustness and decision

| Two-year net by assumption | Current | Weekly 10 bp | Weekly 20 bp after 20s | Add Quiet 15 bp |
| --- | ---: | ---: | ---: | ---: |
| Main | $2,184.03 | $1,699.91 | $2,813.03 | $2,546.58 |
| Double implementation costs | $1,454.25 | $1,321.43 | $2,465.05 | $1,620.45 |
| Five-second latency | $1,842.30 | $1,717.01 | $2,712.52 | $2,207.10 |
| Stricter price, time and depth | $2,125.92 | $1,775.17 | $2,775.15 | $2,156.06 |
| Allow later polls during pending buys | $2,196.24 | $2,407.42 | $2,842.52 | $2,558.18 |
| Consolidated weekly signal, IEX bars | $2,536.29 | $1,429.34 | $1,467.77 | $2,785.63 |
| Consolidated weekly signal and bars | $1,482.73 | $1,470.07 | $1,486.62 | $1,587.27 |

The last three rows are post-hoc diagnostics. Allowing later polls improved the primary bid markedly. With the delayed 20 bp rule it raised fills from 472 to 706 and drawdown from $573 to $744, adding just $29.49. Switching only the weekly eligibility quote to the consolidated feed increased baseline fills to 1,823 and use to 58.05%. Baseline 2025 profit fell to $272.44, 2026 rose to $2,263.85 and pooled drawdown rose to $1,535.21. Changing the opening bars as well lost $1,002.81 in 2025. Feed choice affects which positions are selected.

The delayed 20 bp rule trailed by $122.74 in January–September 2026. Its full 2026 advantage of $67.53 became a $357.43 shortfall after removing the week of May 11. The two-year advantage after removing that week was $204.04. A four-week circular block bootstrap of paired weekly differences (5,000 draws, seed 18018) gave a 95% interval of −$1,535 to +$2,710 versus current. Quiet 15 bp gave −$54 to +$1,416 versus opening-cap Quiet. Both include zero even before accounting for the search. The local intervals file also reports a one-sided family-adjusted lower bound.

The [pre-score plan](../QUANTLAB_EXPERIMENT_LOG.md) required higher net, drawdown within 10%, at least 90% of comparator use and at least 20 entry days per year, with positive advantages after doubling costs and after removing the best incremental week. Quiet and combined entries must also beat leaving cash idle. No candidate qualified on 2025 alone or passed the full screen. The chronological 2026 result is therefore the original $1,447.89. This is exploratory data. The insider signal archive ends September 9, 2026, so late results have different portfolio coverage.

**Next study.** Freeze the 20 bp delayed bid. Compare it to a short first attempt followed by the original capped order on remaining capital, with independent per-symbol reservations and the same five-minute cutoff. Use new dates and recorded polling times before reconsidering deployment. The best current evidence favors preserving the entry opportunity while testing price improvement.

## Method and reproduction

- 139 designs comprise two controls, 63 weekly changes, 63 Quiet changes, seven simultaneous changes and four individual basket checks. Both standard and double costs cover all designs. Additional stresses cover the controls, primary and dynamic bids, and family leaders. Within each grid, cross 5–30 bp in 5 bp steps and a dynamic discount with waits of 0, 20 or 60 seconds and expiries of 20 seconds, 60 seconds or cutoff. The dynamic discount is 5% of trailing 20-session daily volatility plus half the quoted relative spread, clipped to 5–30 bp.
- Weekly polling starts at 09:31 New York time and ends before 09:35. Quiet runs from 09:46 until before 09:50. Every 20 seconds, check a two-sided, uncrossed quote with ask within 1% of the opening price. Weekly uses IEX quotes younger than 60 seconds. Quiet uses consolidated quotes younger than five seconds. The current limit is 101% of the open. Lower bids use the prior completed minute close, rounded down to cents after discount, subject to that cap. Only the first eligible order is attempted. Pending weekly orders defer later polls, allowing simultaneous submissions in the same batch.
- Check every attempted purchase against a consolidated displayed ask at or below limit with sufficient size for the intended amount, including same-stock weekly allocations. Allow one second of latency and require 100 ms of continuous availability. An immediately marketable order pays the highest qualifying ask during confirmation. A resting order pays its limit. The strict check requires twice the size, 500 ms and a cent of price improvement. Quote availability cannot establish queue position, actual routing or partial fills. See [Alpaca paper execution](https://docs.alpaca.markets/us/docs/paper-trading) and [quote fields and size units](https://docs.alpaca.markets/us/reference/stocksnapshotsingle).
- Use raw consolidated opening bars to map execution prices to the existing daily series. Reserve 8 bp plus $0.01 per side in addition to quote prices with [014](ALLOCATION_014.md) accounting and cash caps. Exits and trades outside the tested buys retain their earlier price models. Drawdowns omit intraday swings.
- Historical input totals were 3,264,202 weekly IEX, 4,091,678 weekly consolidated and 3,622,451 Quiet consolidated updates across 461 files plus 100 weekly consolidated opening snapshots. Of 1,408 weekly stock-dates, IEX had quotes on 1,191 and consolidated data on 1,397. All 1,512 Quiet stock-dates had quotes. Inputs from 014, 016 and 017 must already exist locally. The first two commands only download missing historical data using local Alpaca credentials. The last runs offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_018.py --fetch
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_018.py --opens
.\.venv\Scripts\python.exe -B scripts/experiments/execution_018.py
```

Open `var/experiments/ql-cycle-018/report.html` for all comparisons with base and doubled costs. The same directory contains the full summary, order decisions, trades, daily equity, prior-fill audit, coverage, screening results, intervals and SHA-256 manifest. The quote and opening data digest is `dcdcea803960a1f2549423450a8b7bae124cd8e2e78acc4db668ee651f867834`. Two replays matched on all eight CSV digests. The summary SHA-256 is `6e46a077aefc3310a09748352e58808c7604b766c71b7d61c140e21ea30a7239`.
