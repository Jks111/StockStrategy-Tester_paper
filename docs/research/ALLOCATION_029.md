# 029 · When should events use idle weekly capital?

**Keep these changes in simulation.** D, conditional use of unused weekly capital, was the only new variant to raise median profit separately in both years against [028 CD](FALLBACK_028.md). Its gain was $87.74 after costs on $10,000, with $29.14 less closing drawdown. It barely changed sensitivity to the entry second and added about $21.50 of investment on an average morning. The capital utilization problem remains.

## What held up

- **D won every matched start in each year.** It led on all 20 fixed starts and all ten daily random schedules in 2025 and again in 2026. Its smallest paired gain across the 20 full fixed paths was $65.57. The median net rose from $1,777.87 to $1,865.62, closing drawdown fell to $1,008.14 and morning use rose from 41.42% to 41.63%. The median of the paired differences was $91.95. This differs from subtracting the two medians.
- **The profit gain survived tougher trading assumptions.** Under five-second latency, stricter liquidity and doubled execution costs, D gained $97.22, $97.08 and $85.11 respectively over 028 CD on a matched median basis. Every stress also favored D separately in both years. Removing each path's strongest relative week left a $57.02 median advantage. Even so, the multiplicity-adjusted lower bound was −$72.55. Across the 16 pairs of variants that differed only by D, adding D raised median profit, usage and random-schedule profit every time.
- **The timing result was weak.** D's profit standard deviation across fixed starts fell only from $219.00 to $218.92. Across random daily schedules it rose from $137.38 to $146.49. The result gives no basis for claiming D solves entry timing.

### Capital use and timing

BD was the only combination to meet the pooled fixed-start screen. It gained $47.74, put $165.79 more to work on an average morning, cut timing variation by 48.7% and reduced closing drawdown by $50.22. It also won seven random schedules. In 2026, however, BD trailed on 15 of 20 fixed starts and eight of ten random schedules. Its 2026 median fell $86.67. Doubling execution costs reversed the pooled paired advantage to −$5.33. Removing the best relative week left −$18.56.

ABD reached $1,845.67 with 42.98% morning use and $100.19 timing SD. It won only 14 fixed starts, below the required 15. It also lagged in 2026. Applying all five earned $1,753.47, $24.40 below 028 CD, despite 0.79 percentage points more morning use.

### Which rule changed the outcome?

**B improved execution stability, but recovered trades often lost money.** It reduced timing variation and increased morning use in every one of its 16 matched comparisons. It improved pooled median profit only five times. With B alone, the median path had 49 recovered positions and median net profit on that set of trades was −$100.94. Other positions could be displaced, so this is not the whole portfolio change.

For BD, the table below groups the direct net profit of recovered trades by entry year and first nomination. These are averages across the 20 fixed starts before fixed account expenses. Differences by year come from the mix and outcomes of these trades.

| Recovered trades under BD | 2025 | 2026 |
|---|---:|---:|
| Older peer rule | +$79.46 | −$190.66 |
| Insider clusters | +$27.08 | −$1.76 |
| Scheduled peer votes | −$52.05 | +$37.83 |
| Scheduled insider confirmation | −$6.28 | +$69.60 |

Relative to 028 CD, TT on October 28 and PM on November 17 together accounted for $150.83 less event profit in 2026 under BD averaged over starts. Concentration makes it risky to conclude that all older peer recoveries are bad. The change in the scheduled group's performance points the other way.

**A, C and E were weaker standalone choices.** Moving $500 between groups (A) lost $30.50 on the pooled median, although adding it helped in 14 of 16 paired combinations. Volatility sizing (C) lost to 028 CD at every fixed start. The separate entry models (E) reduced morning use, raised drawdown and increased fixed timing dispersion in every paired comparison. Among the first fillable hypothetical samples per stock-date in the active scheduled group during 2026, the 68 examples E rejected averaged +0.52% and the 51 it accepted averaged −0.52%. These are clipped training responses compared with forecasts generated before the outcomes, not account returns.

### Selection and confidence

Five variants passed the 2025 screen. The prescribed choice, BE, earned $610.79 in 2025 but $1,016.92 in 2026. That missed 028 CD by $313.29 in the second year and lost to it on all 20 fixed starts. No new variant passed the 2026 screen. None of the 31 adjusted lower bounds was positive. The 2025 selection and 2026 check use previously inspected dates. The repeats test implementation consistency, not independent market performance.

## What the sizing controls revealed

