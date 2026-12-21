# 027 · Can earnings trades tolerate a late start?

**Keep these changes in simulation.** No variant improved median profit in both years. The most promising pair, stable quotes plus the recent earnings environment (AB), raised pooled median profit from $1,393.49 to $1,435.07 and put about $202 more to work on an average morning. Its profit varied 32.5% less across fixed starts and median closing drawdown fell by $102. It won 3 of 20 starts in 2025 and 17 of 20 in 2026. A 2025-only selection would have retained the original. The result is exploratory.

## Why the answer changes with the clock

Study 026 earned **$1,903.85** on the original research account starting at exactly 09:46:00. That was the **best of the 20 seconds**. At 09:46:17 the same model earned $901.68. These are entire two-year paths, with the supplemental clock shifted every session, from January 2, 2025 through December 11, 2026.

- **AB gave up its advantage when delays varied daily.** It won 11 of 20 fixed starts and 2 of 10 random schedules. With daily variation, median profit was $1,362.79 against $1,592.35 for the original. Fixed-start paired gains turned into losses under five-second latency (−$106.31), strict fills (−$39.54), double execution allowance (−$184.57) and removing each path's best relative week (−$100.76).
- **A reduced variation the most.** Timing standard deviation fell from $264.08 to $114.32. Adding A reduced variation and raised use in all 16 comparisons that held the other switches fixed. It increased pooled median profit in only one. At second zero, A added 66 event buys that lost $264.62 after trade costs, missed 15 worth +$21.98 and lost another $13.41 on common buys. Two of the added trades, SNPS on September 9, 2025 and COO on September 9, 2026, lost $299.56 together. Concentration makes a blanket retry rule difficult to justify.
- **B earned the highest fixed-start median among the 31 variants.** It beat the original at zero of 20 starts in 2025 and all 20 in 2026. It reduced pooled median drawdown in every one of its 16 matched comparisons. Its standalone incremental profit held up under all three stresses, but its adjusted lower bound was −$382.91 and it won only four daily random schedules. An environment signal that reverses this sharply needs fresh observations.
- **C, D and E were weak.** C lowered drawdown in all 16 comparisons but raised median profit once. D gave a positive vote on 435 of 488 scheduled stock and date pairs. It increased use in all 16 comparisons and lowered median profit in every one. A flat $1,000 request across all events earned $1,403.67 versus D's $1,237.68, with higher timing variation. This size comparison also changes older event trades. E reduced profit and use and raised drawdown in every matched comparison. All five together lost to the original at every fixed start.
- **Omitting scheduled additions earned the most across fixed starts.** The older event portfolio earned $1,667.95, winning 18 of 20 starts and eight of ten daily random schedules. It used 38.89% of capital and had $1,148.88 drawdown. It earned more in 2025 and less in 2026. It sacrifices about $326 of morning exposure and had a very uncertain advantage. This is a useful benchmark for the next experiment.

### Next test

A beat the original on two of the first ten fixed starts and eight of the last ten. Its median paired difference went from −$147.41 to +$169.56. That split was observed after scoring. It does not justify a ten-second switch. On fresh dates, compare an immediate eligible order with a single monitored fallback only when the first check fails. Record scheduled and existing event orders separately. Keep the older portfolio without scheduled additions as a benchmark, and assess deployment only after observing actual timing and missed opportunities. No worker changes were made.

## How to read the comparison

The original is the study 026 Alpaca research account with weekly, insider, other existing trades, 024 event trades and 025 scheduled trades B and D. The letters below describe **new changes to that account**. The baseline uses up to $750 per event. Legacy omits the scheduled additions, Calendar replaces them with 025's deterministic calendar-only picks and Flat requests $1,000 per event. All four comparisons pay the same data bill.

| Change | Decision made with information then available |
|---|---|
| A · Stable quotes | Check the consolidated bid and ask each second through 09:46:55 ET. Require three consecutive eligible checks with asks within 0.1% and at least $1,000 displayed at each check. These may be samples of the same quote. Submit once at the first qualifying time. |
| B · Earnings environment | Measure the median stock opening gap minus SPY's gap for completed overnight earnings reports over 20 prior sessions. Require ten observations. Raise scheduled sizes when positive and trim when negative. |
| C · Insider conviction | For scheduled insider nominations, count four signals in the prior 90 calendar days. These are $500,000 total, CEO or CFO participation, repeat filings by a buyer and multiple buyers. Raise size for at least two. Trim weaker insider-only picks. |
| D · Peer surprises | Within the positive same-sector reactions used in study 025, add votes for EPS versus forecast and sales versus a seasonal estimate. Increase or trim the scheduled order according to the sign of the sum. Missing evidence abstains. |
| E · Opportunity ranking | Score the last 30 exits before today per strategy using return after costs. Count losses at 1.5 times their size and add ten zero returns. Subtract the current relative spread from the event score, then compare it with the average score of active weekly and insider strategies. Rank simultaneous events by this margin and increase or trim sizes. Existing positions stay open. |

