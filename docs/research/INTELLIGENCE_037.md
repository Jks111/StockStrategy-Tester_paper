# 037 · Five weekly signals on the A(2.5×) + C shadow account

## Protocol

[Issue 10](https://github.com/Jks111/StockStrategy-Tester_paper/issues/10) records the pre-score design. This comparison uses the [032 control](RISK_032.md), a simulated portfolio with earnings-related positions and graded weekly sizing. The laptop paper worker runs a different allocation. Previous experiments used both years. The 2025 selection and 2026 follow-through are chronological but exploratory. No fresh holdout is claimed.

The changes affect new weekly positions only. Keep the candidate universe, execution windows and exit rules fixed. All strategies compete for one continuous $10,000 account, with $1,300 reserved, at most $7,500 in weekly and event positions combined, $1,000 per individual order and $2,000 per ticker. Other strategies can be affected by the remaining cash. Every vote adds or subtracts 25% of the original target. Clamp the combined multiplier to 0.5–1.5 before applying the existing limits. No short selling or leverage.

| Code | Decision using only information available before entry |
|---|---|
| A · Strategy intelligence | The Joint basket supplies a leader and follower pair. For another basket buying one member, increase size when its partner beat SPY over five sessions and reduce it when the partner lagged. Joint receives no vote from itself. |
| B · Market regime | Above SPY’s 20-session average favor stocks with 60-session beta above one and trim those below one. Reverse the preference otherwise. |
| C · Failed breakout reversal | Compare the last three closes with the preceding ten-close range. If the last close is back inside, favor a failed breakdown and trim a failed upside break. Opposing breaks cancel. |
| D · Accumulation proxy | Require last-session dollar volume above its previous 20-session mean. Favor five-session relative winners with a disclosed insider purchase signal in the stock or sector during the prior 20 sessions. Trim high-volume relative losers. These are selected 011 signals, not a measure of institutional buying. |
| E · Adaptive allocation | Recompute each path’s best and worst weekly baskets by settled net dollars per invested dollar over the prior 40 sessions. Increase the best and decrease the worst only after each has at least eight exits. Exclude current-day exits. |

[Momentum Crashes](https://www.nber.org/papers/w20439), [Trading Volume and Serial Correlation in Stock Returns](https://www.nber.org/papers/w4193) and [Decoding Inside Information](https://www.nber.org/papers/w16454) motivated the questions. The combined rules and thresholds are experimental.

## Execution and selection

January 2, 2025 through December 11, 2026, 488 exchange sessions. Score all 31 nonempty subsets against the same control at supplemental start offsets 0, 5, 10 and 15 seconds. The offsets change event order timing. Weekly polls retain the 032 schedule. Signals use prior closes and dated insider disclosures. The inherited replay uses IEX weekly decisions and consolidated top-of-book quotes. A purchase needs sufficient displayed ask depth at an eligible price. A sale uses the least favorable qualifying bid over the confirmation interval. The base case uses one second of routing and 100 ms of confirmation. Stresses separately test five-second routing, stricter liquidity with twice the depth and 500 ms confirmation, and doubling 8 bp per side to 16 bp. The frozen fee model includes regulatory charges, $99 monthly data and $80 total funding and withdrawal charges. These are simulation assumptions.

Rank eligible candidates by 2025 median net. Require higher median net and at most 110% of control maximum closing drawdown separately in 2025, 2026 and pooled. Also require positive median paired pooled gains in every stress and after removing each offset’s strongest incremental week. Estimate paired uncertainty using 10,000 circular four-week block samples with identical week draws across offsets. Report a nominal 95% interval and a one-sided 5% lower bound adjusted for 31 comparisons. Offsets share observations. The latter bound does not correct for earlier research on these dates.

Historical coverage, stale quotes, availability of fractional shares, daily sector classifications approximated with annual maps, queue position and actual broker delays limit inference. Drawdown uses closing equity and may understate intraday losses. Utilization is mean invested cost divided by $10,000 at the simulated daily snapshot. Counts refer to filled entry allocations, so several strategies may own a single stock.

## Decision

**Keep the control.** None of the 31 variants improved both years within the drawdown limit. Eight cleared the 2025 screen, four cleared 2026 and five cleared the pooled screen. The two annual sets did not overlap. No adjusted lower confidence bound on incremental profit was positive.

- **A · Strategy intelligence.** Joint provided a signal on 816 of 2,392 weekly nominations across 100 weeks, with 738 boosts and just 78 trims. Adding A improved 15 of 16 pooled comparisons, including all 16 in 2026. A alone slipped from $673.34 to $644.51 in 2025. At offset zero it gained $63.90 in Mix and $43.83 in Adaptive but gave up $90.68 in Joint and $24.55 in event rotation. A better signal for a recipient can still displace profitable purchases elsewhere.
- **B · Regime.** Adding B helped 14 of 16 comparisons in 2025 and hurt all 16 in 2026. AB had the lowest pooled drawdown at $1,325.71 against $1,411.29, at the expense of roughly $123 in net. No rule reached the older $1,200 drawdown objective.
- **C · Reversals.** 234 boosts for failed breakdowns and 33 trims for failed upside breaks. Adding C helped all 16 comparisons in 2025 and nine in 2026. Alone, its small net improvement disappeared after dropping the best incremental week.
- **D · Accumulation.** All 16 paired comparisons deteriorated in both years. Only 15 of 519 positive votes had direct same-stock insider support, the rest used sector evidence. Another 355 trims depended on relative weakness and volume. This rejects the broad proxy here. The data are too sparse to isolate a company-specific insider effect.
- **E · Adaptive allocation.** Alone it gave up about $186 pooled. Its contribution to combinations changed direction between years. The reference already sizes on earlier results, so E tests the added value of a second ranking.
- **All five.** $3,169.41 net and $1,349.06 drawdown. It lost to the control at every base offset. Exposure rose from 50.90% to 51.15%. That small increase did not compensate for weaker returns.

### Chronological check and concentration

ABC led the eligible 2025 portfolios at $733.68 versus $673.34. In 2026 it earned $2,588.12 versus $2,749.42. Its median paired quarterly differences for 2026 were −$37.66, −$30.15, −$74.92 and −$18.98 through December 11. Keep this failure in the record.

AC was the highest pooled median after inspecting both years. It had $3,471.17 net after $3,453.04 modeled costs, $1,429.58 drawdown, 50.90% average use and 39.65% overnight exposure. It was active on 487 of 488 sessions with a median 1,072.5 filled allocations over 328.5 purchase days. Fractional counts reflect the median of four integer observations. AC trailed by $8.56 in 2025 and led by $59.06 in 2026.

AC gained $18.41, $97.53, $24.83 and $12.85 against the corresponding control at each offset. The median paired gain was $21.62, while the difference of the two separate medians was $55.19. The strongest incremental week ended June 26, 2026 for three offsets and May 8 for one. Dropping each path’s best week changed the median gain to −$24.36. The nominal paired 95% interval was −$133.21 to +$192.46, with a multiple-comparison lower bound of −$200.42.

| Paired change in pooled net | Base | Slow | Strict | Double friction | Best week removed |
|---|---:|---:|---:|---:|---:|
| A | +10.63 | +13.18 | +22.33 | +5.81 | −35.35 |
| C | +9.23 | +17.22 | +10.70 | +2.41 | −15.73 |
| AC | +21.62 | +30.27 | +28.16 | +14.45 | −24.36 |
| ABC | −109.25 | −108.52 | −8.50 | −138.42 | −178.19 |
| ABCDE | −244.55 | −260.14 | +15.16 | −259.59 | −321.46 |

**Next decision.** Test A and C as tie-breakers for competing signals under a fixed per-basket budget. Track both the funded candidate and the displaced candidate on fresh weeks. Freeze the comparison before collecting new data. No paper promotion.

## Full grid

Phase medians in USD, rounded to dollars. DD is maximum closing drawdown. Entries count filled purchases. Active counts sessions with exposure or new entries. Use is the mean daily snapshot. Annual medians need not sum to the pooled median.

| Rules | 2025 net | DD | 2026 net | DD | Pooled net | DD | Use | Entries | Active | Costs | Screen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| control | 673 | 1411 | 2749 | 1254 | 3416 | 1411 | 50.9% | 1085.5 | 487 | 3453 | Reference |
| A | 645 | 1418 | 2816 | 1216 | 3451 | 1418 | 50.8% | 1073 | 487 | 3452 | Fail |
| B | 670 | 1278 | 2424 | 1331 | 3090 | 1342 | 50.5% | 1099.5 | 487 | 3451 | Fail |
| C | 723 | 1408 | 2709 | 1265 | 3431 | 1408 | 51.0% | 1086 | 487 | 3455 | Fail |
| D | 510 | 1456 | 2465 | 1270 | 2973 | 1456 | 51.0% | 1093 | 487 | 3454 | Fail |
| E | 541 | 1412 | 2696 | 1268 | 3230 | 1412 | 50.7% | 1097 | 487 | 3452 | Fail |
| AB | 695 | 1303 | 2604 | 1267 | 3293 | 1326 | 51.0% | 1068 | 487 | 3452 | Fail |
| AC | 665 | 1430 | 2808 | 1227 | 3471 | 1430 | 50.9% | 1072.5 | 487 | 3453 | Fail |
| AD | 470 | 1480 | 2510 | 1286 | 2978 | 1480 | 50.9% | 1076 | 487 | 3452 | Fail |
| AE | 613 | 1419 | 2854 | 1213 | 3458 | 1419 | 50.9% | 1079 | 487 | 3453 | Fail |
| BC | 709 | 1283 | 2431 | 1339 | 3137 | 1349 | 50.7% | 1094 | 487 | 3452 | Fail |
| BD | 637 | 1337 | 2257 | 1295 | 2887 | 1347 | 50.6% | 1099 | 487 | 3451 | Fail |
| BE | 657 | 1300 | 2463 | 1389 | 3111 | 1389 | 50.6% | 1100.5 | 487 | 3452 | Fail |
| CD | 580 | 1456 | 2479 | 1281 | 3054 | 1456 | 51.1% | 1087 | 487 | 3455 | Fail |
| CE | 626 | 1409 | 2657 | 1279 | 3286 | 1409 | 50.8% | 1091 | 487 | 3453 | Fail |
| DE | 417 | 1503 | 2448 | 1269 | 2869 | 1503 | 50.8% | 1099.5 | 487 | 3453 | Fail |
| ABC | 734 | 1308 | 2588 | 1275 | 3315 | 1332 | 51.1% | 1068 | 487 | 3453 | Fail |
| ABD | 646 | 1336 | 2441 | 1302 | 3079 | 1353 | 51.0% | 1068 | 487 | 3452 | Fail |
| ABE | 653 | 1303 | 2659 | 1292 | 3306 | 1339 | 51.0% | 1073.5 | 487 | 3453 | Fail |
| ACD | 540 | 1480 | 2510 | 1297 | 3046 | 1480 | 51.0% | 1074.5 | 487 | 3454 | Fail |
| ACE | 631 | 1426 | 2830 | 1224 | 3451 | 1426 | 50.9% | 1076.5 | 487 | 3453 | Fail |
| ADE | 498 | 1476 | 2614 | 1284 | 3109 | 1476 | 51.0% | 1079 | 487 | 3453 | Fail |
| BCD | 683 | 1352 | 2330 | 1302 | 3006 | 1360 | 50.8% | 1095 | 487 | 3453 | Fail |
| BCE | 703 | 1305 | 2519 | 1379 | 3214 | 1380 | 50.7% | 1095 | 487 | 3453 | Fail |
| BDE | 511 | 1374 | 2391 | 1279 | 2894 | 1374 | 50.8% | 1099.5 | 487 | 3453 | Fail |
| CDE | 498 | 1503 | 2481 | 1268 | 2981 | 1503 | 51.0% | 1093 | 487 | 3455 | Fail |
| ABCD | 681 | 1337 | 2482 | 1309 | 3155 | 1359 | 51.1% | 1066 | 487 | 3454 | Fail |
| ABCE | 698 | 1308 | 2645 | 1300 | 3338 | 1345 | 51.1% | 1069 | 487 | 3454 | Fail |
| ABDE | 587 | 1332 | 2498 | 1303 | 3084 | 1352 | 51.0% | 1069 | 487 | 3452 | Fail |
| ACDE | 551 | 1496 | 2555 | 1295 | 3102 | 1496 | 51.1% | 1077 | 487 | 3455 | Fail |
| BCDE | 576 | 1375 | 2413 | 1286 | 2982 | 1375 | 50.8% | 1095 | 487 | 3453 | Fail |
| ABCDE | 628 | 1333 | 2549 | 1293 | 3169 | 1349 | 51.1% | 1066 | 487 | 3454 | Fail |

## Contribution across combinations

For each letter, compare all 16 matched pairs with and without that rule. Show the median change in net, the number of positive comparisons and the median change in drawdown. These overlapping comparisons are descriptive.

| Rule | 2025 gain | Wins | 2026 gain | Wins | Pooled gain | Wins | Pooled DD change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | +6.91 | 9 | +143.58 | 16 | +171.99 | 15 | -3.82 |
| B | +77.71 | 14 | -166.85 | 0 | -78.72 | 5 | -97.02 |
| C | +46.51 | 16 | +3.78 | 9 | +61.69 | 14 | +3.27 |
| D | -119.40 | 0 | -171.59 | 0 | -268.60 | 0 | +35.71 |
| E | -47.49 | 2 | +49.56 | 13 | +7.27 | 10 | +13.51 |

## Reproduction

From a development checkout with private archives 001–032 run `.\.venv\Scripts\python.exe -B scripts/experiments/intelligence_037.py`. Append `--report` to rebuild from the saved curves and paths. Raw orders and trades for offset zero, signal records, daily curves, stress results and checksums stay in `var/experiments/ql-cycle-037/`. No network or broker access is needed. The initial date audit used a pandas method instead of a column and stopped before scoring. The corrected run reproduced 48 archived control rows across 16 schedules and three periods. All 512 paths had zero fallback exits. A separate report rebuild reproduced the screen hash.

SHA-256 identifiers

- Prices 001 `6500676c1304b9989343e5c15dd49a0425e78fe33b99ffd05638b4e27b439ce5`
- Insider signals 011 `80c59ae1867bbeb4fa9ea76e53b8613e3743ebcf85d06df666fa77e1fccd0692`
- Weekly quotes 018 `dcdcea803960a1f2549423450a8b7bae124cd8e2e78acc4db668ee651f867834`
- Execution windows 026 `d1e0ffcdac2683fadf4aeb1cf3c3bc7f1370265ea11c86d62c41e04636d98804`
- Reference paths 032 `71e46f3091755eb9351fc1349898bb11f64b4f590fa01ed5dba6710bb298c0b6`
- Paths 037 `d98a197980ca22de248e3a4dabacae19891a8ff285cbd99343601489bb459c00`
- Screen 037 `66f32c4a01367fa019c20aba9f11e2a6884d5d78fb89162e302ef8ff96776a7d`
