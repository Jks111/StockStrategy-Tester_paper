# 015 · Should a large cash balance trigger extra buys?

19 December 2026 · Simulation only · USD · January 2, 2025 to December 11, 2026

**Keep the fixed budgets.** None of the 40 conditional rules improved profit in both years. Thirty earned less overall, nine made no extra purchases and one earned more. Choosing a strategy using only 2025 would have kept the fixed allocation in 2026.

## What drove the result?

| Policy | 2025 | 2026 | Net | Max DD | Day use | Overnight | Buys | Buy days | Costs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | 45.81% | 2142 | 247 | $1,015.37 |
| D 50% | $497.37 | $3,100.43 | $3,597.80 | $1,813.33 | 59.30% | 48.11% | 2216 | 266 | $1,079.21 |
| F 55% | $957.84 | $3,273.73 | $4,231.57 | $1,379.97 | 57.56% | 46.73% | 2207 | 259 | $1,050.82 |

The preselected test D at 50% means at least $5,000 unused, followed by equal additions to winners and fresh opportunities in previously missed stocks. It reduced days below $3,000 invested from 11 to seven. The trade-off was $566.48 less profit and 35.3% greater daily closing drawdown. It barely beat fixed budgets in 2026.

The strongest result after reviewing all 40 was F at 55%. Average investment rose by about $137. The strategy bought extra shares in 14 of 16 qualifying weeks. It lost all five active weeks in 2025. In 2026 five of nine weeks added profit. The week ending April 17, 2026 contributed $151.02 from APP and AMD alone. Without this week the $67.29 lead becomes an $83.73 loss. Doubling costs puts it $8.14 behind A. Its 28 additions to existing winners earned $95.25, six retries lost $9.81 and 31 rotation trades lost $18.15. These are exploratory observations after selection.

| Policy | 2025 DD | 2026 DD | Jan–Sep 2025 | Jan–Sep 2026 | Oct–Dec 11, 2026 | Extra net | Matched SPY net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | $1,339.81 | $1,023.10 | $977.96 | $3,085.91 | −$0.61 | $0.00 | $0.00 |
| D 50% | $1,813.33 | $1,014.22 | $441.33 | $3,253.21 | −$152.78 | −$524.57 | −$335.47 |
| F 55% | $1,379.97 | $1,013.48 | $856.82 | $3,283.42 | −$9.68 | $67.29 | −$119.74 |

The comparison buys SPY using each additional order's dollars, entry minute and holding dates. Matched exposure measures stock selection. Portfolio differences also include effects on later orders from the cash ledger. Passive SPY held from the first open to the last close with the same $1,300 cash set aside earned $1,898.08 with $1,695.52 drawdown in the [original replay](ALLOCATION_014.md).

## Changes in net profit against fixed budgets

| Idle | Triggered weeks | B equal | C scored | D retry | E rotation | F combined |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Unrestricted | 100 | −$614.61 | −$770.14 | −$401.65 | −$542.67 | −$452.04 |
| 40% | 51 | −$883.37 | −$926.16 | −$458.91 | −$747.12 | −$309.09 |
| 45% | 39 | −$997.13 | −$1,060.30 | −$652.96 | −$719.33 | −$283.50 |
| 50% | 24 | −$860.96 | −$858.36 | −$566.48 | −$695.00 | −$297.55 |
| 55% | 16 | −$562.38 | −$567.04 | −$368.83 | −$457.25 | $67.29 |
| 60% | 5 | −$91.66 | −$93.15 | −$182.14 | −$143.84 | −$22.22 |
| 65% | 1 | $0.00 | $0.00 | −$151.82 | −$80.47 | $0.00 |
| 75% | 1 | $0.00 | $0.00 | −$151.82 | −$80.47 | $0.00 |
| 90% | 1 | $0.00 | $0.00 | −$151.82 | −$80.47 | $0.00 |

The eight rows with thresholds are the decision grid. The unrestricted row reproduces study 014. Thresholds include equality. For example, 55% requires no more than $4,500 invested at cost after the first session of the week. A second check after session two can block further entries. A new qualifying week is required to restart. Eligibility permits extra buys, with no requirement to spend. The idle percentage uses the original $10,000 cap, including cash held aside. It excludes gains above the cap. A separate cash check protects actual reserve and spending limits.

