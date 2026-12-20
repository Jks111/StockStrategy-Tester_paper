# 022 · Agreement, idle capital and weekly entry pricing

**Keep the paper portfolio unchanged.** Of 40 simulated portfolios, only the three-vote priority rule with current pricing improved both profit and use within the 10% drawdown allowance in each year. Its 2026 use increased by just $3.06 on an average day, and removing its best incremental week turned the $48.17 gain into a $17.68 shortfall. No alternative passed the full test.

The largest after-cost profit was $3,990.99 with selective pricing, graduated weights and transfers. This reduced drawdown while leaving about $770 more idle on an average morning than the current rules. On the existing selective pricing benchmark alone, the same allocation changes added $1,107.08 and raised use from 29.82% to 32.64%. They improved that entry policy on both measures.

## Allocation results

Each strategy keeps its existing budget. Weights apply within a basket before any order. When all stocks in a basket have the same weight, the allocation is unchanged. The two tables use original opening allocations, without an automatic split of missing opens. Dollar figures include modeled costs. Drawdown is measured at daily closes. Use is the mean cost of holdings after morning trading divided by $10,000.

### Current entry pricing

| Allocation | 2025 net | 2026 net | Total | Use | Drawdown |
|---|---:|---:|---:|---:|---:|
| Current equal slots | $736.15 | $1,447.89 | $2,184.03 | 40.34% | $1,379.05 |
| Graduated from 021 | $834.64 | $1,611.28 | $2,445.92 | 40.45% | $1,381.43 |
| A · Priority for three or more | $896.50 | $1,496.06 | $2,392.56 | 40.60% | $1,375.77 |
| B · Cut singles 25% | $740.65 | $1,581.77 | $2,322.42 | 40.19% | $1,381.80 |
| B · Cut singles 50% | $754.77 | $1,757.48 | $2,512.25 | 40.01% | $1,379.94 |
| B · Cut singles 75% | $777.92 | $1,928.25 | $2,706.18 | 39.56% | $1,375.82 |
| C · Distinct baskets | $817.84 | $1,611.19 | $2,429.03 | 40.43% | $1,378.91 |
| D · Dynamic transfers | $1,320.42 | $1,572.65 | $2,893.07 | 44.56% | $1,331.13 |
| Graduated + D | $1,362.61 | $1,733.23 | $3,095.83 | 44.18% | $1,317.54 |
| A + B + C + D | $995.03 | $2,338.81 | $3,333.85 | 39.22% | $1,264.17 |

### Selective pricing with independent reservations

| Allocation | 2025 net | 2026 net | Total | Use | Drawdown |
|---|---:|---:|---:|---:|---:|
| Equal slots | $1,124.83 | $1,759.09 | $2,883.91 | 29.82% | $936.27 |
| Graduated from 021 | $1,254.80 | $1,920.42 | $3,175.22 | 29.82% | $963.62 |
| A · Priority for three or more | $1,322.38 | $1,799.10 | $3,121.48 | 29.95% | $959.55 |
| B · Cut singles 25% | $1,140.57 | $1,899.06 | $3,039.63 | 29.65% | $958.37 |
| B · Cut singles 50% | $1,163.08 | $2,084.07 | $3,247.15 | 29.46% | $987.55 |
| B · Cut singles 75% | $1,197.08 | $2,266.83 | $3,463.90 | 29.06% | $1,014.66 |
| C · Distinct baskets | $1,235.92 | $1,920.71 | $3,156.63 | 29.81% | $958.51 |
| D · Dynamic transfers | $1,769.76 | $1,934.29 | $3,704.06 | 33.06% | $945.02 |
| Graduated + D | $1,817.37 | $2,173.62 | $3,990.99 | 32.64% | $957.16 |
| A + B + C + D | $1,415.17 | $2,516.86 | $3,932.03 | 28.82% | $945.02 |

**Missing opening bars.** We also repeated every row after reallocating missing opening budgets across remaining names at the first observation. The strongest selective result with this extra step was graduated + D, earning $1,613.21 and $2,310.64, or $3,923.85 combined. Use rose to 36.30% and drawdown to $1,142.17. Equal selective slots with the same step earned $3,010.33 at 34.46% use and $1,136.09 drawdown. With current pricing the highest use was 50.12% for D plus the opening split, but its drawdown reached $1,791.22 and its $190.84 incremental profit vanished without the strongest week. The interactive report contains every row and stress.

## Why the higher-use strategy failed

