# 038 · Can strategies improve one another’s trades?

[Issue 11](https://github.com/Jks111/StockStrategy-Tester_paper/issues/11) registered this simulation against the [032 A(2.5×) + C control](RISK_032.md). The letters below are specific to study 038. No paper settings changed.

## Design

January 2, 2025 through December 11, 2026 covers 488 sessions. Each portfolio starts once with $10,000. It keeps $1,300 in reserve with $7,500 available for weekly and event positions together, $900 for shared recovery and mean reversion positions and $300 for Friday trades. Maximums are $1,000 per order and $2,000 per ticker. All sleeves compete for the same cash. The benchmark includes existing graded sizing and the earnings rotation.

| Rule | Decision |
|---|---|
| A · Learned confirmation | For each weekly strategy, compare net per dollar on its previous fills with and without each other strategy nominating the same stock. Require six in each group, positive matched returns and an advantage above 25 basis points. One positive vote at most. |
| B · Stock replacement | Score the original fixed-exit candidates for each receiving strategy using A and C plus one for a failed breakdown or minus one for a failed breakout. Replace at most one negative pick with a positive pick from another fixed-exit basket. Maximize the improvement, then use plan order and ticker. Preserve the recipient’s exit, avoid duplicates in its basket and leave Joint pairs intact. The original nominations supply the evidence. Recompute basket weights on the revised roster. B alone uses the ranking without the sizing votes. |
| C · Learned warning | Mirror A when matched returns are negative and the disadvantage exceeds 25 basis points. One negative vote at most. Opposing votes cancel. |
| D · Specialization | Require eight prior fills for the same strategy in the same four conditions. Vote by the sign of their net return. Flags use 20 sessions of annualized SPY volatility above 20%, more than half of eligible stocks gaining, median stock correlation with SPY above 0.50 and positive five-session median sector performance. |
| E · Spare cash reversal | After the event window, below 50% invested, target at most 58% invested with up to four concurrent reserve lots. Buy only failed breakdowns from the frozen 030 sector-diversified liquid pullback candidates, skipping occupied or blocked names. At 10 a.m. Eastern require an ask within 1% of the open and spread at most 20 basis points. Allow five basis points over the observed ask within the cap. Sell 15 minutes before close up to two sessions later, within the week. Long only. |

Use the prior ten closes as a range, followed by two closes where a break may occur and one closing back inside. Opposite breaks cancel. A, C and D add or subtract 25% of the existing weekly dollar target per vote with a combined multiplier of 0.5–1.5 before caps. Use only prior closes and a trailing 52 weeks of control trades exited strictly before the decision. Start with empty history. The same zero-offset reference ledger supplies every path, including stress cases. This isolates execution differences and omits any feedback from alternative fills into training. Results on filled trades can reflect cash constraints and execution selection. “Without” means without the particular sender, so other strategies may still agree.

[Rapach, Strauss and Zhou](https://doi.org/10.1093/rfs/hhp063) discuss forecast combinations under instability. [Daniel and Moskowitz](https://www.nber.org/papers/w20439) study changing momentum risk, and [Nagel](https://www.nber.org/papers/w17653) links short-term reversals to liquidity provision. These motivate the questions. The thresholds and trading rules are experimental.

## Execution and decision rules

Keep the five-minute weekly schedule, IEX decision inputs and historical consolidated bid/ask execution from [037](INTELLIGENCE_037.md). Buy only on qualifying offers with enough displayed size, combine sibling order depth and sell against qualifying bids. Replay 32 portfolios at four supplemental timing offsets (0, 5, 10, 15 seconds) in four scenarios. Baseline uses one second of routing and 100 ms of confirmation. Separately test five seconds of routing, stricter execution with twice the depth and 500 ms confirmation, and doubling 8 basis points per side to 16. Include modeled regulatory costs, $99 monthly data and $80 total funding charges. Utilization is daily invested cost as a percentage of $10,000 before afternoon exits. Closing drawdown misses intraday losses.

Require higher median after-cost profit **and** higher median utilization, with maximum closing drawdown at most 110% of control, separately in each year and pooled. Require positive pooled median paired gains under every execution scenario and after removing each offset’s strongest incremental week. Rank 2025 qualifiers on 2025 median profit alone, then check 2026 with no reselection. Compare paired outcomes using 10,000 circular four-week block samples with common draws across offsets. The one-sided lower bound adjusts for 31 comparisons. The offsets share dates and annual medians need not sum to pooled results. Both years have already been studied. These checks cannot create an untouched holdout or correct for all prior research.

## Verdict

Keep the control. Its median net was $3,415.97 after $3,452.90 of modeled costs, with 50.90% utilization and $1,411.29 closing drawdown. It had exposure on 487 days, about 2.2 entry fills per session, roughly 328 buying days and 39.64% overnight exposure. All 48 reference rows reproduced. All 512 paths ran without fallback exits. Every candidate earned less over the full period at each of the four base offsets. Twenty-seven increased median utilization.

- Only AE qualified in 2025, gaining $7.98 and 0.30 percentage points of usage. In 2026 it lagged by $87.15 and lost three of four quarterly comparisons. No variant qualified in 2026. A alone came closest overall, trailing by $18.35. It improved all 16 matched 2025 comparisons but only eight in 2026.
- A and C cast 910 positive and 380 negative votes on 2,392 original nominations. They cancelled on 86. C alone cut pooled drawdown by $79.58 but gave up $200.42 and reduced utilization. D voted 1,197 times and hurt all 16 matched 2026 portfolios.
- B changed 39 weekly plans. At zero offset, Joint lost $94.13 relative to control despite unchanged picks. Replacing a stock also changes the combined sizing, order priority and available cash. B reduced pooled net in all 16 matches.
- E found just 38 eligible patterns among 2,664 reserve nominations. At zero offset 19 reached the quote check, 11 failed it and eight filled. One won. Direct losses totaled $47.93 after trading costs ($28.08 in 2025 and $19.85 in 2026). The whole account lost $45.55 relative to that offset’s control. Displaced trades were not the main problem.
- ABE achieved the most utilization at 51.65%, about $74 more invested on an average day, for $430.53 less profit. ABCDE earned $2,746.08 and used 51.50% with $1,444.76 closing drawdown. The extra $60 average investment cost $669.90 in profit.

The control also led under slower routing ($3,428.47 net), stricter fills ($2,896.00) and double friction ($2,510.04). Paired differences below take the median **after** matching offsets, which can differ from subtracting the published medians. Negative differences favor the control.

| Rules | Base | Slow | Strict | Double | Drop best week | Paired 95% range | Adjusted lower |
|---|---:|---:|---:|---:|---:|---|---:|
| A | -22.65 | -19.51 | -39.23 | -27.97 | -39.96 | -135.13 to 77.09 | -198.34 |
| B | -346.06 | -323.70 | -362.79 | -442.54 | -423.73 | -1044.66 to 217.14 | -1498.98 |
| C | -197.79 | -207.11 | -186.98 | -197.77 | -248.44 | -469.97 to 34.71 | -653.30 |
| D | -333.42 | -332.67 | -421.24 | -359.40 | -399.55 | -692.62 to 4.44 | -917.37 |
| E | -62.58 | -64.18 | -53.67 | -75.29 | -77.28 | -154.58 to 17.26 | -200.58 |
| AE | -84.19 | -82.12 | -94.18 | -102.22 | -101.50 | -243.84 to 63.38 | -329.26 |
| ABCDE | -683.38 | -668.57 | -783.02 | -866.20 | -756.45 | -1485.38 to 27.05 | -1925.28 |

The results give no evidence for promoting a variant. Wide intervals allow some true gains as well as losses. Quote depth cannot establish queue priority or actual fractional fills, annual sector maps can misclassify stocks, and E covers a narrow preselected universe. For a fresh follow-up, freeze A solely to choose between equal-cost competing orders. Record both alternatives at the same timestamp, keep total dollars fixed and collect unseen weeks before tuning. Retire these replacement and spare-cash rules.

## Full grid

Phase medians in USD, rounded to dollars. DD is maximum closing drawdown. Entries count filled purchases. Active counts sessions with exposure or new entries. Use is the mean daily snapshot. Annual medians need not sum to the pooled median.

| Rules | 2025 net | DD | Use | 2026 net | DD | Use | Pooled net | DD | Use | Entries | Active | Costs | Screen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| control | 673 | 1411 | 53.18% | 2749 | 1254 | 48.63% | 3416 | 1411 | 50.90% | 1085.5 | 487 | 3453 | Reference |
| A | 696 | 1411 | 53.11% | 2703 | 1292 | 48.78% | 3398 | 1411 | 50.96% | 1067 | 487 | 3453 | Fail |
| B | 602 | 1408 | 53.01% | 2475 | 1296 | 49.18% | 3076 | 1408 | 51.10% | 1088 | 487 | 3455 | Fail |
| C | 541 | 1324 | 52.91% | 2681 | 1269 | 48.48% | 3216 | 1332 | 50.71% | 1110.5 | 487 | 3452 | Fail |
| D | 574 | 1411 | 52.92% | 2534 | 1400 | 49.02% | 3083 | 1448 | 50.96% | 1107 | 487 | 3456 | Fail |
| E | 654 | 1411 | 53.55% | 2709 | 1255 | 48.99% | 3358 | 1411 | 51.30% | 1095 | 487 | 3468 | Fail |
| AB | 617 | 1408 | 53.07% | 2420 | 1337 | 49.47% | 3041 | 1408 | 51.27% | 1073.5 | 487 | 3457 | Fail |
| AC | 570 | 1324 | 52.91% | 2637 | 1308 | 48.64% | 3200 | 1351 | 50.79% | 1086 | 487 | 3453 | Fail |
| AD | 625 | 1411 | 53.03% | 2590 | 1383 | 49.28% | 3196 | 1440 | 51.16% | 1071 | 487 | 3457 | Fail |
| AE | 681 | 1411 | 53.48% | 2662 | 1294 | 49.13% | 3339 | 1411 | 51.33% | 1076 | 487 | 3468 | Fail |
| BC | 565 | 1322 | 52.79% | 2409 | 1312 | 49.05% | 2967 | 1352 | 50.93% | 1113.5 | 487 | 3455 | Fail |
| BD | 536 | 1408 | 52.62% | 2284 | 1443 | 49.29% | 2801 | 1468 | 50.95% | 1114 | 487 | 3456 | Fail |
| BE | 585 | 1408 | 53.39% | 2438 | 1297 | 49.47% | 3020 | 1408 | 51.50% | 1097.5 | 487 | 3470 | Fail |
| CD | 508 | 1324 | 52.56% | 2470 | 1415 | 48.89% | 2952 | 1415 | 50.73% | 1129.5 | 487 | 3454 | Fail |
| CE | 511 | 1336 | 53.24% | 2641 | 1270 | 48.84% | 3154 | 1338 | 51.09% | 1118.5 | 487 | 3466 | Fail |
| DE | 556 | 1411 | 53.29% | 2494 | 1401 | 49.37% | 3023 | 1449 | 51.36% | 1116.5 | 487 | 3470 | Fail |
| ABC | 582 | 1322 | 52.86% | 2356 | 1353 | 49.35% | 2933 | 1372 | 51.13% | 1092 | 487 | 3457 | Fail |
| ABD | 588 | 1408 | 52.83% | 2310 | 1428 | 49.69% | 2883 | 1461 | 51.26% | 1076 | 487 | 3458 | Fail |
| ABE | 603 | 1408 | 53.42% | 2383 | 1338 | 49.76% | 2985 | 1408 | 51.65% | 1082.5 | 487 | 3472 | Fail |
| ACD | 572 | 1324 | 52.70% | 2533 | 1398 | 49.18% | 3078 | 1404 | 50.96% | 1087 | 487 | 3455 | Fail |
| ACE | 537 | 1336 | 53.23% | 2597 | 1309 | 49.00% | 3138 | 1357 | 51.17% | 1094.5 | 487 | 3467 | Fail |
| ADE | 611 | 1411 | 53.39% | 2549 | 1384 | 49.64% | 3137 | 1441 | 51.53% | 1079.5 | 487 | 3471 | Fail |
| BCD | 521 | 1322 | 52.36% | 2220 | 1458 | 49.17% | 2715 | 1458 | 50.76% | 1136.5 | 487 | 3455 | Fail |
| BCE | 533 | 1334 | 53.12% | 2371 | 1313 | 49.34% | 2906 | 1358 | 51.31% | 1122 | 487 | 3469 | Fail |
| BDE | 520 | 1408 | 52.99% | 2247 | 1444 | 49.58% | 2746 | 1469 | 51.35% | 1123.5 | 487 | 3471 | Fail |
| CDE | 476 | 1336 | 52.89% | 2429 | 1416 | 49.25% | 2887 | 1418 | 51.11% | 1137 | 487 | 3468 | Fail |
| ABCD | 576 | 1322 | 52.59% | 2254 | 1444 | 49.60% | 2807 | 1444 | 51.11% | 1093 | 487 | 3457 | Fail |
| ABCE | 548 | 1334 | 53.20% | 2319 | 1354 | 49.64% | 2873 | 1378 | 51.52% | 1101 | 487 | 3472 | Fail |
| ABDE | 575 | 1408 | 53.18% | 2273 | 1430 | 49.99% | 2830 | 1462 | 51.63% | 1085 | 487 | 3473 | Fail |
| ACDE | 536 | 1336 | 53.04% | 2492 | 1399 | 49.54% | 3013 | 1410 | 51.35% | 1095.5 | 487 | 3469 | Fail |
| BCDE | 491 | 1334 | 52.68% | 2181 | 1459 | 49.46% | 2654 | 1459 | 51.14% | 1145 | 487 | 3469 | Fail |
| ABCDE | 543 | 1334 | 52.93% | 2210 | 1445 | 49.89% | 2746 | 1445 | 51.50% | 1101.5 | 487 | 3472 | Fail |

## Contribution across combinations

For each letter, compare all 16 matched pairs with and without that rule. Show the median change in net, the number of positive comparisons and the median change in drawdown. These overlapping comparisons are descriptive.

| Rule | 2025 gain | Wins | 2026 gain | Wins | Pooled gain | Wins | Pooled DD change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | +39.76 | 16 | -9.16 | 8 | +33.38 | 8 | -3.47 |
| B | -15.07 | 8 | -275.18 | 0 | -274.21 | 0 | +20.58 |
| C | -53.93 | 0 | -64.48 | 0 | -115.53 | 0 | -34.51 |
| D | -39.10 | 1 | -151.12 | 0 | -226.98 | 0 | +56.70 |
| E | -24.34 | 0 | -40.34 | 0 | -59.71 | 0 | +0.73 |

## Reproduction

From a development checkout with the private archive and 037 reference fills, run `.\.venv\Scripts\python.exe -B scripts/experiments/cooperation_038.py`. Use `--report` to rescore the saved grid. The offline guard confines writes to `var/experiments/ql-cycle-038/`. It contains input hashes, scores, individual entry and exit records at zero offset, daily base equity, all scenarios and bootstrap results (seed 3801).

The [037 archive identifiers](INTELLIGENCE_037.md) cover 001 prices, 011 signals, 018 weekly quotes, 026 execution windows and 032 paths. Additional SHA-256 identifiers follow.

- 030 reserve candidates `f86fb9e5a643f42a063d721eda71003d45d9a28fca5a07c32867076a13b3671f`
- 030 quotes `b6a654cc653bb392561b50d00e9d264a5665cd4e512e0d09f0a43da52aad9af1`
- 031 quotes `69455eb4022bd9ec31b219ff4f7eb1a3c707f291760bdc2fad20dd6e483289be`
- 037 reference fills `d27f7cc7672865bdb7fb0983cf844983cb9048334a90a89dab1ca2fb1a4dc35a`
- 038 paths `53f0dfe151d1bf075cba74d9d01cdb47146d022c12ee6a86bdc253c24fb4eb66`
- 038 screen `f0f0c768abd2404e464b405a27e75840555e87ee45555007f94de125723e2e1a`