A holds the existing budgets. B adds equally to existing weekly winners. C ranks and sizes additions by confidence. D combines B with fresh signals in previously missed weekly picks. E combines B with two-session sector rotation. F combines scoring, retries and rotation with an exposure limit based on prior SPY trend and volatility. Full rules and costs are in [014](ALLOCATION_014.md).

## When nearly everything is idle

The single qualifying week at 65%, 75% and 90% began March 10, 2025. The recorded IEX history had no bars for any requested name in the first 20 minutes. The earlier 007 cache was also empty. This is a data coverage problem. It cannot establish how often a real broker would miss the whole batch. In the main replay $900 remained invested. D bought CAG, SJM and KHC the next day. These three trades lost $132.69 after costs and later budget effects brought the portfolio difference to −$151.82. F skipped that week.

A post-test sensitivity disabled supplemental purchases when the entire primary basket had no recorded opening series. The 65%, 75% and 90% rules then made no trades beyond A. D at 50% still trailed by $435.27. F at 55% still led by $67.29. The gap check is separate from the predeclared selection procedure.

To simulate an operational miss, four separate paths each suppress a different set of 25 first-day batches at the 90% trigger. Each of the 100 weekly openings is suppressed on exactly one path. All other market data, later sessions and shared orders remain available. Each cell compares total profit to A under the same failures. These schedules are hypothetical, overlap in dates and are not four independent observations. Naturally unfilled weeks can also qualify.

| Policy | Schedule 1 | Schedule 2 | Schedule 3 | Schedule 4 | Mean Δ |
| --- | ---: | ---: | ---: | ---: | ---: |
| B | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| C | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| D | $362.92 | −$258.64 | −$124.67 | −$490.98 | −$127.84 |
| E | −$427.12 | −$49.72 | −$175.33 | −$100.33 | −$188.12 |
| F | $140.44 | −$150.83 | −$103.21 | $65.46 | −$12.04 |

B and C have no winners to add to after a complete miss. D helped on one of four schedules. E lost on all four. F was close to flat on average and varied widely by date. This evidence does not justify a standing rule to spend idle cash.

## Full threshold results

Each Δ is additional profit versus A with the same execution assumptions. Double charges 16 bp plus $0.02 per side. Slow adds a minute to opening-limit fills. Partial rejects one in five primary orders and halves another one in five on a rotating schedule. Drop best removes the largest incremental calendar week from the comparison with A.

