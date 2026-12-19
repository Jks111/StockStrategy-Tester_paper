# 016 · Can independent midweek trades put idle cash to work?

19 December 2026 · Simulation only · USD · January 2, 2025 through December 11, 2026

**Keep the fixed portfolio.** Quiet continuation was the only variant to improve overall profit. It added $191.00 and put another $835 to work on an average day. It trailed the existing portfolio in 2025 and increased 2026 drawdown by 14.8%, above the 10% limit. No rule qualified using 2025 alone, so the walk-forward choice for 2026 was fixed budgets. These are exploratory results.

## Whole portfolio after costs

| Policy | 2025 | 2026 | Net | Max DD | Day use | Overnight | Buys | Active days | Costs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | 45.81% | 2142 | 487 | $1,015.37 |
| gap | $862.18 | $2,648.64 | $3,510.82 | $1,401.90 | 66.94% | 51.18% | 2621 | 487 | $1,444.08 |
| rebound | $1,044.20 | $2,953.10 | $3,997.30 | $1,320.86 | 66.13% | 50.77% | 2554 | 487 | $1,411.38 |
| recovery | $758.33 | $3,377.43 | $4,135.76 | $1,407.17 | 60.71% | 48.07% | 2319 | 487 | $1,195.46 |
| quiet | $1,013.95 | $3,341.33 | $4,355.28 | $1,451.17 | 64.54% | 49.98% | 2481 | 487 | $1,348.52 |
| blend | $865.56 | $3,267.25 | $4,132.81 | $1,406.78 | 65.36% | 50.39% | 2519 | 487 | $1,381.00 |

| Policy | 2025 DD | 2026 DD | Jan–Sep 2025 | Jan–Sep 2026 | Oct–Dec 11, 2026 | New buys | New entry days | Stocks | Extra net | Matched SPY net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | $1,339.81 | $1,023.10 | $977.96 | $3,085.91 | −$0.61 | 0 | 0 | 0 | $0.00 | $0.00 |
| gap | $1,401.90 | $1,158.16 | $1,050.14 | $2,911.63 | −$262.99 | 479 | 224 | 274 | −$653.46 | −$538.94 |
| rebound | $1,320.86 | $1,123.87 | $1,069.08 | $2,825.00 | $128.10 | 412 | 216 | 237 | −$166.97 | −$453.56 |
| recovery | $1,407.17 | $967.03 | $857.59 | $3,292.61 | $84.82 | 177 | 124 | 147 | −$27.39 | −$230.99 |
| quiet | $1,451.17 | $1,174.29 | $1,063.77 | $3,038.11 | $303.22 | 339 | 187 | 184 | $200.07 | −$288.10 |
| blend | $1,406.78 | $1,103.46 | $1,095.30 | $3,081.60 | $185.65 | 377 | 204 | 217 | −$30.31 | −$316.35 |

All runs cover 488 sessions. The fixed budget and all variants had holdings on 487 days. Passive SPY with the same $1,300 cash set aside earned $1,898.08 with a $1,695.52 drawdown in the [original benchmark](ALLOCATION_014.md). The last two columns measure only the new orders and a same-dollar, same-time SPY control. Additional trades change subsequent available cash, so portfolio changes can differ from their direct profit.

## Findings

- **Recovery**, the primary hypothesis, lost $28.52 versus fixed budgets across both years. It added $292.13 in 2026 while reducing that year's drawdown. It gave up $320.65 in 2025. The volume requirement improved the two-year result relative to the simpler Rebound rule but reduced the number of opportunities.
- **Quiet continuation** used a positive overnight gap, further relative gains during the day and subdued turnover. It filled 339 of 512 planned buys across 184 stocks on 187 dates. Those trades earned $200.07 after $333.22 in modeled costs. WDC alone contributed $136.99. The remaining trades together were profitable. The portfolio gained $191.00 after accounting for later budget effects. Its new trades won 49.6% of the time.
- The timing of the gains matters. Quiet trailed by $65.03 in 2025, and trailed by $47.80 through September 2026 measured from that year's start. It gained $303.83 relative to fixed budgets from October through December 11, when no new insider signals were available. Over the complete sample the best incremental week accounted for $111.18. A four-week block resampling interval for the total difference spans approximately −$725 to +$1,068. Its weekly incremental profit had a 0.21 correlation with the fixed portfolio.
- **Blend** filled more orders than Quiet but trailed fixed budgets by $31.47. Gap alone had the highest average utilization and the largest loss relative to fixed allocations. Keeping the daytime recovery test and dropping the volume condition lowered drawdown slightly for the full sample, at a cost of $166.97 in profit.