B, C and D affect scheduled picks that were not already nominated by a 024 rule. A and E affect all event entries. Each sizing vote is $250, with combined targets limited to $500–$1,000. Cash and exposure constraints can reduce the actual order. Share one $10,000 account continuously between the two years, with $1,300 cash reserved, a $7,500 weekly-plus-event cap, a $3,000 event cap, up to four event sectors and one open event per sector. Weekly and insider clocks stay fixed. Their actual holdings can still change with available capital.

### Historical evidence

- Use the dated [Nasdaq calendar archive](https://github.com/wchen9/OhEarningsCal) and [025 eligibility rules](PORTFOLIO_025.md). The latest usable schedule was saved by 09:15 ET. The comparison uses the same eligible names and announcement windows as 025. A reporting peer had to rise at least one percentage point more than SPY on its completed reaction day within ten sessions.
- Across 488 scheduled stock and date pairs there were 4,199 peer observations, including repeated peers. EPS was usable in 3,341 observations. Some early calendar entries carried the prior year's EPS. Accept the first snapshot within seven days with a numeric percentage surprise reconciled to EPS and a nonzero forecast within 0.06 percentage points, available by the decision cutoff. Link the reaction session or preceding trading date and abstain on ambiguous matches. The forecast accompanying a reported result can have revisions.
- Use [SEC Companyfacts](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) for 432 issuers. Sales coverage was 1,708 observations, with 1,523 covering both measures. Use quarterly USD revenue filed before the trade date. Estimate sales from the same quarter last year multiplied by the previous quarter's year-over-year growth factor, all three inputs filed before the report. Vote outside ±1%. This proxy measures a different surprise from analyst consensus. Delayed filings, missing discrete fourth quarters and changes in accounting tags limit coverage.
- SEC insider history covers January 2025 through September 2026. Use original direct officer or director purchases of at least $100,000 per qualifying filing from study 008, excluding the filing day itself. The first 90 days have incomplete histories. Later unsupported dates get no new insider nominations. There were 138 scheduled insider nominations, 54 with at least two conviction signals, before trade constraints.

### Costs, timing and selection

Use the [026 quote replay and fee assumptions](BROKERS_026.md), including the $99 monthly data charge ($2,376 total), $80 modeled funding and withdrawal costs, date-dependent regulatory fees and 0.08% additional cost on each side. The account blocks SPY purchases. All results are in USD after modeled costs and before personal taxes. The previous 025 totals used a different cost and execution model.

At each start from 09:46:00 through 09:46:19 ET, study the entire history with that same start on every day. Without A there is one check. For events require a valid quote under five seconds old, a spread up to 0.2% and an ask within 1% of the opening price. Limit the purchase to the lower of 0.05% above the ask and 1% above the open, rounded down to cents. Orders expire at 09:47. Reserve capital and sector space for submitted orders through expiry. Check available depth for 100 ms after at least one second of latency. Exits use recorded bid depth. Historical quotes cannot establish queue priority, hidden liquidity or actual fills.

Morning use is the average cost of open positions after morning trades divided by $10,000. Overnight use is the equivalent after closing trades. Drawdown uses daily closing equity including the starting balance. Intraday declines can be larger. A buy is a filled allocation. An active day includes positions carried into the session. Yearly medians use the respective year of every continuous path and need not sum to the pooled median.

The [pre-score plan](../QUANTLAB_EXPERIMENT_LOG.md) required higher median profit and use, at least 20% lower profit standard deviation across fixed starts, at most 10% higher median drawdown and at least 15 paired wins in 20 starts in each year and overall. Select by 2025 alone, then check 2026. Both years have been examined in earlier research. The matched daily random schedules are an extra diagnostic. They do not change the selection rule.

## Fixed starts across all portfolios

Each number is a median across 20 paths unless specified. SD is the population standard deviation of profit across starts. The range shows the two extreme profits. Wins compare the candidate with the original on the same clock.

| Change | 2025 net | 2026 net | Pooled net | Use | Drawdown | SD | Lowest | Highest | Wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $218.49 | $1,174.90 | $1,393.49 | 42.15% | $1,098.37 | $264.08 | $901.68 | $1,903.85 | - |
| legacy | $602.22 | $1,054.81 | $1,667.95 | 38.89% | $1,148.88 | $122.76 | $1,394.38 | $1,770.60 | 18 |
| calendar | $39.61 | $996.07 | $938.21 | 43.05% | $1,341.76 | $316.69 | $421.00 | $1,571.69 | 0 |
| flat | $209.91 | $1,220.07 | $1,403.67 | 44.05% | $1,055.78 | $351.88 | $807.33 | $2,139.02 | 9 |
| A | $247.16 | $1,167.55 | $1,382.26 | 44.10% | $1,052.12 | $114.32 | $1,222.60 | $1,646.63 | 10 |
| B | $84.67 | $1,346.38 | $1,465.01 | 42.26% | $990.83 | $249.21 | $982.53 | $1,943.04 | 15 |
| C | $177.06 | $1,136.29 | $1,301.63 | 42.18% | $1,049.87 | $261.40 | $817.81 | $1,811.52 | 0 |
| D | $202.95 | $1,041.49 | $1,237.68 | 42.89% | $1,106.23 | $337.39 | $673.60 | $1,924.33 | 4 |
| E | $265.47 | $934.06 | $1,305.01 | 41.08% | $1,193.75 | $265.16 | $795.18 | $1,675.63 | 4 |
| AB | $104.89 | $1,340.66 | $1,435.07 | 44.17% | $996.37 | $178.38 | $1,195.95 | $1,793.26 | 11 |
| AC | $218.67 | $1,116.24 | $1,308.23 | 44.09% | $1,026.28 | $126.86 | $1,135.46 | $1,589.66 | 7 |
| AD | $186.80 | $1,038.71 | $1,177.91 | 44.89% | $1,061.21 | $172.16 | $962.50 | $1,598.64 | 3 |
| AE | $259.41 | $910.01 | $1,154.02 | 42.91% | $1,220.36 | $162.09 | $841.54 | $1,547.42 | 2 |
| BC | $7.76 | $1,315.64 | $1,384.85 | 42.26% | $987.94 | $231.34 | $899.03 | $1,792.35 | 3 |
| BD | $127.55 | $1,229.59 | $1,373.23 | 42.63% | $1,037.55 | $286.83 | $846.24 | $1,984.21 | 5 |
| BE | $137.81 | $1,101.19 | $1,243.86 | 41.52% | $1,115.22 | $218.79 | $880.64 | $1,612.11 | 1 |
| CD | $147.93 | $1,037.35 | $1,180.01 | 42.80% | $1,067.45 | $338.46 | $659.59 | $1,907.89 | 3 |
| CE | $244.08 | $926.78 | $1,298.52 | 41.23% | $1,163.07 | $275.61 | $742.22 | $1,683.35 | 1 |
| DE | $177.31 | $834.82 | $1,104.50 | 41.81% | $1,171.06 | $269.11 | $662.57 | $1,464.12 | 0 |
| ABC | $24.80 | $1,331.08 | $1,320.00 | 44.15% | $993.49 | $162.93 | $1,083.07 | $1,628.62 | 7 |
| ABD | $107.13 | $1,209.68 | $1,294.24 | 44.59% | $1,010.25 | $186.00 | $1,083.07 | $1,748.12 | 8 |
| ABE | $154.01 | $1,041.19 | $1,155.82 | 43.51% | $1,131.82 | $137.93 | $1,002.42 | $1,486.08 | 4 |
| ACD | $162.53 | $1,047.24 | $1,171.95 | 44.81% | $1,025.34 | $172.33 | $969.97 | $1,563.86 | 4 |
| ACE | $237.58 | $906.28 | $1,143.71 | 43.15% | $1,200.48 | $146.56 | $863.37 | $1,483.43 | 2 |
| ADE | $144.16 | $822.26 | $960.69 | 43.87% | $1,186.64 | $156.85 | $694.21 | $1,331.79 | 0 |
| BCD | $84.25 | $1,237.34 | $1,337.15 | 42.65% | $1,031.79 | $279.89 | $838.35 | $1,939.88 | 3 |
| BCE | $142.18 | $1,032.87 | $1,201.58 | 41.52% | $1,103.35 | $237.32 | $825.24 | $1,588.47 | 0 |
| BDE | $111.07 | $1,069.72 | $1,126.83 | 42.07% | $1,102.25 | $263.48 | $820.88 | $1,650.94 | 1 |
| CDE | $171.70 | $765.85 | $1,062.33 | 41.86% | $1,157.82 | $284.55 | $590.44 | $1,496.13 | 0 |
| ABCD | $66.52 | $1,243.66 | $1,295.85 | 44.60% | $1,001.31 | $178.68 | $1,056.77 | $1,694.11 | 8 |
| ABCE | $174.08 | $993.52 | $1,141.20 | 43.52% | $1,116.63 | $142.61 | $958.94 | $1,448.62 | 3 |
| ABDE | $83.61 | $926.41 | $1,000.44 | 44.15% | $1,166.02 | $204.57 | $626.30 | $1,408.45 | 0 |
| ACDE | $145.73 | $775.69 | $916.76 | 43.88% | $1,168.63 | $164.88 | $657.30 | $1,302.03 | 0 |
| BCDE | $33.67 | $1,051.47 | $1,053.72 | 42.09% | $1,084.07 | $267.88 | $740.41 | $1,591.21 | 1 |
| ABCDE | -$38.97 | $946.24 | $938.30 | 44.14% | $1,139.20 | $181.60 | $598.62 | $1,256.36 | 0 |

## Execution and concentration checks

The first five columns after the label show dollar differences against the original. Each stress uses matched starts at seconds 0, 5, 10 and 15. Slow adds four seconds to the normal delay. Strict requires twice the depth for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Omit best subtracts the strongest incremental week separately on each path before taking the median. Lower is the 0.05/31 quantile from 5,000 circular four-week block resamples of weekly differences averaged across the 20 starts. These are exploratory checks on dependent histories.

The last four columns use ten additional daily random schedules. Each day starts at a uniformly drawn second from 0 to 19. Each portfolio gets exactly the same ten schedules.

| Change | Slow | Strict | Double | Omit best | Lower | Random net | Random use | Random SD | Wins / 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 | $1,592.35 | 42.19% | $246.38 | - |
| legacy | $53.34 | $116.88 | $268.16 | $72.18 | -$1,203.28 | $1,648.86 | 38.86% | $92.21 | 8 |
| calendar | -$253.53 | -$409.62 | -$368.12 | -$567.39 | -$1,652.17 | $867.60 | 43.04% | $330.26 | 0 |
| flat | $51.06 | $49.79 | -$40.68 | -$79.34 | -$481.67 | $1,613.16 | 44.06% | $334.16 | 5 |
| A | -$100.23 | -$49.48 | -$226.07 | -$142.98 | -$816.29 | $1,358.69 | 44.10% | $158.01 | 2 |
| B | $52.05 | $36.58 | $39.40 | $13.59 | -$382.91 | $1,562.74 | 42.29% | $265.83 | 4 |
| C | -$89.14 | -$33.83 | -$67.77 | -$121.98 | -$371.81 | $1,518.65 | 42.19% | $239.15 | 0 |
| D | -$126.13 | -$87.81 | -$165.14 | -$233.46 | -$605.00 | $1,449.41 | 42.94% | $319.98 | 2 |
| E | -$347.53 | -$294.78 | -$132.04 | -$200.72 | -$562.47 | $1,373.70 | 41.16% | $242.47 | 2 |
| AB | -$106.31 | -$39.54 | -$184.57 | -$100.76 | -$798.39 | $1,362.79 | 44.17% | $137.74 | 2 |
| AC | -$176.79 | -$127.04 | -$300.77 | -$193.15 | -$886.59 | $1,299.56 | 44.09% | $168.34 | 2 |
| AD | -$221.08 | -$253.60 | -$416.99 | -$347.16 | -$1,165.16 | $1,143.21 | 44.90% | $168.55 | 2 |
| AE | -$369.34 | -$270.44 | -$340.10 | -$326.98 | -$1,196.79 | $1,074.92 | 42.86% | $128.63 | 1 |
| BC | -$50.83 | -$51.12 | -$60.60 | -$80.08 | -$474.54 | $1,444.70 | 42.29% | $262.04 | 1 |
| BD | -$24.04 | -$8.70 | -$29.58 | -$57.85 | -$298.66 | $1,555.78 | 42.67% | $298.29 | 3 |
| BE | -$393.38 | -$372.36 | -$294.09 | -$224.45 | -$567.55 | $1,321.20 | 41.65% | $264.49 | 2 |
| CD | -$187.23 | -$145.92 | -$201.91 | -$268.94 | -$649.40 | $1,433.53 | 42.86% | $322.06 | 2 |
| CE | -$364.57 | -$306.75 | -$97.28 | -$222.71 | -$537.81 | $1,334.80 | 41.31% | $253.15 | 2 |
| DE | -$546.37 | -$446.93 | -$474.36 | -$407.66 | -$748.47 | $1,248.44 | 41.91% | $296.98 | 1 |
| ABC | -$202.35 | -$116.86 | -$296.71 | -$204.17 | -$904.25 | $1,270.68 | 44.16% | $144.43 | 2 |
| ABD | -$127.73 | -$132.01 | -$266.10 | -$209.54 | -$928.11 | $1,259.93 | 44.60% | $157.31 | 2 |
| ABE | -$382.35 | -$228.17 | -$458.31 | -$321.75 | -$1,157.08 | $1,076.37 | 43.50% | $139.69 | 1 |
| ACD | -$245.19 | -$258.59 | -$433.32 | -$361.88 | -$1,195.65 | $1,156.99 | 44.82% | $174.81 | 2 |
| ACE | -$387.54 | -$218.28 | -$376.20 | -$377.86 | -$1,214.02 | $1,076.35 | 43.09% | $143.64 | 1 |
| ADE | -$551.05 | -$439.16 | -$627.79 | -$535.23 | -$1,404.97 | $912.97 | 43.83% | $172.10 | 1 |
| BCD | -$58.05 | -$5.17 | -$56.59 | -$82.12 | -$397.31 | $1,496.31 | 42.68% | $290.94 | 2 |
| BCE | -$435.84 | -$402.85 | -$311.86 | -$268.25 | -$608.60 | $1,285.64 | 41.68% | $263.84 | 1 |
| BDE | -$417.44 | -$372.93 | -$411.93 | -$304.14 | -$699.62 | $1,298.97 | 42.21% | $347.64 | 0 |
| CDE | -$611.57 | -$490.21 | -$539.16 | -$482.13 | -$875.81 | $1,170.71 | 41.97% | $294.17 | 0 |
| ABCD | -$171.09 | -$123.76 | -$307.55 | -$236.15 | -$982.96 | $1,251.29 | 44.61% | $158.36 | 2 |
| ABCE | -$422.21 | -$220.66 | -$480.22 | -$339.69 | -$1,165.32 | $1,075.86 | 43.50% | $126.98 | 1 |
| ABDE | -$496.45 | -$363.62 | -$549.05 | -$509.66 | -$1,327.66 | $909.40 | 44.12% | $156.85 | 1 |
| ACDE | -$618.08 | -$460.88 | -$691.18 | -$594.96 | -$1,461.92 | $856.18 | 43.85% | $159.40 | 1 |
| BCDE | -$484.25 | -$443.52 | -$406.84 | -$358.10 | -$784.29 | $1,229.53 | 42.19% | $361.89 | 0 |
| ABCDE | -$572.28 | -$386.34 | -$700.31 | -$587.74 | -$1,405.41 | $849.76 | 44.12% | $160.12 | 1 |

## Trade activity and costs

Pooled medians. A half trade or day indicates a midpoint between the two middle paths. First second refers to 09:46:00 ET.

| Change | First second net | Buys | Buy days | Active days | Overnight | Costs | 2025 wins | 2026 wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $1,903.85 | 1329.5 | 337 | 487 | 32.40% | $3,342.65 | 0 | 0 |
| legacy | $1,610.67 | 1218.5 | 287 | 486 | 30.78% | $3,212.42 | 20 | 4 |
| calendar | $1,571.69 | 1362 | 356 | 487 | 32.85% | $3,378.82 | 1 | 6 |
| flat | $2,139.02 | 1322.5 | 335.5 | 487 | 33.38% | $3,414.92 | 9 | 12 |
| A | $1,603.84 | 1394.5 | 353 | 487 | 33.39% | $3,418.61 | 13 | 7 |
| B | $1,943.04 | 1330 | 337 | 487 | 32.46% | $3,346.22 | 0 | 20 |
| C | $1,811.52 | 1329 | 337 | 487 | 32.42% | $3,343.44 | 4 | 2 |
| D | $1,924.33 | 1329 | 337 | 487 | 32.77% | $3,371.88 | 7 | 1 |
| E | $1,577.08 | 1329 | 336.5 | 487 | 31.84% | $3,302.57 | 12 | 1 |
| AB | $1,728.39 | 1395.5 | 353.5 | 487 | 33.43% | $3,421.86 | 3 | 17 |
| AC | $1,521.03 | 1394 | 352.5 | 487 | 33.39% | $3,417.68 | 13 | 4 |
| AD | $1,546.39 | 1393 | 352 | 487 | 33.78% | $3,450.19 | 7 | 2 |
| AE | $1,547.42 | 1392.5 | 353 | 487 | 32.79% | $3,372.03 | 12 | 2 |
| BC | $1,792.35 | 1329 | 336.5 | 487 | 32.46% | $3,345.63 | 0 | 20 |
| BD | $1,984.21 | 1329.5 | 337 | 487 | 32.64% | $3,360.86 | 1 | 20 |
| BE | $1,499.80 | 1330 | 338 | 487 | 32.05% | $3,320.46 | 6 | 5 |
| CD | $1,907.89 | 1328.5 | 336.5 | 487 | 32.73% | $3,368.31 | 5 | 2 |
| CE | $1,556.21 | 1329 | 336.5 | 487 | 31.92% | $3,308.54 | 11 | 1 |
| DE | $1,397.73 | 1328 | 336.5 | 487 | 32.20% | $3,331.33 | 8 | 0 |
| ABC | $1,577.40 | 1395 | 353 | 487 | 33.42% | $3,420.50 | 1 | 17 |
| ABD | $1,700.83 | 1394.5 | 353 | 487 | 33.64% | $3,438.09 | 4 | 11 |
| ABE | $1,486.08 | 1393.5 | 353 | 487 | 33.09% | $3,395.15 | 9 | 2 |
| ACD | $1,509.22 | 1393 | 352 | 487 | 33.75% | $3,446.94 | 7 | 3 |
| ACE | $1,483.43 | 1392.5 | 352.5 | 487 | 32.91% | $3,381.51 | 10 | 2 |
| ADE | $1,331.79 | 1391.5 | 352.5 | 487 | 33.27% | $3,410.88 | 7 | 2 |
| BCD | $1,939.88 | 1329.5 | 336.5 | 487 | 32.66% | $3,361.88 | 0 | 20 |
| BCE | $1,446.93 | 1330 | 337 | 487 | 32.06% | $3,320.69 | 7 | 2 |
| BDE | $1,466.32 | 1327.5 | 336.5 | 487 | 32.33% | $3,341.72 | 7 | 4 |
| CDE | $1,231.74 | 1328 | 336 | 487 | 32.22% | $3,333.95 | 7 | 0 |
| ABCD | $1,622.72 | 1394 | 352 | 487 | 33.65% | $3,438.25 | 2 | 12 |
| ABCE | $1,448.62 | 1393.5 | 353 | 487 | 33.10% | $3,395.74 | 9 | 2 |
| ABDE | $1,408.45 | 1389 | 353 | 487 | 33.40% | $3,422.81 | 6 | 2 |
| ACDE | $1,302.03 | 1389 | 352 | 487 | 33.26% | $3,410.69 | 7 | 0 |
| BCDE | $1,307.49 | 1327.5 | 336 | 487 | 32.34% | $3,342.31 | 3 | 3 |
| ABCDE | $1,256.36 | 1389 | 352 | 487 | 33.39% | $3,422.30 | 3 | 2 |

## Reproduction

Use the original local snapshots through [026](BROKERS_026.md), including the bare [025 calendar archive](PORTFOLIO_025.md). Run from the repository root. Only the first command needs public SEC access if the revenue cache is missing. Use the existing SEC contact configuration. Later data revisions may require the original snapshots to reproduce the hashes.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/facts_027.py
.\.venv\Scripts\python.exe -B scripts/experiments/signals_027.py
.\.venv\Scripts\python.exe -B scripts/experiments/timing_027.py
.\.venv\Scripts\python.exe -B scripts/experiments/jitter_027.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_027.py
.\.venv\Scripts\python.exe -B scripts/experiments/report_027.py
```

Open `var/experiments/ql-cycle-027/confirmed/report.html` for the interactive comparison. The same directory contains `summary.csv` with the full annual and pooled measures, path-level metrics, weekly contributions, the first-second daily balances and ledgers, dated inputs and fingerprints. The original, calendar, legacy and flat controls are excluded from the 31-way selection. The daily random schedule uses seed 27028. The weekly bootstrap uses seed 27027. No app, paper or deployment dependency imports this study.
