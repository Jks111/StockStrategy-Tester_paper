# 030 · What did it cost to put half the account to work?

**Retain the capped 029 D research benchmark.** All 16 combinations with the reserve basket reached the 50–60% morning target in both years. None improved profit or met the drawdown limit. The other 15 changes and combinations reached at most 45.29% pooled use. No 2025 variant qualified to advance, so the 2026 comparisons are descriptive. No orders, worker changes or account changes.

## Main findings

- **Confirmation alone (D) was the only change to improve net profit in both years.** Median net increased from $1,878.97 to $1,941.02 and median closing drawdown fell from $1,008.14 to $997.97. Morning use edged up from 41.61% to 41.72%, about $11 more on average. D won all 20 matched fixed starts and all ten daily random schedules in each year. Across all fixed schedules just 20 distinct stock-dates received a larger filled allocation than the corresponding original trade. The typical schedule increased 14 or 15 fills. Only scheduled earnings orders had room to grow.
- **The size of the edge remains uncertain.** D's median paired gain of $59.83 remained $30.85 after removing the strongest incremental week from each path. Slower, stricter and doubled-cost runs favored D by $44.76, $52.02 and $40.88. The adjusted lower bound was −$60.20. Fixed-start dispersion fell from $214.57 to $197.22, while daily random dispersion rose from $143.90 to $157.13. Retest D on future observations before considering any paper change.
- **Confirmation plus the reserve (DE) earned the most within the target band.** It invested 56.58% after morning trading and 55.45% averaged over trading hours, but made just $870.55 and had 41.6% more drawdown than the benchmark. Combining all five earned $434.05 with 57.84% morning use, 56.59% time-weighted use and $1,631.64 drawdown. It lost $90.12 in 2025 and gained $480.93 through December 11, 2026.
- **The reserve trades themselves lost money.** With E alone there were 337 reserve buys on the median path. Their median direct loss was $1,160.71, including trading costs. The remaining trades together improved by a median $75.83. The paired account loss relative to control was $1,086.88. Even adding back the increase in modeled fees and friction leaves a $590.58 median shortfall at the simulated fill prices. All 320 paired fixed comparisons adding E lost money relative to the same rules without E. The smallest shortfall was $723.50. More cash was exposed, with no compensation in these tests.
- **Retries and substitutes were costly.** A's retries lost a median $154.59 directly. B's substitute trades lost $616.23. Adding B raised use and cut profit in all 16 comparisons. C reduced fixed-start dispersion in all 16, though its own net slipped to $1,829.30. Refresh plus confirmation (CD) cut dispersion to $118.40 and drawdown to $975.01. It underperformed in 2026 and all three stresses.

**Next test.** Keep D frozen. Compare a small increase in size on its confirmed scheduled trades with the unchanged capped benchmark on new dates. Separate positions already constrained by group limits from those with room to grow. Avoid spending just to meet a utilization target.

All figures are in US dollars after modeled costs. Account changes compare medians unless described as paired, in which case differences are taken on matching paths first. Medians of components need not add to a median total.

## What changed

**Starting portfolio.** The capped version of [029 D](ALLOCATION_029.md) keeps the weekly, insider, Friday and event strategies together. Older event trades start with $2,000 of space and $1,000 order targets. Scheduled earnings start with $1,000 and $500 respectively, with half-size orders in a negative earnings environment. If weekly holdings cost at most $3,500, the stronger event group gets another $1,000 of room and 50% larger targets when its recent performance is positive. Keep a $1,000 order ceiling and $3,000 across both event groups. The other two benchmarks are uncapped 029 D, which allows up to $4,000 across the two groups, and 028 CD, which keeps the initial budgets fixed.

Each variant starts with the capped version. The letters below apply only within this study.