Keep the defensive cut and the common $3,000 limit fixed. Relative to $750 per name, increasing only the older target to $1,000 added $145.09 to pooled median profit. Reducing only the scheduled target to $500 added $57.96. Applying both changes added $178.42. Then imposing the $2,000 older and $1,000 scheduled group limits added another $83.66. Both position size and reserved capacity contributed to 028 CD's gain. They interact, so the isolated gains do not add directly.

| Sizing check | Median profit | Morning use | Drawdown |
|---|---:|---:|---:|
| Equal, no separate caps | $1,515.79 | 41.44% | $1,027.54 |
| Raise older only | $1,660.88 | 42.48% | $994.82 |
| Trim scheduled only | $1,573.75 | 40.56% | $1,058.56 |
| Both sizes, no separate caps | $1,694.21 | 41.65% | $1,036.52 |
| Equal targets, caps only | $1,606.84 | 40.99% | $1,086.01 |
| Both sizes and caps (028 CD) | $1,777.87 | 41.42% | $1,037.29 |

## Did a higher event ceiling help?

The D portfolio exceeded the original $3,000 limit on only 21 mornings across 20 paths, an average of 1.05 out of 488 sessions. Reconstructing event holdings at purchase cost from entry through the afternoon exit places every occurrence on October 22 or 23, 2025. The peak was $3,500. Across starts, average older exposure increased from $476 to $483 and scheduled exposure from $182 to $199. D increased average exposure mainly through the scheduled group. The remainder of the $10,000 retained the same weekly, other strategy and reserve rules.

I ran a separate follow-up after observing this result. The three diagnostics use the same winner and weekly eligibility rules as D and were excluded from selection. The two repeated control portfolios matched across all 42 schedules.

| Diagnostic | 2025 net | 2026 net | Total net | Use | Drawdown | Timing SD | Random net |
|---|---:|---:|---:|---:|---:|---:|---:|
| 028 CD | $431.62 | $1,330.21 | $1,777.87 | 41.42% | $1,037.29 | $219.00 | $1,815.26 |
| Raise order targets only | $449.93 | $1,358.04 | $1,814.86 | 41.52% | $1,063.43 | $213.38 | $1,877.40 |
| Raise group and total limits only | $425.72 | $1,330.21 | $1,755.40 | 41.48% | $1,046.70 | $215.06 | $1,805.38 |
| D with $3,000 total ceiling | $452.68 | $1,402.93 | $1,878.97 | 41.61% | $1,008.14 | $214.57 | $1,937.37 |
| D with $4,000 total ceiling | $447.27 | $1,402.93 | $1,865.62 | 41.63% | $1,008.14 | $218.92 | $1,922.95 |

With the $3,000 aggregate ceiling, the stronger group can use a larger share of event funds and increase order size. This version beat D at 18 starts and tied it at two. All 2026 paths tied between the two ceilings. Increasing the total allowance from $3,000 to $4,000 added about $2 of morning use and reduced median profit by $13.36. The effect came from just two dates. This evidence is too narrow to estimate the general value of a higher ceiling.

**Next decision.** Compare the existing 028 CD portfolio against flexible group budgets with conditional order boosts under the same $3,000 ceiling on fresh dates. Record which group displaced which order and how much capital was inaccessible because of the ceiling. Test fallback separately, with the older peer and scheduled groups reported independently. None of the observed gains justifies a paper change.

## Design

**Reference.** Start with [028 CD](FALLBACK_028.md), the prior highest-profit combination. This assigns older events $2,000 with $1,000 targets and scheduled earnings trades $1,000 with $500 targets. It halves the scheduled target on a negative reporting environment. The environment is the sign of the median opening gap relative to SPY for overnight SEC Item 2.02 reports over 20 completed sessions, with ten observations required. With no scheduled candidate information, the environment is neutral. The same underlying weekly, insider, Friday and event rules remain in the account.

**Earlier comparisons.** Original means the 026 Alpaca earnings research portfolio with $750 targets, no group restrictions and no defensive cut. Older only drops the scheduled additions. The 028 AC combination added a monitored fallback and defensive sizing to Original. The 028 ACD combination added the fallback to 028 CD. The 028 BCD combination monitored quotes when at least ten seconds late. These are exploratory research accounts, distinct from the paper worker.

**New rules.** Only the uppercase letters below belong to the 31 new combinations. Each switch is applied on top of 028 CD. Monitor from the assigned start second. Allocate in the order that quotes first qualify, preserving the original ranking for ties. Never retry a submitted order. Continue to count reservations for unfilled orders through expiry.