| Policy | Filled weeks 25 / 26 | Extra buys | 2025 net | 2026 net | Total net | DD | Day use | Double Δ | Slow Δ | Partial Δ | Drop best Δ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B 40% | 22 / 20 | 118 | $93.94 | $3,186.97 | $3,280.91 | $1,890.86 | 61.72% | −$849.24 | −$477.78 | −$527.17 | −$1,092.54 |
| B 45% | 20 / 13 | 94 | $87.22 | $3,079.92 | $3,167.15 | $1,897.57 | 60.88% | −$911.64 | −$761.28 | −$312.22 | −$1,206.30 |
| B 50% | 13 / 8 | 64 | $333.13 | $2,970.19 | $3,303.32 | $1,885.26 | 59.46% | −$738.40 | −$828.87 | −$514.43 | −$1,001.24 |
| B 55% | 6 / 8 | 43 | $631.71 | $2,970.19 | $3,601.90 | $1,633.05 | 58.46% | −$607.69 | −$245.83 | −$475.44 | −$702.65 |
| B 60% | 1 / 3 | 9 | $1,107.64 | $2,964.98 | $4,072.62 | $1,339.81 | 56.79% | −$213.49 | −$319.74 | −$635.59 | −$120.32 |
| B 65% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | −$4.03 | −$238.15 | −$933.57 | $0.00 |
| B 75% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |
| B 90% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |
| C 40% | 22 / 20 | 118 | $104.96 | $3,133.16 | $3,238.12 | $1,881.55 | 61.78% | −$881.47 | −$409.63 | −$632.59 | −$1,135.33 |
| C 45% | 20 / 13 | 95 | $82.59 | $3,021.38 | $3,103.98 | $1,905.57 | 60.93% | −$938.71 | −$690.29 | −$416.58 | −$1,269.47 |
| C 50% | 13 / 8 | 63 | $340.46 | $2,965.46 | $3,305.92 | $1,874.34 | 59.48% | −$759.61 | −$719.77 | −$568.36 | −$1,009.38 |
| C 55% | 6 / 8 | 43 | $631.78 | $2,965.46 | $3,597.23 | $1,635.38 | 58.48% | −$644.47 | −$157.80 | −$537.41 | −$718.07 |
| C 60% | 1 / 3 | 9 | $1,107.64 | $2,963.49 | $4,071.13 | $1,339.81 | 56.80% | −$246.81 | −$234.64 | −$640.22 | −$121.81 |
| C 65% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | −$4.03 | −$112.62 | −$971.45 | $0.00 |
| C 75% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |
| C 90% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |
| D 40% | 25 / 21 | 143 | $341.09 | $3,364.28 | $3,705.37 | $1,792.06 | 61.59% | −$638.79 | −$118.95 | −$245.70 | −$668.08 |
| D 45% | 22 / 14 | 113 | $323.28 | $3,188.04 | $3,511.32 | $1,816.45 | 60.69% | −$465.27 | −$212.51 | $113.30 | −$862.13 |
| D 50% | 14 / 9 | 75 | $497.37 | $3,100.43 | $3,597.80 | $1,813.33 | 59.30% | −$352.33 | −$367.60 | −$176.02 | −$706.76 |
| D 55% | 7 / 8 | 49 | $672.74 | $3,122.71 | $3,795.45 | $1,668.15 | 58.21% | −$371.59 | $20.98 | $24.35 | −$509.11 |
| D 60% | 2 / 3 | 13 | $955.82 | $3,026.32 | $3,982.14 | $1,486.87 | 56.94% | −$242.13 | −$142.75 | −$132.89 | −$210.80 |
| D 65% | 1 / 0 | 3 | $927.16 | $3,085.30 | $4,012.46 | $1,486.87 | 56.37% | −$163.73 | −$304.02 | −$684.58 | −$151.82 |
| D 75% | 1 / 0 | 3 | $927.16 | $3,085.30 | $4,012.46 | $1,486.87 | 56.37% | −$159.70 | −$138.07 | −$132.69 | −$151.82 |
| D 90% | 1 / 0 | 3 | $927.16 | $3,085.30 | $4,012.46 | $1,486.87 | 56.37% | −$159.70 | −$138.07 | −$132.69 | −$151.82 |
| E 40% | 25 / 25 | 293 | $404.38 | $3,012.77 | $3,417.16 | $1,693.43 | 62.15% | −$845.08 | −$415.58 | −$679.46 | −$906.33 |
| E 45% | 22 / 17 | 223 | $368.27 | $3,076.68 | $3,444.95 | $1,712.03 | 61.00% | −$752.44 | −$596.04 | −$549.10 | −$878.54 |
| E 50% | 14 / 10 | 149 | $507.29 | $2,962.00 | $3,469.28 | $1,714.36 | 59.49% | −$661.07 | −$707.36 | −$572.55 | −$835.27 |
| E 55% | 7 / 9 | 99 | $729.05 | $2,977.98 | $3,707.03 | $1,583.21 | 58.54% | −$508.32 | −$234.06 | −$429.92 | −$597.52 |
| E 60% | 2 / 3 | 32 | $1,040.88 | $2,979.56 | $4,020.44 | $1,422.38 | 57.04% | −$253.46 | −$300.42 | −$723.43 | −$190.13 |
| E 65% | 1 / 0 | 4 | $998.50 | $3,085.30 | $4,083.81 | $1,418.64 | 56.31% | −$122.55 | −$216.42 | −$807.32 | −$80.47 |
| E 75% | 1 / 0 | 4 | $998.50 | $3,085.30 | $4,083.81 | $1,418.64 | 56.31% | −$94.43 | −$64.63 | −$73.85 | −$80.47 |
| E 90% | 1 / 0 | 4 | $998.50 | $3,085.30 | $4,083.81 | $1,418.64 | 56.31% | −$94.43 | −$64.63 | −$73.85 | −$80.47 |
| F 40% | 21 / 24 | 220 | $523.28 | $3,331.91 | $3,855.19 | $1,577.31 | 60.36% | −$547.25 | −$201.11 | −$528.95 | −$468.12 |
| F 45% | 18 / 17 | 173 | $601.82 | $3,278.97 | $3,880.78 | $1,577.31 | 59.57% | −$260.80 | −$102.33 | −$312.98 | −$442.53 |
| F 50% | 10 / 10 | 108 | $650.17 | $3,216.56 | $3,866.73 | $1,621.78 | 58.34% | −$227.77 | −$191.21 | −$250.67 | −$448.57 |
| F 55% | 5 / 9 | 65 | $957.84 | $3,273.73 | $4,231.57 | $1,379.97 | 57.56% | −$8.14 | $80.90 | $72.71 | −$83.73 |
| F 60% | 0 / 3 | 7 | $1,078.98 | $3,063.09 | $4,142.06 | $1,339.81 | 56.37% | −$103.82 | −$146.33 | $3.84 | −$22.22 |
| F 65% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | −$3.03 | −$114.05 | −$368.40 | $0.00 |
| F 75% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |
| F 90% | 0 / 0 | 0 | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | $0.00 | $0.00 | $0.00 | $0.00 |