The highest qualifying profit in 2025 came from current prices with graduated weights and D. This portfolio raised capital use from 42.24% to 46.68% in 2025 and from 38.34% to 41.54% in 2026. Its worst 2025 drawdown fell from $1,379.05 to $1,317.54. The 2026 drawdown rose from $895.58 to $1,177.44, up 31.5%, between June 2 and September 14. The pooled figure hides that deterioration.

The replay concentrated purchases. The original upper observed stock allocation was $1,250. Graduated weights and transfers exceeded that amount on 111 of 675 purchased stock-weeks and reached $2,000. Of $60,702.65 shifted across 100 weeks, $56,540.77 filled. These amounts are cumulative reallocations and include money other purchases could have used later. PLTR, HPE and MU contributed $449 of the $912 advantage. WDC reduced it by $128. The two-sided 95% resampled gain interval was −$6 to +$1,820.

| Portfolio | Purchases | Buy days | Active days | Overnight use | Total costs |
|---|---:|---:|---:|---:|---:|
| Current | 1,594 | 247 | 487 | 33.17% | $731.35 |
| Priority 3+ | 1,594 | 247 | 487 | 33.37% | $735.94 |
| Current pricing, graduated + D | 1,563 | 247 | 487 | 36.20% | $793.12 |
| Selective pricing, graduated + D | 1,221 | 245 | 482 | 27.02% | $592.11 |

## Robustness

Incremental net versus the matching stressed current portfolio, in dollars. The SIP test changes the eligibility ask, keeping the opening reference and execution model fixed.

| Allocation | Base | Double costs | Five-second delay | Stricter depth | Later poll | SIP asks |
|---|---:|---:|---:|---:|---:|---:|
| Priority 3+ | +209 | +204 | +254 | +194 | +159 | +187 |
| Current pricing, graduated + D | +912 | +852 | +973 | +865 | +875 | +613 |
| Selective pricing, graduated + D | +1,807 | +1,942 | +1,333 | +1,898 | +1,527 | −83 |
| Selective pricing, all four | +1,748 | +1,951 | +1,228 | +1,833 | +1,691 | −84 |

The selective graduated transfer result led in 63 weeks and trailed in 36. Its two-sided 95% gain interval was +$750 to +$2,960. The one-sided lower bound after adjusting for all 39 alternatives was +$322. That evidence is specific to the IEX signal setup. With consolidated asks this sizing still beat selective equal slots by $353, but the selective entry policy lost its lead over current pricing. The aggressive all-four combination produced the highest 2026 net without the missing-open split, but used only 27.16% of the account that year.

## Design and reproduction

- A gives 1.5× weight to three or four selections. B multiplies single picks by 0.75, 0.50 or 0.25. C counts each identical set of tickers only once, then adds 25% per additional distinct vote. Graduated weights use every basket. The combined test multiplies A, B at 0.50, and C with distinct counts throughout.
- D reallocates at each poll before new submissions. Eligible names with at least three votes can gain half their initial target. Only unsent, lower-vote stocks without a usable opening bar, fresh ask or qualifying opening band can fund them. Donors retain the reduced budget if they become eligible. The simulation reserves each submitted amount until fill or cutoff. No reuse of pending funds, hindsight about missed fills, supplementary order or extended window.
- The [019 pricing rules](RETRIES_019.md) use the current 101% cap or immediate momentum entries plus discounted orders after 09:31:20 at 0.20% below the prior completed minute. Both use a 1% opening band, IEX signals and polls every 20 seconds before 09:35. Selective orders can proceed independently. Consolidated bid/ask history must show enough displayed shares for the aggregate stock order for 100 ms after one second of latency. Exits use the original modeled open or close. Historical quotes cannot establish broker fills.
- Each path uses a shared $10,000 account with $7,500 weekly, $900 shared by insider and mean reversion strategies, $300 for Friday trades, $300 held for manual use and $1,000 reserve. Costs are eight basis points and $0.01 each way. Earlier simulations supply nonweekly signals. Archived insider signals end in September 2026. Quiet Continuation is excluded.
- Run `.\.venv\Scripts\python.exe -B scripts/experiments/coordination_022.py` from the checkout with the same local inputs as [021](AGREEMENT_021.md). The [script](../../scripts/experiments/coordination_022.py) writes the interactive report, orders, transfers, trades, daily equity, summary, selection screen and fingerprints to `var/experiments/ql-cycle-022/`. The screening rule was frozen in the [log](../QUANTLAB_EXPERIMENT_LOG.md). Four-week blocks were resampled 5,000 times. All dates from January 2, 2025 through December 11, 2026 have been examined in earlier studies.

**Next decision.** Test a limit on the combined dollars transferred to each ticker when several strategies agree. Compare the price rules on fresh signals and keep the original controls. No activation or sizing changes in the app.