| Change | Decision rule |
|---|---|
| A · Adaptive retries | Use only the earlier 029 B simulation's recovered trades, grouped by rule and averaged across fixed start seconds within each stock-date. Allow its retry logic when at least three examples have closed before today and the last ten or fewer average a positive after-cost return. Keep immediate eligible entries. |
| B · Second basket | After a bad quote or expired order, offer another qualified stock in the same event group at 10:00 ET. Use post-earnings drift and public filings for older signals, correlated peers and customer links for scheduled trades. Exclude every original nomination. |
| C · Refresh | Recheck missed originals against new 10:00 quotes before substitutes. A submitted retry uses up its slot even if it later expires. |
| D · Confirmation | Increase order targets by 50% up to $1,000 when at least two signal families agree. Count weekly nominees, reserve candidates and active event families. Combine related peer votes, likewise insider votes. Passive calendar listings add no votes. Older orders already at the cap cannot grow. These signals can still be statistically correlated. |
| E · Reserve | If invested and committed cost at 10:00 is under $5,000, target $5,800 with at most four concurrent reserve positions of up to $1,000. Exit 15 minutes before the close of the third session or the last session of the week, whichever comes first. Existing holdings can block subsequent trades. |

**Reserve selection.** [Nagel's work on liquidity and short-term reversals](https://www.nber.org/papers/w17653) motivated the test. The specific rule is experimental. Require a positive 40-session trend before a two-session loss relative to SPY of up to four percentage points, and at least $100 million median daily turnover over 20 sessions. Use historical index membership with a 62-session minimum and the project's annual sector files. Exclude known overnight earnings filings and names in that morning's archived calendar. This does not exclude every future announcement during a holding. Rank by relative dip divided by earlier 20-session volatility, taking up to six names in distinct sectors. Use only completed daily bars.

The first input check found nine nominations with missing valuations across DAY, HOLX, EA, AES and TECH. The unfiltered run stopped at the finite-equity assertion. Before scoring, a uniform minimum of 0.5% lagged daily volatility was added after ranking. It excluded 250 of 2,914 candidates, including the nine, with no backfill. This addresses these gaps in this sample. Actual delisting proceeds and future trading halts remain unresolved. Treat the choice of filter as another source of selection bias.

### Data and execution

One continuous $10,000 account per path covers 488 US sessions from January 2, 2025 through December 11, 2026. All dates have been reviewed before. The earlier portfolios do not enter the 31-way selection.

- [Study 025](PORTFOLIO_025.md) supplies point-in-time [archived earnings schedules](https://github.com/wchen9/OhEarningsCal/tree/0d6ba365743f873c4c228997bb08a73863849120) available by 09:15 New York time and matching insider and peer information. We verified 772 file references for 386 mornings with another session in the same week. These cover explicitly timed releases after the close or before the next open. Week-ending reserve entries exit the same day. Calendar snapshots can contain errors or changes. The insider sample ends September 2026 and uses only prior filing dates. [Study 027](TIMING_027.md) supplies dated environment and insider conviction features.
- The [026 execution model](BROKERS_026.md) supplies the filling and fee assumptions. The 024 and 025 event caches contain 2,281,210 consolidated quote updates including overlap. The earlier cache takes priority. The strategies share a $7,500 weekly-plus-event ceiling, $2,500 event sector check, four event sectors and $1,300 cash reserve. The reserve basket is outside the $3,000 event limit and four-sector count. It shares the sector dollar guard, $7,500 weekly-plus-supplemental ceiling, $8,700 total limit and ticker checks. Keep $900 of capacity for insider and shared strategies and $300 for Friday. SPY remains a signal.
- Require a valid bid and ask under five seconds old, spread at most 0.2% of ask and ask within 1% of the opening price. Stable checks require at least $1,000 displayed and no more than 0.1% variation across asks at consecutive seconds through 09:46:55 ET. The same valid quote can count more than once. The limit is the lower of 0.05% above the ask and 1% above the open, rounded down to cents.
- Orders arrive after one second and expire by 09:47 or 10:01. Use 2,419,037 additional [SIP updates](https://docs.alpaca.markets/us/reference/stockquotes-1) around 10:00 and 904,261 for the additional exits, including any overlapping records. Keep simultaneous orders reserved even if their eventual outcome is a miss. Require sufficient displayed size for 100 ms. Use recorded bid depth for exits. Fractional order eligibility, broker acceptance, queue position, hidden liquidity and partial fills are uncertain. The simulation includes $2,376 in data subscriptions, $80 in funding and withdrawal charges, date-specific regulatory fees and a further 0.08% allowance per side. Results are in dollars before personal tax. The 026 corporate-action proxy is unchanged.
- Morning use is mean open purchase cost after morning trading divided by $10,000. Time use integrates cost over regular trading hours from the simulated entry and exit timestamps, taking short sessions into account. Overnight use samples cost at the close. Drawdown uses daily closing equity including the starting balance. Intraday losses could be larger. Buys count filled allocations. Active sessions include carried positions. Medians may be fractional and annual medians need not sum to pooled results.

### Selection

Use 20 fixed starts, seconds 0–19 at 09:46 and the same offset at 10:00, plus ten matched daily random schedules. Only these entry windows move. In each year and pooled, require higher median net profit, 50–60% average morning use, at most 10% more median closing drawdown and wins at 15 or more fixed and seven or more random schedules. Select the highest-profit 2025 qualifier for the 2026 check, otherwise retain the benchmark. Report dispersion across seconds separately.

Also require positive pooled median paired improvements in the three execution stresses and after removing the strongest relative week per path. Require a positive lower bound at the 0.05/31 quantile from 5,000 circular four-week resamples of the offset-averaged paired weekly changes. The correction covers this cycle's candidates only. Timing paths are dependent and do not supply independent market histories.

## Fixed starts across all portfolios

All figures are medians across the 20 timing paths except SD, which measures variation of net profit across the starts. Wins compare each run against capped 029 D at the same start. The letters refer to this study only.

| Change | 2025 net | 2026 net | Pooled net | Use | Drawdown | SD | 2025 wins | 2026 wins | Pooled wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | $452.68 | $1,402.93 | $1,878.97 | 41.61% | $1,008.14 | $214.57 | - | - | - |
| 028 CD | $431.62 | $1,330.21 | $1,777.87 | 41.42% | $1,037.29 | $219.00 | 0 | 0 | 0 |
| 029 D | $447.27 | $1,402.93 | $1,865.62 | 41.63% | $1,008.14 | $218.92 | 0 | 0 | 0 |
| A | $459.28 | $1,221.09 | $1,737.56 | 42.45% | $1,061.06 | $186.88 | 13 | 0 | 1 |
| B | $307.62 | $988.29 | $1,279.98 | 44.25% | $1,071.94 | $254.96 | 0 | 0 | 0 |
| C | $524.82 | $1,262.39 | $1,829.30 | 43.02% | $973.56 | $128.63 | 13 | 6 | 11 |
| D | $505.71 | $1,422.20 | $1,941.02 | 41.72% | $997.97 | $197.22 | 20 | 20 | 20 |
| E | -$65.33 | $904.50 | $811.05 | 56.52% | $1,452.82 | $244.96 | 0 | 0 | 0 |
| AB | $378.68 | $822.29 | $1,223.51 | 44.75% | $1,103.20 | $173.87 | 2 | 0 | 0 |
| AC | $497.12 | $1,251.33 | $1,757.03 | 43.36% | $1,022.55 | $98.47 | 10 | 4 | 4 |
| AD | $493.54 | $1,236.85 | $1,807.57 | 42.54% | $1,061.06 | $175.95 | 16 | 2 | 4 |
| AE | -$44.54 | $717.16 | $658.90 | 56.79% | $1,559.20 | $237.17 | 0 | 0 | 0 |
| BC | $339.46 | $990.91 | $1,275.74 | 45.02% | $1,058.02 | $176.65 | 3 | 0 | 0 |
| BD | $350.99 | $1,023.82 | $1,383.52 | 44.35% | $1,072.10 | $249.03 | 2 | 0 | 0 |
| BE | -$229.52 | $475.75 | $230.46 | 57.54% | $1,579.94 | $245.30 | 0 | 0 | 0 |
| CD | $568.09 | $1,254.93 | $1,845.20 | 43.10% | $975.01 | $118.40 | 14 | 6 | 11 |
| CE | $13.72 | $781.41 | $744.21 | 56.94% | $1,564.25 | $176.03 | 0 | 0 | 0 |
| DE | -$37.98 | $927.71 | $870.55 | 56.58% | $1,427.84 | $230.64 | 0 | 0 | 0 |
| ABC | $310.58 | $988.75 | $1,305.29 | 45.22% | $1,058.10 | $131.70 | 2 | 0 | 0 |
| ABD | $424.51 | $872.40 | $1,307.40 | 44.82% | $1,103.36 | $169.93 | 6 | 0 | 0 |
| ABE | -$160.05 | $359.02 | $202.29 | 57.61% | $1,611.40 | $195.73 | 0 | 0 | 0 |
| ACD | $537.99 | $1,253.93 | $1,799.18 | 43.45% | $1,024.34 | $106.12 | 15 | 4 | 5 |
| ACE | -$48.60 | $731.80 | $723.41 | 57.05% | $1,571.77 | $164.66 | 0 | 0 | 0 |
| ADE | -$16.74 | $748.31 | $726.42 | 56.86% | $1,531.07 | $230.55 | 0 | 0 | 0 |
| BCD | $392.12 | $1,006.25 | $1,358.19 | 45.10% | $1,058.02 | $170.44 | 6 | 0 | 0 |
| BCE | -$155.84 | $480.07 | $282.17 | 57.87% | $1,646.11 | $209.92 | 0 | 0 | 0 |
| BDE | -$172.40 | $541.94 | $358.47 | 57.60% | $1,535.67 | $247.35 | 0 | 0 | 0 |
| CDE | $47.93 | $766.14 | $806.04 | 56.97% | $1,569.82 | $166.43 | 0 | 0 | 0 |
| ABCD | $384.67 | $996.17 | $1,403.91 | 45.29% | $1,062.97 | $131.59 | 5 | 0 | 1 |
| ABCE | -$173.23 | $466.85 | $355.80 | 57.81% | $1,648.76 | $190.23 | 0 | 0 | 0 |
| ABDE | -$90.02 | $404.69 | $334.81 | 57.65% | $1,586.94 | $193.11 | 0 | 0 | 0 |
| ACDE | -$6.29 | $744.16 | $753.30 | 57.07% | $1,587.01 | $175.38 | 0 | 0 | 0 |
| BCDE | -$104.22 | $483.35 | $341.53 | 57.88% | $1,617.00 | $199.39 | 0 | 0 | 0 |
| ABCDE | -$90.12 | $480.93 | $434.05 | 57.84% | $1,631.64 | $185.52 | 0 | 0 | 0 |

## Exposure and annual risk

Time use averages invested cost over regular trading hours. The other use measures sample the end of morning trading. Drawdowns use closing marks.

| Change | 2025 use | 2026 use | 2025 DD | 2026 DD | 2025 time use | 2026 time use | Pooled time use | 2025 random wins | 2026 random wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | 44.64% | 38.34% | $989.47 | $1,004.78 | 44.20% | 37.93% | 41.18% | - | - |
| 028 CD | 44.52% | 38.07% | $1,010.68 | $1,035.61 | 44.08% | 37.67% | 40.99% | 0 | 0 |
| 029 D | 44.68% | 38.34% | $989.47 | $1,004.78 | 44.24% | 37.93% | 41.20% | 0 | 0 |
| A | 45.48% | 39.28% | $1,015.88 | $1,048.93 | 45.01% | 38.83% | 41.99% | 6 | 1 |
| B | 47.32% | 41.04% | $1,063.37 | $1,054.97 | 46.70% | 40.42% | 43.63% | 0 | 0 |
| C | 46.13% | 39.74% | $900.50 | $973.56 | 45.62% | 39.25% | 42.51% | 6 | 4 |
| D | 44.72% | 38.45% | $989.47 | $983.50 | 44.28% | 38.03% | 41.29% | 10 | 10 |
| E | 57.88% | 54.99% | $1,171.18 | $1,452.82 | 56.82% | 53.79% | 55.39% | 0 | 0 |
| AB | 47.81% | 41.56% | $1,099.81 | $1,066.54 | 47.20% | 40.93% | 44.12% | 0 | 0 |
| AC | 46.43% | 40.15% | $902.92 | $1,022.55 | 45.92% | 39.65% | 42.85% | 4 | 2 |
| AD | 45.56% | 39.40% | $1,015.88 | $1,026.67 | 45.09% | 38.95% | 42.07% | 8 | 1 |
| AE | 58.22% | 55.18% | $1,219.93 | $1,559.20 | 57.15% | 53.99% | 55.66% | 0 | 0 |
| BC | 48.23% | 41.70% | $1,021.73 | $1,025.03 | 47.58% | 41.06% | 44.37% | 0 | 0 |
| BD | 47.39% | 41.17% | $1,063.37 | $1,041.65 | 46.77% | 40.54% | 43.73% | 0 | 0 |
| BE | 59.21% | 55.86% | $1,282.25 | $1,561.16 | 58.02% | 54.53% | 56.28% | 0 | 0 |
| CD | 46.18% | 39.84% | $900.50 | $975.01 | 45.67% | 39.34% | 42.58% | 9 | 4 |
| CE | 58.59% | 55.23% | $1,079.76 | $1,564.25 | 57.49% | 54.00% | 55.78% | 0 | 0 |
| DE | 57.91% | 55.05% | $1,171.18 | $1,427.84 | 56.85% | 53.85% | 55.45% | 0 | 0 |
| ABC | 48.34% | 42.01% | $1,033.67 | $1,032.07 | 47.70% | 41.37% | 44.57% | 0 | 0 |
| ABD | 47.88% | 41.68% | $1,099.81 | $1,044.90 | 47.25% | 41.04% | 44.20% | 0 | 0 |
| ABE | 59.21% | 55.90% | $1,349.93 | $1,611.40 | 58.03% | 54.59% | 56.37% | 0 | 0 |
| ACD | 46.49% | 40.27% | $902.92 | $1,024.34 | 45.97% | 39.77% | 42.94% | 8 | 2 |
| ACE | 58.71% | 55.26% | $1,120.59 | $1,571.77 | 57.62% | 54.06% | 55.90% | 0 | 0 |
| ADE | 58.28% | 55.26% | $1,219.93 | $1,531.07 | 57.22% | 54.06% | 55.72% | 0 | 0 |
| BCD | 48.26% | 41.84% | $1,021.73 | $1,024.96 | 47.61% | 41.18% | 44.44% | 1 | 0 |
| BCE | 59.73% | 55.94% | $1,215.00 | $1,646.11 | 58.54% | 54.60% | 56.61% | 0 | 0 |
| BDE | 59.28% | 55.89% | $1,282.25 | $1,518.90 | 58.09% | 54.56% | 56.34% | 0 | 0 |
| CDE | 58.63% | 55.26% | $1,079.76 | $1,569.82 | 57.53% | 54.03% | 55.81% | 0 | 0 |
| ABCD | 48.37% | 42.12% | $1,033.67 | $1,034.70 | 47.73% | 41.48% | 44.63% | 0 | 0 |
| ABCE | 59.70% | 55.94% | $1,272.37 | $1,648.76 | 58.52% | 54.63% | 56.57% | 0 | 0 |
| ABDE | 59.26% | 55.96% | $1,350.21 | $1,586.94 | 58.08% | 54.66% | 56.41% | 0 | 0 |
| ACDE | 58.75% | 55.31% | $1,120.59 | $1,587.01 | 57.66% | 54.10% | 55.93% | 0 | 0 |
| BCDE | 59.76% | 55.89% | $1,215.00 | $1,617.00 | 58.57% | 54.57% | 56.62% | 0 | 0 |
| ABCDE | 59.74% | 55.96% | $1,272.37 | $1,631.64 | 58.56% | 54.66% | 56.59% | 0 | 0 |

## Daily timing variation and stress tests

The first four measures cover ten matched schedules with a random starting second from 0 to 19 each morning. The next five show dollar changes from capped 029 D. Each execution stress uses paired starts at seconds 0, 5, 10 and 15. Slow allows five seconds for arrival. Strict requires twice the depth for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Omit best subtracts the strongest incremental week on each normal path before taking the median. Lower is the multiplicity-adjusted weekly bootstrap bound.

| Change | Random net | Random use | Random SD | Wins / 10 | Slow | Strict | Double | Omit best | Lower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | $1,937.37 | 41.59% | $143.90 | - | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| 028 CD | $1,815.26 | 41.38% | $137.38 | 0 | -$115.22 | -$109.13 | -$97.56 | -$128.50 | -$330.95 |
| 029 D | $1,922.95 | 41.61% | $146.49 | 0 | -$14.22 | -$14.42 | -$15.20 | -$23.71 | -$87.31 |
| A | $1,754.24 | 42.50% | $144.59 | 1 | -$193.09 | -$203.17 | -$243.18 | -$230.14 | -$566.59 |
| B | $1,241.50 | 44.26% | $274.34 | 0 | -$635.90 | -$674.62 | -$734.25 | -$706.52 | -$1,453.94 |
| C | $1,922.94 | 43.02% | $167.78 | 5 | -$168.68 | -$205.07 | -$211.79 | -$93.98 | -$660.84 |
| D | $1,995.75 | 41.68% | $157.13 | 10 | $44.76 | $52.02 | $40.88 | $30.85 | -$60.20 |
| E | $779.81 | 56.76% | $187.84 | 0 | -$1,241.45 | -$1,335.35 | -$1,658.85 | -$1,213.21 | -$2,414.63 |
| AB | $1,187.06 | 44.78% | $215.83 | 0 | -$703.29 | -$714.84 | -$834.75 | -$768.10 | -$1,588.35 |
| AC | $1,826.43 | 43.46% | $180.81 | 2 | -$233.95 | -$273.09 | -$292.95 | -$261.89 | -$678.74 |
| AD | $1,816.85 | 42.61% | $152.62 | 2 | -$151.87 | -$151.15 | -$203.06 | -$171.88 | -$543.24 |
| AE | $689.82 | 56.91% | $171.22 | 0 | -$1,437.18 | -$1,429.56 | -$1,779.97 | -$1,331.51 | -$2,800.75 |
| BC | $1,404.66 | 45.09% | $246.17 | 0 | -$753.32 | -$737.53 | -$888.03 | -$649.96 | -$1,551.02 |
| BD | $1,349.58 | 44.34% | $274.11 | 0 | -$567.38 | -$556.54 | -$658.60 | -$592.27 | -$1,385.69 |
| BE | $211.42 | 57.82% | $262.68 | 0 | -$1,827.58 | -$2,018.20 | -$2,253.67 | -$1,790.54 | -$3,353.40 |
| CD | $1,946.41 | 43.11% | $174.26 | 7 | -$136.65 | -$184.03 | -$192.56 | -$84.95 | -$664.39 |
| CE | $871.15 | 57.06% | $162.38 | 0 | -$1,274.45 | -$1,563.96 | -$1,846.03 | -$1,232.71 | -$2,840.53 |
| DE | $854.62 | 56.74% | $194.52 | 0 | -$1,148.61 | -$1,275.61 | -$1,585.01 | -$1,155.31 | -$2,325.07 |
| ABC | $1,331.85 | 45.22% | $226.70 | 0 | -$779.07 | -$759.91 | -$949.14 | -$693.28 | -$1,418.32 |
| ABD | $1,299.32 | 44.87% | $218.43 | 0 | -$632.11 | -$612.27 | -$724.77 | -$661.42 | -$1,526.60 |
| ABE | $187.39 | 57.92% | $170.15 | 0 | -$1,883.31 | -$2,053.17 | -$2,298.01 | -$1,850.57 | -$3,469.25 |
| ACD | $1,857.21 | 43.53% | $185.00 | 3 | -$210.72 | -$251.15 | -$272.65 | -$211.27 | -$677.73 |
| ACE | $770.05 | 57.13% | $155.97 | 0 | -$1,312.46 | -$1,611.64 | -$1,902.23 | -$1,364.26 | -$2,779.12 |
| ADE | $755.99 | 56.96% | $175.28 | 0 | -$1,333.42 | -$1,361.47 | -$1,711.34 | -$1,275.45 | -$2,733.81 |
| BCD | $1,491.50 | 45.16% | $247.19 | 0 | -$672.50 | -$642.08 | -$801.31 | -$549.61 | -$1,446.84 |
| BCE | $319.52 | 58.01% | $218.28 | 0 | -$1,830.60 | -$2,038.56 | -$2,355.86 | -$1,812.86 | -$3,531.40 |
| BDE | $364.10 | 57.83% | $267.87 | 0 | -$1,696.63 | -$1,876.91 | -$2,182.61 | -$1,664.46 | -$3,197.59 |
| CDE | $888.57 | 57.11% | $188.03 | 0 | -$1,249.56 | -$1,545.65 | -$1,822.80 | -$1,241.54 | -$2,862.36 |
| ABCD | $1,418.97 | 45.29% | $225.60 | 0 | -$704.92 | -$673.09 | -$881.35 | -$609.36 | -$1,340.92 |
| ABCE | $275.76 | 58.01% | $185.66 | 0 | -$1,788.87 | -$2,051.70 | -$2,373.07 | -$1,786.17 | -$3,397.04 |
| ABDE | $314.95 | 57.96% | $172.78 | 0 | -$1,753.95 | -$1,910.97 | -$2,227.35 | -$1,737.63 | -$3,281.80 |
| ACDE | $833.60 | 57.15% | $176.39 | 0 | -$1,289.21 | -$1,572.39 | -$1,872.76 | -$1,342.91 | -$2,787.19 |
| BCDE | $400.88 | 58.04% | $241.66 | 0 | -$1,738.31 | -$1,931.19 | -$2,285.15 | -$1,721.70 | -$3,428.14 |
| ABCDE | $345.72 | 58.03% | $202.98 | 0 | -$1,697.17 | -$1,955.68 | -$2,299.79 | -$1,677.08 | -$3,274.34 |

## Activity and timing range

Pooled medians. A half trade or half day is the midpoint between two paths. Minimum and maximum show the range of net profits over all 20 fixed starts.

| Change | At 09:46:00 | Minimum | Maximum | Buys | Buy days | Active days | Overnight | Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | $2,079.35 | $1,420.03 | $2,126.77 | 1324.5 | 336.5 | 487 | 32.17% | $3,318.23 |
| 028 CD | $1,964.17 | $1,323.39 | $2,042.18 | 1324 | 336.5 | 487 | 32.05% | $3,311.27 |
| 029 D | $2,055.23 | $1,396.32 | $2,118.43 | 1325 | 336.5 | 487 | 32.18% | $3,319.02 |
| A | $2,057.35 | $1,302.59 | $2,057.35 | 1342.5 | 342.5 | 487 | 32.64% | $3,348.10 |
| B | $1,395.48 | $797.76 | $1,698.94 | 1424.5 | 354 | 487 | 33.22% | $3,445.84 |
| C | $1,737.78 | $1,562.19 | $2,080.67 | 1366 | 343.5 | 487 | 32.94% | $3,369.66 |
| D | $2,152.92 | $1,532.84 | $2,171.51 | 1324.5 | 336.5 | 487 | 32.23% | $3,322.70 |
| E | $908.21 | $327.07 | $1,116.90 | 1654 | 395 | 488 | 40.81% | $3,815.40 |
| AB | $1,419.63 | $869.95 | $1,486.27 | 1433.5 | 358 | 487 | 33.51% | $3,460.06 |
| AC | $1,832.00 | $1,481.95 | $1,965.66 | 1374.5 | 347 | 487 | 33.12% | $3,383.41 |
| AD | $2,132.73 | $1,396.67 | $2,132.73 | 1342.5 | 342 | 487 | 32.68% | $3,352.04 |
| AE | $907.48 | $48.07 | $953.22 | 1661 | 398 | 488 | 40.94% | $3,827.05 |
| BC | $1,161.77 | $958.00 | $1,613.21 | 1444 | 357 | 487 | 33.69% | $3,471.08 |
| BD | $1,516.89 | $919.50 | $1,836.45 | 1424.5 | 354 | 487 | 33.26% | $3,449.91 |
| BE | $212.92 | -$311.72 | $655.58 | 1728.5 | 408 | 488 | 40.78% | $3,895.14 |
| CD | $1,772.74 | $1,619.05 | $2,113.28 | 1365.5 | 343 | 487 | 32.97% | $3,373.42 |
| CE | $630.86 | $489.56 | $1,191.36 | 1676 | 396 | 488 | 40.99% | $3,835.23 |
| DE | $979.80 | $418.47 | $1,176.35 | 1652.5 | 395 | 488 | 40.84% | $3,818.12 |
| ABC | $1,247.28 | $1,051.06 | $1,567.70 | 1447 | 359 | 487 | 33.81% | $3,475.23 |
| ABD | $1,542.84 | $985.63 | $1,623.77 | 1433.5 | 357.5 | 487 | 33.56% | $3,463.71 |
| ABE | $154.39 | -$281.95 | $504.67 | 1725.5 | 409 | 488 | 40.91% | $3,895.64 |
| ACD | $1,868.76 | $1,490.15 | $1,998.27 | 1374.5 | 346 | 487 | 33.16% | $3,386.50 |
| ACE | $721.12 | $391.82 | $1,108.56 | 1679 | 398 | 488 | 41.04% | $3,837.87 |
| ADE | $991.25 | $146.35 | $997.36 | 1659 | 398 | 488 | 40.97% | $3,829.62 |
| BCD | $1,245.01 | $1,091.91 | $1,692.31 | 1443.5 | 357 | 487 | 33.73% | $3,473.12 |
| BCE | $79.85 | -$215.81 | $576.21 | 1734 | 406.5 | 488 | 41.11% | $3,901.75 |
| BDE | $347.38 | -$187.50 | $818.40 | 1727 | 408 | 488 | 40.82% | $3,895.82 |
| CDE | $646.15 | $572.36 | $1,205.65 | 1675.5 | 396 | 488 | 41.01% | $3,836.76 |
| ABCD | $1,332.32 | $1,164.47 | $1,646.80 | 1446.5 | 359 | 487 | 33.84% | $3,477.27 |
| ABCE | $112.46 | -$155.44 | $558.69 | 1729.5 | 406 | 488 | 41.12% | $3,898.80 |
| ABDE | $298.39 | -$130.32 | $665.66 | 1724 | 409 | 488 | 40.93% | $3,896.29 |
| ACDE | $748.59 | $374.14 | $1,122.72 | 1677.5 | 398 | 488 | 41.06% | $3,839.42 |
| BCDE | $141.21 | -$51.62 | $665.12 | 1732.5 | 406.5 | 488 | 41.12% | $3,900.63 |
| ABCDE | $186.71 | -$38.79 | $623.18 | 1727.5 | 406 | 488 | 41.16% | $3,898.22 |

## Marginal effect of each change

Compare every subset without a given rule with the otherwise identical subset including it. The counts show how often adding the rule improved each measure across 16 such pairs. These comparisons reuse the same data. The final two columns give median changes across pairs.

| Rule | Net up | Use up | Drawdown down | Timing SD down | Random net up | Net change | Use change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 4 | 14 | 0 | 15 | 0 | -$49.38 | +0.24 pp |
| B | 0 | 16 | 0 | 4 | 0 | -$475.76 | +1.43 pp |
| C | 8 | 16 | 8 | 16 | 14 | $7.61 | +0.44 pp |
| D | 16 | 16 | 7 | 13 | 16 | $68.77 | +0.07 pp |
| E | 0 | 16 | 0 | 2 | 0 | -$1,036.39 | +13.45 pp |

## Reproduce the study

Use the [029 inputs and ledgers](ALLOCATION_029.md) and the frozen local snapshots. From the project root, the first command creates the nominations and reads any missing market data. Skip that command when replaying from the complete cache. The remaining commands are offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_030.py
.\.venv\Scripts\python.exe -B scripts/experiments/run_030.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_030.py
```

Open `var/experiments/ql-cycle-030/report.html` for interactive comparisons, or inspect `summary.csv`, `weighted.csv`, `paths.csv`, `weeks.csv`, `jitter.csv`, `contributions.csv` and `reserve_effect.csv`. The folder also contains daily balances, trades and orders at second zero, recovered-trade histories, a manifest and selection results. Market data is local and excluded from Git.

The 34 portfolios span 20 fixed starts, 12 stress paths and ten random schedules each. All 126 paths across the three benchmarks matched their prior results. Each second-ten repeat matched exactly without the execution and retry caches. Timing schedules use seed 27028. The bootstrap uses seed 27027. See the [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) for fingerprints and the pre-score decision rules.