| Switch | Rule |
|---|---|
| A · Dynamic budgets | If recent scheduled returns and the reporting environment are both positive, shift $500 from older events to scheduled trades. If both are negative, move $500 in the opposite direction. Otherwise keep the reference split. This affects group ceilings only. |
| B · Selective fallback | Take a valid immediate quote. Otherwise monitor older peer entries for three stable seconds and insider clusters for two. Skip index removal retries. Scheduled peer votes require a positive environment and scheduled insider signals need 027 conviction of at least two. Both require four stable seconds. |
| C · Volatility sizing | Multiply each target by 2% divided by its prior 20 daily returns' sample standard deviation, clipped to 0.6–1.5 times. Use 1 for unavailable or nonpositive volatility. Preserve the defensive cut and $1,000 order ceiling. |
| D · Weekly capacity | If weekly positions cost $3,500 or less, offer the stronger event group up to $1,000 more capacity and multiply its targets by 1.5. Require a positive recent return and break no ties. Enforce $1,000 per order and all shared ceilings. Eligibility can change on subsequent days. Existing positions stay open even when their group's allowance shrinks. |
| E · Separate forecasts | Estimate a net return independently for the scheduled and older groups. Skip a negative prediction. Monitoring can continue only under B. Use the same frozen forecasts under all stress conditions. |

A and D use the average of up to 20 recently completed hypothetical stock-date returns in each group, requiring at least ten. The 028 training tape supplies six possible checks per minute. Average available fills within a stock-date, order by exit and exclude all same-day exits. Only returns available before the session inform that day's budgets. D combines an increase in order size with extra capacity. Each can influence results even when the other never binds.

The five sizing checks all retain the defensive cut. **Equal** uses $750 targets and no separate group caps. **Raise older** sets only the older target to $1,000. **Trim scheduled** sets only the scheduled target to $500. **Both sizes** combines these two changes. **Caps only** adds the $2,000 and $1,000 group limits to Equal. Comparing Both sizes with 028 CD isolates the effect of the caps given the reference targets.

### Data and execution

One continuous $10,000 account per path covers 488 US sessions from January 2, 2025 through December 11, 2026. All dates have been reviewed before. The earlier portfolios and sizing checks do not enter the 31-way selection.

