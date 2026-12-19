# 019 · Can weekly retries and Quiet Continuation put idle cash to work?

Simulation only · January 2, 2025 through December 11, 2026 · USD · 488 sessions

**Keep the current portfolio.** Selective weekly entries with Quiet earned $1,067.82 more and cut maximum closing drawdown by $313.38, but used 35.02% of the account versus 40.34% today. Reassigning budgets with missing opening prices brought use to 39.42% and profit to $3,435.72. This later diagnostic is worth validating on fresh observations. No design improved both profit and use in each year within the drawdown limit.

## What was tested

All paths use one $10,000 account with the same weekly baskets, insider, mean reversion and Friday trades. All totals include modeled costs. Portfolio activity counts days with a position or a trade. Utilization is the average cost of positions after morning trades divided by initial capital. Overnight measures holdings after the close. Maximum drawdown is the largest drop from a previous daily equity high. Intraday drawdowns can be larger.

The original buy rule accepts a fresh IEX ask within 1% of the IEX open, capping purchases at 101% of the open. Poll every 20 seconds from 09:31 New York time until before 09:35. The patient control starts 20 seconds later, bidding 0.20% below the most recently completed minute close and keeping the opening cap. The starting bid anchor stays fixed through all replacements.

| Study | Entry logic |
| --- | --- |
| A · Two attempts | Try patient for 60 seconds, then the original cap. Pending purchases defer new symbols between polls. |
| B · Independent | Patient bids can remain outstanding while new stocks enter. Each stock gets one reservation covering all its basket slots. |
| C · Rising bids | Independent bids at 0.30%, 0.20%, 0.10% and 0.05% discounts, stepping every 40 seconds. |
| D · Selective | Buy at the cap when the first minute closed above the open and the current ask is at least that close. Otherwise use B. |
| E · Recycle cash | Add Quiet Continuation at a 0.15% discount to B with available capital. |
| F · Combined | D's immediate entry condition, otherwise C's rising bids followed by the cap after 160 seconds. Add Quiet. |

The additional comparisons isolate the effects of individual features. Q means adding Quiet. AB removes global blocking from A. All retry times are relative to the stock's first order, subject to the 09:35 cutoff.

## Results at planned sizing

| Design | 2025 net | 2026 net | Total | Drawdown | Use | Overnight | Active days | Weekly buys | Quiet buys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | $736.15 | $1,447.89 | $2,184.03 | $1,379.05 | 40.34% | 33.17% | 487 | 1,215 | 0 |
| Patient | $1,297.62 | $1,515.41 | $2,813.03 | $572.66 | 18.59% | 15.80% | 473 | 472 | 0 |
| A | $930.69 | $975.81 | $1,906.50 | $1,014.38 | 32.01% | 26.50% | 487 | 936 | 0 |
| B | $1,138.52 | $1,704.00 | $2,842.52 | $743.62 | 25.51% | 21.33% | 477 | 706 | 0 |
| C | $1,059.89 | $1,507.36 | $2,567.24 | $725.06 | 24.92% | 20.86% | 483 | 689 | 0 |
| D | $1,124.83 | $1,759.09 | $2,883.91 | $936.27 | 29.82% | 24.78% | 482 | 855 | 0 |
| E | $1,053.32 | $2,178.51 | $3,231.83 | $879.15 | 30.75% | 23.95% | 482 | 706 | 175 |
| F | $748.32 | $2,190.50 | $2,938.82 | $1,257.98 | 39.21% | 30.74% | 487 | 997 | 175 |
| AB | $704.06 | $1,179.62 | $1,883.68 | $1,138.75 | 34.19% | 28.25% | 487 | 1,005 | 0 |
| ABQ | $614.07 | $1,643.89 | $2,257.96 | $1,270.44 | 39.29% | 30.80% | 487 | 1,005 | 174 |
| CQ | $1,020.81 | $1,981.87 | $3,002.68 | $860.58 | 30.17% | 23.48% | 485 | 689 | 175 |
| DQ | $1,027.23 | $2,224.63 | $3,251.86 | $1,065.67 | 35.02% | 27.38% | 484 | 855 | 175 |
| F without Quiet | $853.07 | $1,716.44 | $2,569.51 | $1,136.52 | 34.10% | 28.19% | 487 | 997 | 0 |
| Current + Quiet | $614.06 | $1,932.52 | $2,546.58 | $1,487.06 | 45.19% | 35.59% | 487 | 1,215 | 168 |

- **Independent orders** recovered 234 weekly allocations compared with patient, earning $29.49 more and increasing drawdown by $170.96. In A, 439 allocations filled on the second attempt. Removing the global pause raised that to 480 in AB, but AB earned $958.84 less than B. More late fills gave up the benefit of waiting.
- **Selective entries** made the biggest difference to the usefulness of Quiet. D alone improved net by $291 or more in both years. DQ improved by $291.08 and $776.74. The additional Quiet trades themselves lost $97.60 in 2025 and earned $465.54 in 2026. All four weekly arms earned more in DQ than current over the full sample. Adaptive gained about $101, Mix $299, Followers $110 and Joint $190. DQ made 1,409 portfolio purchases on 353 days versus 1,594 on 247 days currently.
- **E** earned just $20.02 less than DQ with $186.52 less drawdown. It made 1,260 purchases on 351 days. E had 240 sessions below 30% utilization, DQ had 175 and current had 107.
- **F** came within 1.13 percentage points of current utilization. Its 2025 lead of $12.17 disappeared when dropping the strongest incremental week. Under stricter quote checks it also trailed current by $27.55 over both years.
- **Current + Quiet** increased use by 4.85 percentage points and profit by $362.54, with 7.8% higher drawdown. Its 2025 result trailed current by $122.09. All differences use unrounded results.