## Protocol and limitations

- The [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) fixes the tests before scoring. A candidate must improve profit and utilization in each year, limit the increase in maximum daily closing drawdown to 10% in both years and overall, add profit under doubled costs and after dropping its strongest week, and trade extra positions in at least five weeks per year. The walk-forward check ranks qualifying thresholds on 2025 only and defaults to A if none qualify.
- All accounts start once with $10,000. Weekly strategies share $7,500, insider and mean reversion share $900, Friday overnight has $300, and the $1,000 reserve and $300 manual budget stay in cash. The extra orders can reuse at most $4,500 of weekly room. No borrowing or forced sales. Portfolio use averages morning holdings at cost as a percentage of starting capital. Overnight use measures holdings after close trades. All three highlighted paths had holdings on 487 of 488 sessions. A buy is one simulated strategy fill, so multiple books can buy one ticker.
- The model uses completed prior sessions, historical membership and archived filing signals. The last insider signal is September 9, 2026. Data through December 11 cover the last complete common week. The January–September comparison and late 2026 check are exploratory. Both years have been examined in earlier research. No independent holdout remains.
- Opening limits use a completed minute and a subsequent minute open at or below the limit. The weekly cutoff is 09:35 New York time and the insider cutoff 09:45. Fees and slippage are 8 bp plus $0.01 per side in the main replay. IEX trade bars approximate execution and cannot establish quotes, queue status, order cancellation races or actual broker fills. Historical exits and legacy order paths follow 014. Drawdown uses closing equity and can miss intraday losses.
- A next study should separate verified operational failures from absent data or stocks outside the price band. Collect prospective misses before drawing conclusions about the rare cases. Keep reserve, sizing and worker behavior unchanged.

## Reproduction

Run from the root with the archived [014 inputs](ALLOCATION_014.md#reproduction) and summary present. Both commands are offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/conditional_allocation_015.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_conditional_allocation_015.py
```

Local files under `var/experiments/ql-cycle-015/` include the 254 portfolio paths in `summary.csv` with six reporting periods per path, `screen.csv`, the eligibility ledger in `decisions.csv`, daily balances and trades for the main and outage paths, and `manifest.json`. All 24 common 014 controls are checked against the prior summary across all periods. The IEX SHA-256 digest is `5c942c1f805c606dc676e7c9c02d56b48495e31644aa81c82380317c174a0823`. The 015 summary digest is `3ed93bab4ef92548e46824aec0e719ee35a6b4c3e3b336bc9585b3c63e5fb34e`.