## Execution and concentration tests

Each cell is the incremental net versus the same fixed portfolio under that scenario. Double charges 16 bp and $0.02 per side. Later waits until 09:49 for new orders only and keeps the 09:50 cutoff. Partial rejects one in five original weekly orders and halves another one in five on a rotating basis. Missed suppresses every fourth weekly opening. The final column removes the largest incremental calendar week from the comparison.

| Policy | Base | Double costs | Later | Partial | Missed | Best week removed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| gap | −$653.46 | −$1,112.41 | −$583.54 | −$579.94 | −$476.44 | −$811.17 |
| rebound | −$166.97 | −$505.04 | $31.59 | $67.19 | −$81.11 | −$329.30 |
| recovery | −$28.52 | −$252.94 | −$116.87 | $2.45 | $72.23 | −$118.03 |
| quiet | $191.00 | −$82.66 | $148.74 | $161.43 | $255.98 | $79.82 |
| blend | −$31.47 | −$349.77 | −$98.73 | $69.37 | $9.81 | −$140.49 |

## Did the strategy help when most capital was idle?

There were 82 eligible midweek dates when the original account held less than $5,000 after morning trading. On those dates Quiet increased average investment from $4,162 to $5,714. The 104 Quiet trades initiated on those dates lost $98.82, versus a $214.39 loss for matched SPY orders. All five groups lost money on the subset. This attribution includes positions carried from previous dates in the investment measure.

A separate **post-test replay** allowed new purchases only when the simulated account itself had less than $5,000 invested before sizing the batch. Each account then followed its own holdings path. This comparison was added after examining results and does not change the original test criteria.

| Rule | 2025 change | 2026 change | Net change | Max DD | Day use | New buys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Gap | −$377.52 | $40.79 | −$336.73 | $1,312.81 | 59.98% | 128 |
| Rebound | −$172.41 | −$95.71 | −$268.12 | $1,263.73 | 60.07% | 129 |
| Recovery | −$265.13 | $140.24 | −$124.89 | $1,330.94 | 57.54% | 44 |
| Quiet | −$246.37 | $108.17 | −$138.20 | $1,443.49 | 58.95% | 91 |
| Blend | −$235.03 | $219.41 | −$15.62 | $1,344.37 | 59.51% | 109 |

None of the restricted variants increased pooled profit. If revisiting Quiet, freeze the rule and collect fresh simulated fills with real spreads and a complete insider signal history. Verify whether gains extend beyond late 2026 before considering paper use.

## How orders were chosen