## Additional sizing diagnostic

After scoring the original designs, I froze one follow-up rule for all 14. It reallocates the budget associated with missing first-minute opening bars pro rata over stocks with an open in the same basket. An entirely missing basket keeps its cash. The same slot, stock, portfolio and quote-depth caps still apply. The rule has no access to which orders later fill. The original replay had 434 missing opening references or mappings among 2,392 weekly slots.

| Resized variant | 2025 | 2026 | Net | Drawdown | Use |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current entries | $391.92 | $1,496.59 | $1,888.52 | $1,866.55 | 47.14% |
| DQ | $1,056.47 | $2,379.25 | $3,435.72 | $1,281.52 | 39.42% |
| E | $1,016.65 | $2,378.78 | $3,395.43 | $1,093.36 | 34.52% |
| F | $537.15 | $2,342.10 | $2,879.25 | $1,662.47 | 44.66% |
| Current + Quiet | $364.16 | $1,972.58 | $2,336.74 | $1,853.60 | 51.58% |

Resized DQ gained $1,251.69 versus the original current portfolio and $1,547.20 versus resized current. It used 40.73% versus 42.24% in 2025 and 38.05% versus 38.34% in 2026. There were 1,400 buys on 349 dates, with holdings or trades on 484 days and 30.97% overnight exposure. Compared with original DQ, it earned about $184 more for $216 more drawdown. Resized F deployed more capital than current, but drawdown rose 20.6% and 2025 net dropped $199.00.

## Robustness

| Two-year net | Current | E | DQ | F | Resized DQ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main | $2,184 | $3,232 | $3,252 | $2,939 | $3,436 |
| Doubled costs | $1,454 | $2,550 | $2,494 | $2,108 | $2,604 |
| Five-second latency | $1,842 | $2,775 | $2,623 | $2,328 | $2,648 |
| Stricter fill | $2,126 | $2,892 | $2,999 | $2,098 | $3,041 |
| Poll ten seconds later | $2,177 | $3,363 | $3,022 | $2,632 | $3,043 |
| Consolidated ask determines eligibility | $2,547 | $2,088 | $2,542 | $2,898 | $2,450 |

Changing only the weekly eligibility feed leaves the opening bars unchanged. This nearly erases DQ's advantage and reverses the resized DQ advantage. Each scenario uses its own current comparator. Removing the single best incremental week leaves E ahead $630.29, DQ $715.80 and resized DQ $899.67 over both years. Paired circular four-week resampling of weekly profit differences gives 95% intervals of −$901 to +$2,799 for E, −$210 to +$2,376 for DQ and −$70 to +$2,628 for resized DQ. These all include zero even before allowing for selection. The interval files also report a simultaneous one-sided lower bound per search family (5,000 draws, seed 19019).

The [frozen plan](../QUANTLAB_EXPERIMENT_LOG.md) required increased net and average use and at most 10% more closing drawdown annually and pooled, plus pooled gains under double costs and after dropping the best week. No 2025 candidate qualified using the same checks in that year alone. The chronological decision was to retain current in 2026 for $1,447.89. The second sizing grid was post-hoc and excluded from selection. All dates had been inspected before. Archived insider signals end September 9, 2026. DQ was already ahead $441.32 in January–September 2026.

**Next decision.** Preserve DQ and E as research candidates. Collect fresh entry decisions and cancellation timings in an offline comparison before any new sizing search. Requiring investment without a qualifying stock performed poorly here.

## Execution and reproducibility

Use [018 historical bid/ask data](EXECUTION_018.md) and its unchanged daily exit and other strategy models. IEX quotes must be under 60 seconds old. Quiet uses consolidated signals under five seconds old from 09:46 until before 09:50. It uses up to four positions at $750 each within remaining capacity. Weekly and Quiet entries require sufficient consolidated displayed size at or below limit for at least 100 ms after one second of modeled latency. Strict fills require a cent of price improvement, twice the size and 500 ms. Pending weekly dollars and fees are reserved until cutoff or fill, including across replacements. An expired phase is assumed confirmed canceled at its boundary. Repricing requires a new eligible poll and another submission delay. The model omits partial fills and uncertain cancellation acknowledgments. Historical quotes cannot prove queue position or a broker execution. See [Alpaca order states](https://docs.alpaca.markets/us/docs/orders-at-alpaca) and [paper trading assumptions](https://docs.alpaca.markets/us/docs/paper-trading).

The main model adds 8 bp plus $0.01 per side. Account-wide caps include $1,300 cash, $7,500 weekly plus supplements, $1,000 per allocation and $2,000 per ticker. The temporary reservation account applies those constraints before sending simulated bids. Stock-level attempts and strategy-level buy counts differ when baskets overlap. The original 018 control reproduced to within $0.000001 over all six periods.

With the frozen local inputs from 018, run from the project root.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/retries_019.py
```

Open `var/experiments/ql-cycle-019/report.html` for all 14 designs, 2 sizing rules, 6 scenarios and 6 periods. The main folder and its `recycled` subfolder contain separate summaries, order records, attempt ledgers, equity, trades, intervals, prior comparisons and SHA-256 manifests. The main folder contains the original selection screen. All 28 standard-cost paths reconcile trades and equity. Two runs reproduced the main CSV digests. The [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) records the data and summary fingerprints.