- [Study 025](PORTFOLIO_025.md) supplies point-in-time [archived earnings schedules](https://github.com/wchen9/OhEarningsCal/tree/0d6ba365743f873c4c228997bb08a73863849120) available by 09:15 New York time and matching insider and peer information. Calendar snapshots can contain errors or changes. The insider sample ends September 2026 and uses only prior filing dates. [Study 027](TIMING_027.md) supplies dated environment and insider conviction features.
- The [026 execution model](BROKERS_026.md) supplies the filling and fee assumptions. The 024 and 025 event caches contain 2,281,210 consolidated quote updates including overlap. The earlier cache takes priority. The strategies share a $7,500 weekly-plus-event ceiling, $2,500 event sector check, four event sectors and $1,300 cash reserve. Only the supplemental entry clock moves. SPY remains a signal. At most one event per sector is held.
- Require a valid bid and ask under five seconds old, spread at most 0.2% of ask and ask within 1% of the opening price. Stable checks require at least $1,000 displayed and no more than 0.1% variation across asks at consecutive seconds through 09:46:55 ET. The same valid quote can count more than once. The limit is the lower of 0.05% above the ask and 1% above the open, rounded down to cents.
- Orders arrive after one second and expire by 09:47. Require sufficient displayed size for 100 ms. Use recorded bid depth for exits. Fractional order eligibility, broker acceptance, queue position, hidden liquidity and partial fills are uncertain. The simulation includes $2,376 in data subscriptions, $80 in funding and withdrawal charges, date-specific regulatory fees and a further 0.08% allowance per side. Results are in dollars before personal tax. The 026 corporate-action proxy is unchanged.
- Morning use is mean open purchase cost after morning trading divided by $10,000. Overnight use samples cost at the close. Drawdown uses daily closing equity including the starting balance. Intraday losses could be larger. Buys count filled allocations. Active sessions include carried positions. Medians may be fractional and annual medians need not sum to pooled results.

### Separate forecasts and timing checks

[Moreira and Muir](https://www.nber.org/papers/w22208) motivated testing volatility-based sizes. [Cederburg and colleagues](https://www.sciencedirect.com/science/article/pii/S0304405X2030132X) highlight the value of testing with information available in real time. Neither paper validates this position-sizing rule.

The independent expanding regressions use the 028 specification and 2,069 hypothetical fills from 468 stock-dates. Inputs include the relative spread, displayed bid versus ask size imbalance, distance to the open, three-second midpoint movement, group indicator and elapsed time. The group indicator is constant within each model. Each stock-date gets one combined weight and each net return is clipped to ±10%. The ridge penalty is 20 except on the intercept. Require 40 stock-dates per group and accept until then. The older model activated on March 20, 2025 and the scheduled model on May 1. Refit daily on trades closed before that date. Independent calculations verify the two sets of 488 coefficients and recent-return histories.

Apply the [frozen plan](../QUANTLAB_EXPERIMENT_LOG.md) to all 31 subsets. Test 20 starts at 09:46:00–09:46:19 ET, each fixed across all sessions. In each year and pooled, require higher median net profit and morning use, at least 20% lower standard deviation of profit over starts, median closing drawdown no more than 10% higher and 15 or more paired profit wins. Choose the qualifying 2025 leader for the 2026 check or retain 028 CD.

Also require positive median paired improvements in the three execution stresses, after removing the strongest relative week per path and across ten matched daily random schedules with at least seven wins. Require a positive lower bound at the 0.05/31 quantile from 5,000 circular four-week resamples of the offset-averaged paired weekly changes. The correction covers this cycle's candidates only. Timing paths are dependent and do not supply independent market histories.

## Fixed starts across all portfolios

All figures are medians across the 20 timing paths except SD, which measures variation of net profit across the starts. Wins compare each run against 028 CD at the same start. The letters refer to this study only.

| Change | 2025 net | 2026 net | Pooled net | Use | Drawdown | SD | 2025 wins | 2026 wins | Pooled wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 028 CD | $431.62 | $1,330.21 | $1,777.87 | 41.42% | $1,037.29 | $219.00 | - | - | - |
| Original | $218.49 | $1,174.90 | $1,393.49 | 42.15% | $1,098.37 | $264.08 | 0 | 2 | 0 |
| Older only | $602.22 | $1,054.81 | $1,667.95 | 38.89% | $1,148.88 | $122.76 | 20 | 0 | 6 |
| 028 AC | $233.55 | $1,354.79 | $1,557.13 | 43.30% | $977.24 | $121.42 | 0 | 9 | 3 |
| 028 ACD | $515.29 | $1,166.94 | $1,730.59 | 43.03% | $1,008.20 | $115.89 | 14 | 4 | 8 |
| 028 BCD | $499.92 | $1,212.20 | $1,733.25 | 42.28% | $1,047.50 | $200.25 | 9 | 1 | 5 |
| Equal | $222.55 | $1,301.34 | $1,515.79 | 41.44% | $1,027.54 | $227.32 | 0 | 7 | 0 |
| Raise older | $282.80 | $1,344.87 | $1,660.88 | 42.48% | $994.82 | $234.18 | 0 | 12 | 0 |
| Trim scheduled | $329.05 | $1,244.90 | $1,573.75 | 40.56% | $1,058.56 | $195.73 | 0 | 1 | 0 |
| Both sizes | $400.73 | $1,292.55 | $1,694.21 | 41.65% | $1,036.52 | $195.70 | 0 | 1 | 0 |
| Caps only | $267.09 | $1,379.75 | $1,606.84 | 40.99% | $1,086.01 | $210.65 | 0 | 16 | 0 |
| A | $418.08 | $1,348.97 | $1,747.37 | 41.37% | $1,038.16 | $224.17 | 0 | 7 | 4 |
| B | $532.51 | $1,147.35 | $1,701.89 | 42.76% | $1,026.79 | $107.62 | 17 | 4 | 7 |
| C | $381.71 | $1,260.34 | $1,653.25 | 41.29% | $1,099.29 | $177.14 | 3 | 0 | 0 |
| D | $447.27 | $1,402.93 | $1,865.62 | 41.63% | $1,008.14 | $218.92 | 20 | 20 | 20 |
| E | $531.23 | $1,129.90 | $1,663.99 | 40.51% | $1,105.73 | $243.24 | 19 | 0 | 1 |
| AB | $520.47 | $1,186.28 | $1,728.69 | 42.68% | $1,021.62 | $94.13 | 16 | 4 | 8 |
| AC | $381.46 | $1,290.93 | $1,684.18 | 41.26% | $1,065.35 | $186.01 | 3 | 1 | 1 |
| AD | $425.14 | $1,422.01 | $1,844.31 | 41.60% | $1,003.53 | $224.72 | 5 | 20 | 20 |
| AE | $532.77 | $1,146.83 | $1,684.50 | 40.48% | $1,094.54 | $253.14 | 20 | 0 | 1 |
| BC | $474.93 | $1,049.73 | $1,542.31 | 42.52% | $1,065.57 | $106.53 | 14 | 0 | 3 |
| BD | $556.05 | $1,243.54 | $1,825.61 | 43.07% | $987.07 | $112.28 | 20 | 5 | 15 |
| BE | $610.79 | $1,016.92 | $1,637.93 | 42.11% | $1,077.98 | $172.17 | 20 | 0 | 4 |
| CD | $375.48 | $1,378.71 | $1,777.05 | 41.61% | $1,027.63 | $184.38 | 5 | 16 | 9 |
| CE | $443.81 | $1,149.35 | $1,597.93 | 40.41% | $1,130.68 | $206.08 | 11 | 0 | 1 |
| DE | $551.33 | $1,148.67 | $1,699.98 | 40.66% | $1,111.24 | $248.62 | 20 | 0 | 3 |
| ABC | $475.72 | $1,122.21 | $1,599.35 | 42.57% | $1,026.96 | $96.62 | 13 | 3 | 4 |
| ABD | $539.90 | $1,274.65 | $1,845.67 | 42.98% | $991.33 | $100.19 | 19 | 5 | 14 |
| ABE | $617.16 | $1,013.91 | $1,665.81 | 41.99% | $1,083.98 | $169.90 | 20 | 0 | 3 |
| ACD | $382.44 | $1,378.93 | $1,784.02 | 41.60% | $1,028.53 | $185.93 | 5 | 17 | 9 |
| ACE | $485.50 | $1,164.48 | $1,661.16 | 40.34% | $1,115.93 | $216.21 | 17 | 0 | 2 |
| ADE | $556.82 | $1,167.72 | $1,730.12 | 40.64% | $1,095.35 | $258.07 | 20 | 0 | 4 |
| BCD | $480.48 | $1,197.34 | $1,700.75 | 42.96% | $1,019.00 | $112.92 | 13 | 5 | 8 |
| BCE | $581.55 | $1,058.61 | $1,644.03 | 41.88% | $1,098.69 | $146.79 | 19 | 0 | 4 |
| BDE | $624.55 | $1,025.11 | $1,667.23 | 42.32% | $1,102.46 | $175.65 | 20 | 0 | 4 |
| CDE | $460.65 | $1,169.98 | $1,613.20 | 40.64% | $1,135.11 | $215.27 | 12 | 0 | 2 |
| ABCD | $490.46 | $1,222.61 | $1,720.37 | 42.98% | $1,005.40 | $102.26 | 14 | 5 | 11 |
| ABCE | $633.53 | $1,075.59 | $1,727.74 | 41.85% | $1,083.42 | $156.90 | 19 | 0 | 8 |
| ABDE | $639.79 | $1,021.66 | $1,692.01 | 42.22% | $1,101.15 | $173.32 | 20 | 0 | 4 |
| ACDE | $510.40 | $1,183.29 | $1,677.01 | 40.59% | $1,122.58 | $224.95 | 18 | 0 | 4 |
| BCDE | $588.74 | $1,070.28 | $1,659.24 | 42.21% | $1,121.95 | $149.61 | 18 | 0 | 6 |
| ABCDE | $648.30 | $1,085.97 | $1,753.47 | 42.21% | $1,105.32 | $160.02 | 20 | 0 | 9 |

## Daily timing variation and stress tests

The first four measures cover ten matched schedules with a random starting second from 0 to 19 each morning. The next five show dollar changes from 028 CD. Each execution stress uses paired starts at seconds 0, 5, 10 and 15. Slow allows five seconds for arrival. Strict requires twice the depth for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Omit best subtracts the strongest incremental week on each normal path before taking the median. Lower is the multiplicity-adjusted weekly bootstrap bound.

| Change | Random net | Random use | Random SD | Wins / 10 | Slow | Strict | Double | Omit best | Lower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 028 CD | $1,815.26 | 41.38% | $137.38 | - | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| Original | $1,592.35 | 42.19% | $246.38 | 0 | -$273.60 | -$334.72 | -$405.55 | -$484.64 | -$1,224.41 |
| Older only | $1,648.86 | 38.86% | $92.21 | 2 | -$220.27 | -$217.84 | -$137.38 | -$232.60 | -$855.82 |
| 028 AC | $1,673.05 | 43.28% | $155.58 | 1 | -$191.93 | -$150.68 | -$385.00 | -$296.58 | -$962.68 |
| 028 ACD | $1,729.78 | 43.02% | $124.14 | 2 | -$132.00 | -$82.60 | -$230.32 | -$167.11 | -$630.95 |
| 028 BCD | $1,726.01 | 42.17% | $187.32 | 4 | -$54.89 | $0.00 | -$88.79 | $0.00 | -$378.76 |
| Equal | $1,617.13 | 41.49% | $205.33 | 0 | -$178.87 | -$200.45 | -$250.40 | -$301.83 | -$730.37 |
| Raise older | $1,698.26 | 42.54% | $203.77 | 0 | -$135.64 | -$141.48 | -$199.39 | -$179.49 | -$595.36 |
| Trim scheduled | $1,670.35 | 40.60% | $142.78 | 0 | -$194.64 | -$193.95 | -$155.28 | -$220.58 | -$382.90 |
| Both sizes | $1,712.25 | 41.70% | $152.65 | 1 | -$129.53 | -$113.06 | -$124.07 | -$102.09 | -$262.15 |
| Caps only | $1,696.61 | 40.98% | $193.24 | 0 | -$156.10 | -$154.63 | -$154.73 | -$201.97 | -$530.29 |
| A | $1,810.11 | 41.37% | $141.71 | 1 | -$16.73 | -$20.40 | -$20.09 | -$34.12 | -$106.68 |
| B | $1,779.60 | 42.79% | $126.38 | 3 | -$55.28 | -$67.74 | -$113.60 | -$138.61 | -$574.03 |
| C | $1,678.46 | 41.23% | $156.23 | 0 | -$171.86 | -$146.37 | -$142.42 | -$161.51 | -$437.86 |
| D | $1,922.95 | 41.61% | $146.49 | 10 | $97.22 | $97.08 | $85.11 | $57.02 | -$72.55 |
| E | $1,634.95 | 40.64% | $129.23 | 2 | -$125.27 | -$116.84 | -$69.47 | -$221.89 | -$804.26 |
| AB | $1,789.64 | 42.73% | $122.82 | 4 | -$73.02 | -$85.49 | -$123.13 | -$138.29 | -$585.00 |
| AC | $1,671.36 | 41.24% | $165.56 | 0 | -$134.62 | -$105.74 | -$111.19 | -$156.53 | -$409.52 |
| AD | $1,916.97 | 41.59% | $151.49 | 10 | $85.84 | $79.81 | $68.35 | $38.06 | -$138.12 |
| AE | $1,648.46 | 40.60% | $127.46 | 2 | -$108.29 | -$103.50 | -$54.74 | -$213.32 | -$793.01 |
| BC | $1,675.80 | 42.55% | $153.47 | 1 | -$186.00 | -$170.88 | -$245.29 | -$289.28 | -$690.91 |
| BD | $1,917.43 | 43.10% | $126.58 | 7 | $68.10 | $56.25 | -$5.33 | -$18.56 | -$496.80 |
| BE | $1,707.91 | 42.11% | $62.05 | 2 | -$224.80 | -$250.32 | -$267.93 | -$241.23 | -$987.84 |
| CD | $1,815.64 | 41.58% | $167.51 | 4 | -$36.15 | -$27.76 | -$21.37 | -$57.19 | -$353.97 |
| CE | $1,619.43 | 40.47% | $140.25 | 1 | -$201.62 | -$202.46 | -$148.39 | -$285.22 | -$769.62 |
| DE | $1,650.86 | 40.79% | $142.52 | 3 | -$101.14 | -$88.52 | -$51.22 | -$206.35 | -$810.21 |
| ABC | $1,734.16 | 42.59% | $153.56 | 2 | -$115.05 | -$106.76 | -$170.51 | -$227.86 | -$683.03 |
| ABD | $1,924.62 | 43.01% | $127.78 | 7 | $48.53 | $36.75 | -$16.22 | -$20.55 | -$510.79 |
| ABE | $1,712.84 | 42.02% | $52.62 | 2 | -$243.26 | -$274.92 | -$282.41 | -$256.38 | -$976.57 |
| ACD | $1,776.88 | 41.56% | $172.01 | 4 | -$28.52 | -$14.99 | -$16.64 | -$65.52 | -$368.66 |
| ACE | $1,687.48 | 40.41% | $141.69 | 1 | -$135.00 | -$129.83 | -$73.67 | -$225.88 | -$736.47 |
| ADE | $1,676.28 | 40.76% | $139.60 | 4 | -$82.45 | -$69.98 | -$32.09 | -$196.84 | -$767.23 |
| BCD | $1,839.74 | 43.00% | $160.59 | 4 | -$41.27 | -$32.29 | -$109.17 | -$130.36 | -$618.80 |
| BCE | $1,729.59 | 41.92% | $81.36 | 2 | -$224.00 | -$246.18 | -$273.42 | -$281.22 | -$867.11 |
| BDE | $1,751.01 | 42.35% | $68.15 | 3 | -$189.08 | -$210.37 | -$241.54 | -$203.56 | -$941.11 |
| CDE | $1,663.98 | 40.71% | $160.27 | 1 | -$168.83 | -$162.82 | -$123.90 | -$266.27 | -$744.30 |
| ABCD | $1,860.84 | 43.00% | $158.69 | 4 | -$9.76 | -$4.14 | -$72.70 | -$109.46 | -$631.01 |
| ABCE | $1,796.36 | 41.86% | $91.97 | 5 | -$145.55 | -$161.47 | -$174.72 | -$213.83 | -$822.97 |
| ABDE | $1,755.01 | 42.26% | $59.22 | 3 | -$208.61 | -$229.76 | -$251.63 | -$215.44 | -$905.89 |
| ACDE | $1,736.70 | 40.67% | $160.74 | 4 | -$100.05 | -$84.54 | -$44.23 | -$203.00 | -$708.95 |
| BCDE | $1,762.40 | 42.26% | $90.84 | 3 | -$197.59 | -$234.93 | -$255.82 | -$258.77 | -$859.28 |
| ABCDE | $1,810.49 | 42.21% | $100.60 | 5 | -$112.17 | -$139.63 | -$147.61 | -$184.79 | -$788.28 |

## Activity and timing range

Pooled medians. A half trade or half day is the midpoint between two paths. Minimum and maximum show the range of net profits over all 20 fixed starts.

| Change | At 09:46:00 | Minimum | Maximum | Buys | Buy days | Active days | Overnight | Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 028 CD | $1,964.17 | $1,323.39 | $2,042.18 | 1324 | 336.5 | 487 | 32.05% | $3,311.27 |
| Original | $1,903.85 | $901.68 | $1,903.85 | 1329.5 | 337 | 487 | 32.40% | $3,342.65 |
| Older only | $1,610.67 | $1,394.38 | $1,770.60 | 1218.5 | 287 | 486 | 30.78% | $3,212.42 |
| 028 AC | $1,623.41 | $1,379.15 | $1,785.93 | 1396 | 354 | 487 | 33.01% | $3,387.02 |
| 028 ACD | $1,745.10 | $1,505.30 | $1,855.26 | 1376 | 350.5 | 487 | 32.96% | $3,368.94 |
| 028 BCD | $1,964.17 | $1,469.08 | $2,042.18 | 1354 | 343 | 487 | 32.55% | $3,342.52 |
| Equal | $1,833.09 | $1,089.65 | $1,833.09 | 1331.5 | 338 | 487 | 32.06% | $3,314.50 |
| Raise older | $1,945.12 | $1,127.31 | $1,945.12 | 1329.5 | 338 | 487 | 32.61% | $3,352.27 |
| Trim scheduled | $1,793.23 | $1,214.67 | $1,834.55 | 1331.5 | 338 | 487 | 31.62% | $3,279.58 |
| Both sizes | $1,828.25 | $1,284.14 | $1,949.28 | 1329.5 | 338 | 487 | 32.20% | $3,318.98 |
| Caps only | $1,932.80 | $1,231.18 | $1,932.80 | 1327 | 338 | 487 | 31.82% | $3,296.80 |
| A | $1,932.84 | $1,285.41 | $2,018.94 | 1321.5 | 336.5 | 487 | 32.04% | $3,309.59 |
| B | $1,938.02 | $1,499.59 | $1,938.02 | 1360 | 348 | 487 | 32.82% | $3,358.72 |
| C | $1,923.08 | $1,283.12 | $1,923.08 | 1325 | 337 | 487 | 32.01% | $3,304.55 |
| D | $2,055.23 | $1,396.32 | $2,118.43 | 1325 | 336.5 | 487 | 32.18% | $3,319.02 |
| E | $1,846.60 | $1,031.24 | $1,967.39 | 1275.5 | 317.5 | 486.5 | 31.62% | $3,276.21 |
| AB | $1,874.12 | $1,513.95 | $1,876.47 | 1360 | 348 | 487 | 32.78% | $3,356.62 |
| AC | $1,941.54 | $1,267.02 | $1,941.54 | 1322.5 | 337 | 487 | 32.00% | $3,304.42 |
| AD | $2,030.18 | $1,364.64 | $2,104.45 | 1322 | 336.5 | 487 | 32.16% | $3,317.47 |
| AE | $1,861.91 | $1,024.94 | $1,978.76 | 1274.5 | 317 | 486.5 | 31.61% | $3,273.66 |
| BC | $1,846.84 | $1,412.61 | $1,846.84 | 1364 | 348 | 487 | 32.70% | $3,348.74 |
| BD | $2,071.10 | $1,613.20 | $2,071.10 | 1363.5 | 348 | 487 | 32.98% | $3,371.11 |
| BE | $1,730.34 | $1,160.45 | $1,802.27 | 1320 | 327 | 487 | 32.47% | $3,333.30 |
| CD | $2,057.89 | $1,373.94 | $2,057.89 | 1325.5 | 337 | 487 | 32.18% | $3,316.85 |
| CE | $1,776.19 | $1,083.19 | $1,872.62 | 1277.5 | 318 | 486.5 | 31.57% | $3,270.15 |
| DE | $1,878.95 | $1,024.39 | $1,983.46 | 1276.5 | 317.5 | 486.5 | 31.71% | $3,280.77 |
| ABC | $1,868.13 | $1,461.24 | $1,868.13 | 1363.5 | 348 | 487 | 32.73% | $3,350.47 |
| ABD | $2,013.47 | $1,620.83 | $2,013.47 | 1362.5 | 348 | 487 | 32.93% | $3,368.32 |
| ABE | $1,698.03 | $1,173.24 | $1,797.99 | 1319.5 | 326.5 | 487 | 32.40% | $3,330.44 |
| ACD | $2,032.79 | $1,340.25 | $2,032.79 | 1323 | 337 | 487 | 32.17% | $3,316.46 |
| ACE | $1,852.75 | $1,123.40 | $1,941.27 | 1275.5 | 317.5 | 486.5 | 31.54% | $3,267.90 |
| ADE | $1,897.76 | $1,024.39 | $2,001.74 | 1275.5 | 317 | 486.5 | 31.70% | $3,279.24 |
| BCD | $1,995.06 | $1,544.32 | $2,000.24 | 1366 | 348 | 487 | 32.93% | $3,365.63 |
| BCE | $1,671.09 | $1,233.18 | $1,850.89 | 1324 | 328 | 487 | 32.38% | $3,324.32 |
| BDE | $1,771.34 | $1,189.57 | $1,833.05 | 1322 | 327 | 487 | 32.58% | $3,341.73 |
| CDE | $1,811.47 | $1,070.69 | $1,904.02 | 1278.5 | 318 | 486.5 | 31.71% | $3,277.96 |
| ABCD | $1,968.91 | $1,549.66 | $1,972.68 | 1365.5 | 348 | 487 | 32.93% | $3,367.02 |
| ABCE | $1,729.39 | $1,294.28 | $1,941.22 | 1323 | 328 | 487 | 32.37% | $3,322.32 |
| ABDE | $1,742.52 | $1,205.44 | $1,837.70 | 1321.5 | 326.5 | 487 | 32.52% | $3,339.76 |
| ACDE | $1,892.43 | $1,117.21 | $1,979.59 | 1276.5 | 317.5 | 486.5 | 31.69% | $3,276.98 |
| BCDE | $1,685.63 | $1,246.27 | $1,906.72 | 1325 | 328 | 487 | 32.54% | $3,336.64 |
| ABCDE | $1,749.42 | $1,311.54 | $2,006.30 | 1325 | 328 | 487 | 32.54% | $3,336.21 |

## Marginal effect of each change

Compare every subset without a given rule with the otherwise identical subset including it. The counts show how often adding the rule improved each measure across 16 such pairs. These comparisons reuse the same data. The final two columns give median changes across pairs.

| Rule | Net up | Use up | Drawdown down | Timing SD down | Random net up | Net change | Use change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 14 | 2 | 12 | 6 | 12 | $27.34 | -0.03 pp |
| B | 5 | 16 | 15 | 16 | 12 | -$29.40 | +1.46 pp |
| C | 3 | 1 | 1 | 13 | 7 | -$64.63 | -0.11 pp |
| D | 16 | 16 | 8 | 2 | 16 | $66.68 | +0.28 pp |
| E | 3 | 0 | 0 | 0 | 3 | -$63.41 | -0.82 pp |

## Reproduction and audit

Use the original snapshots through [028](FALLBACK_028.md). All three commands run offline from the project root.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/run_029.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_029.py
.\.venv\Scripts\python.exe -B scripts/experiments/diagnostic_029.py
```

Open `var/experiments/ql-cycle-029/report.html` to compare profit with utilization, timing, periods and benchmarks. The folder includes `summary.csv`, matched comparisons, individual paths, weekly changes, random schedules, event contributions, first-second ledgers, dated model coefficients, forecasts, manifest and decision files. No market data or trading configuration is included with the code.

The 42 portfolios span 20 fixed starts, 12 stress paths and ten random schedules each. The 1,764 runs were followed by 42 second-ten repeats without the execution and decision caches. Each repeated metric matched exactly. Seven controls matched study 028's saved paths on all 42 schedules. The post-score diagnostic adds 210 paths including 84 repeated control and D paths. Random schedules use seed 27028. The bootstrap uses seed 27027. See the [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) for fingerprints and the pre-score decision rules.