Signals use 21 complete sessions through the previous close. The stock must belong to the historical S&P 500 universe throughout the window and trade a median of at least $100 million per day during the first 20 sessions. Sector assignments come from the archived pre-year snapshots. Subtract the sector median from both the overnight return and the return from open to close. Compare the latest dollar volume to its own 20-session median. The research builds on the separation of [overnight and daytime returns](https://personal.lse.ac.uk/polk/research/TugOfWar.pdf) and evidence on [volume around unusually large stock moves](https://ea.ekof.bg.ac.rs/index.php/economicannals/article/view/279). The thresholds and combinations are independent hypotheses.

| Rule | Prior-session requirements | Order of preference |
| --- | --- | --- |
| Fixed | Portfolio from [014](ALLOCATION_014.md) without extra trades | Original signals only |
| Gap | Overnight loss of 1% to 8% relative to sector | Largest drop |
| Rebound | Gap and daytime recovery of at least half the relative loss | Most percentage points recovered, capped at original drop |
| Recovery | Rebound with at least 1.5 times normal dollar volume | Recovered points times log of one plus the volume ratio |
| Quiet | Overnight gain of 1% to 8% relative to sector, positive relative daytime return, volume at most 1.2 times normal | Largest sum of relative returns |
| Blend | Interleave the Recovery and Quiet lists | Alternate from Recovery first, continue if one list runs out |

Each list has at most 12 names before blending. Exclude all weekly picks, even when their orders missed, plus AAPL, AMZN, SPY and duplicate share classes. Skip current holdings, tickers sold at the open and pending replacements. The other strategies affect the available money and overlap checks only. They provide no stock ranking for this strategy.

On sessions two through the penultimate session of an eligible week, select up to four positions across distinct sectors, counting open independent holdings. Divide free weekly money equally among the selected stocks. Limit a purchase to $750, independent holdings to $3,000, and aggregate sector exposure at entry to $2,500 at cost. Require at least $150 per purchase. Unfilled allocations stay in cash. The $7,500 weekly budget includes the new positions. The $900 shared pool, $300 Friday allocation, $300 manual allocation and $1,000 reserve remain protected. There is one cash ledger starting with $10,000 per test.

After the weekly and insider deadlines, test the prior completed minute close plus slippage against a ±1% opening band. The first possible submission is 09:46 New York time. A subsequent minute opening print plus slippage must fit the 101% buy limit before 09:50. Use consolidated historical SIP prints for the independent trades. Scale the minute price by the ratio of adjusted daily open to raw opening price. Exit at the following session's adjusted close less costs. Each side costs 8 basis points for spread and slippage plus $0.01. The original portfolio retains its [014 execution model](ALLOCATION_014.md), including the five-minute weekly cutoff and IEX opening prices. Minute prints cannot reconstruct actual quotes, broker availability, queue placement or auction fills. This study assumes fresh consolidated minute data would be available when needed. The SIP cache has 5,979 of 5,980 requested symbol sessions across 282 dates. CTRA on May 7, 2026 had no series. Missing reference bars or prices cause a skipped order. The paper worker was untouched.

## Reading the evidence

Portfolio net includes all modeled costs and cash effects on future purchases. Drawdown uses daily closing equity including carried positions. An annual period begins at the previous closing equity. Intraday losses could be larger. Daytime utilization measures average cost of holdings following morning trades divided by the original $10,000. Overnight use measures the same after close trades. An active day includes positions carried into the open. Each filled strategy purchase counts separately, including books trading the same ticker.

The [pre-score plan](../QUANTLAB_EXPERIMENT_LOG.md) names Recovery as the primary hypothesis. Each rule needs higher net and utilization in both years with no more than 10% greater drawdown annually and overall, at least 20 additional entry dates per year, and a pooled improvement when costs double and when omitting the best incremental week. Additional trades must beat equal dollars of SPY entered in the same minutes and exited on the same dates. A separate walk-forward test ranks passing rules on 2025 alone, carrying the highest-net choice into 2026 or staying with fixed allocations if none qualify.

The 2025 and 2026 samples have been used in prior research. The price history ends December 11 and the archived insider signals stop September 9, 2026. October onward checks performance without new insider signals. No untouched evaluation period remains. Paired circular four-week resampling uses 5,000 draws and seed 16016. Intervals describe historical variability, with no adjustment for multiple comparisons.

## Reproduction

Use the [014 research inputs](ALLOCATION_014.md#reproduction), archived 014 summary and the cycle 016 SIP cache. Only the optional first command fills missing historical data using the Alpaca market data endpoint. The evaluation and tests run offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/independent_016.py --fetch
.\.venv\Scripts\python.exe -B scripts/experiments/independent_016.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_independent_016.py
```

Local evidence in `var/experiments/ql-cycle-016/` includes the candidate lists with signal dates, intended orders, fills, balances, summary, diagnostics, selection screen and a SHA-256 manifest. The SIP digest is `9b875e8ec7c51e551d17ad71551fa3ee79436cac82b5b6ef42305d7b3a34a909`. The summary digest is `5a0242d08d6fbd1ada0564fcee086581924b0f42a43ca98b22e7ee54980bc8d7`.
