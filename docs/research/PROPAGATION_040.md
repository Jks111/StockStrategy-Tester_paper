# 040 · Do earnings signals travel between stocks?

[Issue 13](https://github.com/Jks111/StockStrategy-Tester_paper/issues/13) records this simulation. The primary comparison is the [032 shadow portfolio](RISK_032.md). A second benchmark buys the simplest eligible industry peer using the same universe, dates, costs and budget as the new rules. The letters below belong to 040.

## Findings

**Keep the control and evaluate the simple peer on fresh dates.** All 31 alternatives increased average utilization. Ten earned more after costs. Only C, BC, CD and BCD passed the return, utilization and drawdown conditions in each year and pooled. None passed all stress and concentration checks. The simple peer benchmark beat all 31 alternatives on pooled net profit.

- BC and BCD tied at $3,466.59 versus $3,415.97 for control. BC gained $50.61 by subtraction of unrounded medians, used 51.97% versus 50.90% and had $1,416.73 closing drawdown versus $1,411.29. The $56.52 median paired gain became a $37.15 loss after removing the strongest incremental week. That week ended August 7, 2026 at all four offsets. At zero offset a $600 Intel trade following semiconductor earnings earned $93.20. The archived reporter result and both SIP windows were checked. This does not establish that the earnings caused the move.
- The 2025 selection BCDE improved on control by $83.30 in 2025 and lagged by $115.92 in 2026. All five produced $3,381.64 with 53.33% invested and $1,456.26 closing drawdown. Their zero-offset improvement was $82.83 but only one of four offsets beat control.
- A lowered pooled net in all 16 matched comparisons. B raised it in all 16 but the standalone result depended on the same August week. At zero offset B had 10 winners among 26 added fills for $32.79 direct profit. The largest trade earned more than that entire contribution.
- C raised pooled net in all 16 comparisons against configurations without C. That adds a peer strategy to the portfolio. When compared directly with executing the same names at 10 a.m., adaptive timing lost $48.88. D filled five times at zero offset, too few for a reliable conclusion. E helped all 16 comparisons in 2025 and hurt all 16 in 2026.
- Control had about 1,086 buys on 328 buying days, 487 active sessions and 39.64% overnight exposure. BC had about 1,134 buys on 336 buying days, 487 active sessions and 40.20% overnight exposure. The simple peer had 1,120 buys on 333 buying days, 487 active sessions and 40.06% overnight exposure. Respective total modeled costs were $3,452.90, $3,495.81 and $3,484.79. Fills count entry allocations, so several can refer to the same ticker.

### Simple peer comparison

| Period | Control net | Peer net | Peer drawdown | Peer use |
|---|---:|---:|---:|---:|
| 2025 | 673.34 | 703.10 | 1,431.45 | 54.18% |
| 2026 | 2,749.42 | 2,786.48 | 1,235.41 | 49.17% |
| Pooled | 3,415.97 | 3,486.43 | 1,431.45 | 51.70% |

The peer entry rule was fixed as a separate comparator. Study 039 split peers from named links after selecting nominations. This study validated the wider issuer universe first and ranked peers directly. The resulting 187 candidates differ from 039’s 161. Both studies reuse the same dates. At the first offset 34 peer orders filled, including 20 winners. Their own $108.11 profit translated to $103.73 of account-level gain.

### Paired gains against control

Each cell compares matching timing offsets before taking the median. This differs from subtracting independently calculated medians. Negative numbers favor the control. The intervals refer to pooled base gains. The adjusted lower bound uses the 31-rule comparison count, also shown for context on the separate benchmark.

| Rules | Base | Slow | Strict | Double | Drop best week | Paired 95% range | Adjusted lower |
|---|---:|---:|---:|---:|---:|---|---:|
| A | -75.73 | -95.69 | -78.71 | -95.02 | -105.33 | -326.45 to 122.32 | -454.92 |
| B | 29.89 | 35.18 | 39.18 | 13.16 | -63.78 | -247.93 to 328.63 | -387.54 |
| C | 30.22 | 52.78 | 26.78 | -0.52 | -3.14 | -81.46 to 147.48 | -142.28 |
| D | -6.50 | -6.39 | -10.98 | -11.33 | -11.35 | -29.25 to 12.47 | -41.47 |
| E | -106.17 | -86.06 | -104.84 | -159.04 | -142.04 | -376.45 to 101.82 | -519.01 |
| AB | 28.31 | 6.69 | 18.02 | -11.96 | -65.43 | -284.06 to 359.39 | -435.09 |
| BC | 56.52 | 54.43 | 58.30 | 12.93 | -37.15 | -270.54 to 377.98 | -444.14 |
| BCD | 56.52 | 54.43 | 58.30 | 12.93 | -37.15 | -270.54 to 377.98 | -444.14 |
| BCDE | -25.84 | 16.68 | 2.32 | -109.74 | -119.51 | -443.25 to 337.49 | -678.53 |
| ABCDE | -26.03 | 48.83 | 28.26 | -110.74 | -119.70 | -369.39 to 312.09 | -569.39 |
| Simple peer | 70.46 | 82.47 | 74.50 | 39.91 | 37.10 | -43.17 to 194.86 | -102.92 |

The simple peer meets the same economic thresholds as the grid and has positive paired gains in every tested scenario and offset. Its interval still includes losses. Its $70.46 gain across 488 sessions would disappear with a modest incremental data expense. Freeze the 10 a.m. rule for a prospective simulation, recording the qualified reporter, contemporaneous EPS evidence, unfilled limits and both portfolio outcomes before any revision. No paper changes.

## Signal construction

Recheck all 17,482 matched rows from [039](INFORMATION_039.md) in the exact Nasdaq calendar commits available by 9:15 a.m. Eastern on each decision day. Require the results format, positive original and contemporaneous forecasts, a beat of at least 3% against each, and a published percentage surprise consistent with the EPS calculation within 0.011 percentage points. For premarket announcements require an original forecast snapshot strictly before 4 a.m. Eastern. The archived results window allows at most three sessions after the report. Drop failed validations, including interim rows carrying last year's EPS. This leaves 7,830 qualifying results across all companies before the membership, liquidity and reaction filters.

Use prior-session membership and $100 million minimum median daily dollar volume across 20 sessions. A reporter must have beaten SPY from the pre-release close through the close before entry. Eligible recipients lagged the reporter but trailed SPY by at most two percentage points. Exclude stocks in that day's matched reporting batch. The **simple peer** buys the same GICS sub-industry candidate with the largest reaction gap. The source and beneficiary are distinct. These are industry proxies. No assumption of a documented customer relationship is needed.

1. **A · Learned network.** Estimate each directed pair on the 126 sessions ending at the pre-release close. After each prior session where the source beat SPY by more than one percentage point, measure the target’s next-session excess return. Require four completed observations, clip returns to ±5% and shrink toward zero by adding six zero observations. Take the highest positive estimate among eligible same-industry pairs, using the reaction gap to break ties. This uses historical price shocks to learn direction and verified earnings to trigger a trade. It does not require the prior shocks to be earnings releases. The selected links had a median 29 observations.
2. **B · Multiple confirmations.** Require at least two distinct positive reporters in the same sub-industry in the current and prior four sessions. Rank by count then gap. The latest qualifying report from each ticker counts once. Only nine day and ticker combinations coincided with A.
3. **C · Adaptive timing.** Use the simple peer names. Compare 10 a.m., noon and 10 a.m. one or two sessions later. Keep the original exit date. Only completed observations strictly before the signal can train the decision. Measure historical price discounts relative to 10 a.m. from 30-minute bar opens, capped at ±5%. Use up to 20 prior observations for each delay, requiring three from the sub-industry or falling back to six from the sector. Wait for the best average discount above 10 basis points. Otherwise enter at 10 a.m. Of 187 plans, 143 retained 10 a.m., 20 waited until noon and 24 moved to a later session. Quotes govern actual fills.
4. **D · Beneficiary options.** On the simple peer candidate use prior-session calls and puts at three near-money $5 strikes around its raw closing price, with the first standard third-Friday expiry at least ten calendar days away. Compare identical contracts over the preceding ten sessions. Require both sides on the observation day and at least six historical sessions. Total volume must be at least 1.5 times the valid-day average and calls must exceed puts. Coverage was 142 of 187. Missing strikes, holiday expirations and thin activity limit coverage. Volume is unsigned and cannot distinguish opening buys from sales. The portfolio only buys stocks.
5. **E · Cross-industry transmission.** Search outside the reporter’s entire sector, requiring pre-release daily excess-return correlation above 0.20 and a positive A estimate. Rank as in A. This is a statistical link and can reflect shared economic exposures.

Research motivation comes from work on [earnings information transfer](https://www.sciencedirect.com/science/article/pii/016541019290004L), [option volume](https://www.nber.org/papers/w10925) and [cross-industry predictability](https://onlinelibrary.wiley.com/doi/10.1111/j.1540-6261.2010.01578.x). This study uses its own rules and data. In particular, it does not observe the signed opening transactions in the option volume literature.

## Execution and decision rules

January 2, 2025 through December 11, 2026 covers 488 sessions. One continuous $10,000 account per path keeps the original $1,300 reserve, $7,500 weekly and rotation ceiling, $900 shared recovery allocation, $300 Friday sleeve and $2,000 ticker limit. Existing morning decisions run first. Supplemental entries target up to $600 each toward $6,500 invested including reservations, stopping below $150 of room. The original strategies can invest more. Combine by time then A through E priority with one attempt per stock per day. D can repeat a simple peer pick, so it only contributes a separate order in a combination when the earlier rules leave it available. Skip occupied, blocked or unclassified names.

Require fresh consolidated offers with displayed size, spread at most 20 basis points, and an ask within 1% of the opening price. Cap purchases at the lower of five basis points over ask and 1% over open. Expire after one minute. Sell against displayed bids 15 minutes before the close up to two sessions after the initial signal within the week. Keep original weekly IEX decisions and the five-minute entry window. Include regulatory costs, 8 basis points per side, $99 monthly data and $80 total funding. There is no incremental purchased data subscription charge.

Test 31 nonempty subsets, control and simple peer at four supplemental timing offsets (0, 5, 10 and 15 seconds) in each of four scenarios. Baseline uses one second of routing and 100 ms confirmation. Separately test five seconds, twice the depth with 500 ms confirmation, and 16 basis points per side. Require higher median net profit and mean invested cost as a share of starting capital, and maximum closing drawdown within 110% of control, each year and pooled. Require positive median paired pooled gains at base, in each stress and after removing the strongest incremental week per offset. Select on 2025 eligible median net, then inspect 2026 without resetting capital. Use the 038 paired four-week circular block bootstrap with 10,000 samples and seed 3801, reporting a one-sided 5% lower bound adjusted for 31 comparisons.

This is exploratory. Both years have been examined repeatedly, the four offsets share dates, and statistical adjustments do not correct for previous research. There is no untouched holdout. Annual industry maps, publication delays, stale or missing quotes, fractional execution and corporate actions can affect results. Exposure is a daily cost snapshot before afternoon exits. Closing drawdown misses some intraday losses.

## Full grid

Medians across four supplemental offsets, in USD. Costs are rounded to whole dollars. DD is maximum closing drawdown. Entries count filled purchases. Active counts sessions with exposure or new entries. Use is the mean daily snapshot. Annual medians need not sum to the pooled median.

| Rules | 2025 net | DD | Use | 2026 net | DD | Use | Pooled net | DD | Use | Entries | Active | Costs | Screen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| control | 673.34 | 1411.29 | 53.18% | 2749.42 | 1253.51 | 48.63% | 3415.97 | 1411.29 | 50.90% | 1085.5 | 487 | 3453 | Reference |
| A | 655.28 | 1402.49 | 54.02% | 2679.56 | 1275.87 | 49.37% | 3307.27 | 1402.49 | 51.71% | 1112.5 | 487 | 3479 | Fail |
| B | 658.36 | 1405.21 | 53.60% | 2779.77 | 1144.91 | 49.17% | 3449.98 | 1405.21 | 51.40% | 1108 | 487 | 3472 | Fail |
| C | 686.89 | 1431.45 | 54.17% | 2768.72 | 1240.24 | 49.13% | 3437.55 | 1431.45 | 51.68% | 1121 | 487 | 3486 | Fail |
| D | 659.39 | 1426.36 | 53.31% | 2753.43 | 1249.51 | 48.63% | 3414.69 | 1426.36 | 50.99% | 1089.5 | 487 | 3456 | Fail |
| E | 717.29 | 1458.57 | 54.27% | 2575.73 | 1302.43 | 49.63% | 3309.81 | 1458.57 | 51.93% | 1124.5 | 487 | 3489 | Fail |
| AB | 643.78 | 1391.93 | 54.34% | 2782.45 | 1156.80 | 49.80% | 3437.22 | 1391.93 | 52.10% | 1132 | 487 | 3495 | Fail |
| AC | 662.23 | 1432.38 | 54.69% | 2721.67 | 1251.68 | 49.77% | 3329.08 | 1432.38 | 52.28% | 1140.5 | 487 | 3503 | Fail |
| AD | 654.03 | 1413.53 | 54.14% | 2679.56 | 1275.87 | 49.37% | 3304.18 | 1413.53 | 51.79% | 1116 | 487 | 3482 | Fail |
| AE | 691.50 | 1449.68 | 55.04% | 2497.19 | 1324.78 | 50.33% | 3187.83 | 1449.68 | 52.64% | 1150.5 | 487 | 3512 | Fail |
| BC | 696.60 | 1416.73 | 54.35% | 2769.99 | 1145.45 | 49.54% | 3466.59 | 1416.73 | 51.97% | 1133.5 | 487 | 3496 | Fail |
| BD | 661.17 | 1413.25 | 53.70% | 2783.78 | 1140.90 | 49.17% | 3458.67 | 1413.25 | 51.48% | 1110.5 | 487 | 3475 | Fail |
| BE | 712.67 | 1448.49 | 54.64% | 2640.96 | 1152.70 | 50.06% | 3359.45 | 1448.49 | 52.37% | 1145 | 487 | 3506 | Fail |
| CD | 686.89 | 1431.45 | 54.17% | 2768.72 | 1240.24 | 49.13% | 3437.55 | 1431.45 | 51.68% | 1121 | 487 | 3486 | Fail |
| CE | 745.18 | 1479.28 | 55.10% | 2593.57 | 1289.15 | 50.16% | 3332.37 | 1479.28 | 52.65% | 1156 | 487 | 3517 | Fail |
| DE | 701.86 | 1474.84 | 54.40% | 2579.73 | 1298.42 | 49.63% | 3307.87 | 1474.84 | 52.01% | 1128.5 | 487 | 3492 | Fail |
| ABC | 669.70 | 1417.64 | 54.86% | 2799.60 | 1148.74 | 50.06% | 3458.64 | 1417.64 | 52.51% | 1151 | 487 | 3512 | Fail |
| ABD | 644.73 | 1401.72 | 54.43% | 2782.45 | 1156.80 | 49.80% | 3440.59 | 1401.72 | 52.16% | 1134 | 487 | 3496 | Fail |
| ABE | 691.83 | 1435.07 | 55.26% | 2646.36 | 1175.06 | 50.64% | 3348.56 | 1435.07 | 52.96% | 1167 | 487 | 3524 | Fail |
| ACD | 662.23 | 1432.38 | 54.69% | 2721.67 | 1251.68 | 49.77% | 3329.08 | 1432.38 | 52.28% | 1140.5 | 487 | 3503 | Fail |
| ACE | 716.21 | 1480.09 | 55.57% | 2561.99 | 1300.60 | 50.72% | 3232.44 | 1480.09 | 53.11% | 1173.5 | 487 | 3533 | Fail |
| ADE | 689.72 | 1460.54 | 55.14% | 2497.19 | 1324.78 | 50.33% | 3190.51 | 1460.54 | 52.70% | 1152.5 | 487 | 3514 | Fail |
| BCD | 696.60 | 1416.73 | 54.35% | 2769.99 | 1145.45 | 49.54% | 3466.59 | 1416.73 | 51.97% | 1133.5 | 487 | 3496 | Fail |
| BCE | 756.63 | 1455.35 | 55.32% | 2633.50 | 1154.15 | 50.45% | 3390.13 | 1455.35 | 52.91% | 1166 | 487 | 3525 | Fail |
| BDE | 716.23 | 1457.59 | 54.74% | 2644.97 | 1148.70 | 50.06% | 3369.36 | 1457.59 | 52.43% | 1146.5 | 487 | 3507 | Fail |
| CDE | 745.18 | 1479.28 | 55.10% | 2593.57 | 1289.15 | 50.16% | 3332.37 | 1479.28 | 52.65% | 1156 | 487 | 3517 | Fail |
| ABCD | 669.70 | 1417.64 | 54.86% | 2799.60 | 1148.74 | 50.06% | 3458.64 | 1417.64 | 52.51% | 1151 | 487 | 3512 | Fail |
| ABCE | 723.06 | 1456.26 | 55.73% | 2662.70 | 1165.60 | 50.93% | 3381.64 | 1456.26 | 53.33% | 1182 | 487 | 3540 | Fail |
| ABDE | 692.06 | 1445.79 | 55.34% | 2646.36 | 1175.06 | 50.64% | 3352.10 | 1445.79 | 53.01% | 1169 | 487 | 3525 | Fail |
| ACDE | 716.21 | 1480.09 | 55.57% | 2561.99 | 1300.60 | 50.72% | 3232.44 | 1480.09 | 53.11% | 1173.5 | 487 | 3533 | Fail |
| BCDE | 756.63 | 1455.35 | 55.32% | 2633.50 | 1154.15 | 50.45% | 3390.13 | 1455.35 | 52.91% | 1166 | 487 | 3525 | Fail |
| ABCDE | 723.06 | 1456.26 | 55.73% | 2662.70 | 1165.60 | 50.93% | 3381.64 | 1456.26 | 53.33% | 1182 | 487 | 3540 | Fail |

## Contribution across combinations

For each letter, compare all 16 matched pairs with and without that rule. Show the median change in net, the number of positive comparisons and the median change in drawdown. These overlapping comparisons are descriptive.

| Rule | 2025 gain | Wins | 2026 gain | Wins | Pooled gain | Wins | Pooled DD change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | -24.67 | 0 | -16.45 | 7 | -59.00 | 0 | -3.99 |
| B | +6.86 | 12 | +71.58 | 16 | +95.52 | 16 | -14.73 |
| C | +27.70 | 16 | +16.74 | 12 | +22.71 | 16 | +17.39 |
| D | +0.00 | 4 | +0.00 | 4 | +0.00 | 5 | +4.02 |
| E | +53.67 | 16 | -149.24 | 0 | -93.58 | 0 | +45.68 |

## Reproduction

From a development checkout with private archives through study 039, use the commands below. The inputs script needs Git calendar objects and read-only market-data access when the cache is absent. The scorer forbids network connections and limits file writes to `var/experiments/ql-cycle-040/`. Use `--report` for offline rescoring and `--plain-only` to reproduce the peer paths against an existing grid.

```powershell
$python = '.\.venv\Scripts\python.exe'
$inputs = 'scripts/experiments/propagation_inputs_040.py'
& $python -B $inputs signals
& $python -B $inputs quotes
& $python -B $inputs bars
& $python -B $inputs windows
& $python -B $inputs delayed
& $python -B scripts/experiments/propagation_040.py
```

All 48 control rows reproduced against 032. The 528 paths used no fallback exits. Historical inputs include 001 prices 6500676c1304, 018 weekly quotes dcdcea803960, 025 calendar Git tip 0d6ba365743f, 026 windows d1e0ffcdac26, 030 reserve b6a654cc653b and 039 EPS archive 35b30a5bf35a. New SIP windows totaled 376 with 599,010 quote updates. Local manifests include complete SHA-256 identifiers for the archived files and scripts.

- Verified results `7d1ae9406a04341c4d1bec77745c4829556bb433f321cd5f350f6ec7b51d4cdd`
- Intraday observations `6cd21c4c7a65db4a7e78da39ead287d19779390687febd7ef471e99a06c397e6`
- Option activity `a0a2964c9fa187991ed63ea94909f4ab0ebfbd61befdfe67bfc495083a746043`
- Nominations `f166f28160494c581c764f615ef88490d67cf69987256388fe2e3b3c353fa72e`
- Primary SIP `96445664b3579d26c59837bb28406ae9a81a6a7d84e29b743382278257dfc7de`
- Delayed SIP `e894bc367322e0fe4a891f47b214a5153ae7f8ac5f3373a40e4d53aebf45680c`
- Grid `9c4f3a7da7e1efbadde7079eb1f6e8e924f330d8dcacdef38fc4c758d12335fc`
- Screen `9f5738a221014f96c519b6a2cb7d197e437d7d84ebd360830ba76abe0059e06d`
