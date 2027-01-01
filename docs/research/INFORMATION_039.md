# 039 · Earnings surprises, related companies and unused capital

## Decision

Keep the [032 A(2.5×) + C control](RISK_032.md). Study letters below refer to the new ideas. The highest combined profit came from AB at $3,480.30 after costs versus $3,415.97. It increased utilization from 50.90% to 52.42% and closing drawdown from $1,411.29 to $1,434.14. Under double friction the paired gain turned into a $1.26 loss. **ABC alone passed the numerical screen**, with just $0.50 of incremental profit under double friction. Only $5.68 remained after dropping the strongest incremental week in the base case. Its 95% paired interval includes losses. These are insufficient margins for promotion.

ABCD was the 2025 selection. It earned $2,758.47 in 2026 versus $2,749.42, using 50.12% versus 48.63%, but lost three quarterly comparisons that year. Its pooled advantage failed the double-friction and best-week removal tests. All five together produced the highest utilization (54.47%) but earned $140.93 less than control.

The most promising follow-up is the **industry peer** part of B. Test that rule prospectively with fixed sizing, paired eligible alternatives and explicit verification of the released numbers. Keep named relationships separate and expand them only with dated evidence. No changes to paper trading.

## Earnings data audit

[Issue 12](https://github.com/Jks111/StockStrategy-Tester_paper/issues/12) records the protocol. Read the local 025 Nasdaq Git archive by commit time, match symbols and fiscal quarters, and pair a positive scheduled forecast with a later EPS field available by 9:15 a.m. Eastern on the entry day. Allow up to three subsequent sessions and at least one full reaction session. Of 17,482 matched rows before stock selection, 431 A and B nominations reached validation.

**Two preliminary grids are invalid.** The original AB median profit was $3,566.61 (screen 1c0a737638a9). Excluding 37 premarket forecasts archived at or after 4 a.m. Eastern yielded $3,615.94 (7bcdec66f498). The biggest zero-offset earnings winner in the latter run contributed $102.81 on a $600 purchase. The archived LYB row on February 2, 2026 carried the prior year's $0.75 EPS with an unavailable surprise. [The issuer reported a quarterly loss](https://www.sec.gov/Archives/edgar/data/1489393/000148939326000003/a2025q4exhibit991.htm). GAAP earnings can differ from consensus definitions, but the interim row could not establish a beat.

Reopen each exact result snapshot. Require the results format, positive contemporaneous estimate, reported surprise at least 3% and agreement within 0.011 percentage points of the surprise recomputed from that snapshot. Also require a 3% beat against the original forecast. Sixty-five rows lacked a numeric surprise and three missed the published threshold. Combine these exclusions with the premarket cutoff, without double counting or backfilling. This leaves 168 A and 170 B nominations. Keep rejected runs locally and score only the corrected grid. The audit was prompted by observing the results, so the corrected grid remains exploratory. No exact guidance, analyst revision timestamps or independent verification of every EPS figure is available.

## Rules and evidence

- **A · Earnings divergence.** Buy the largest percentage beat, capped at 100% for ranking, when the stock lagged SPY from the pre-release close through the close before entry. Use the report date close for after-hours and the preceding close for premarket. A added to all 16 matched 2025 portfolios and detracted from all 16 in 2026. [Earnings announcement research](https://www.sciencedirect.com/science/article/pii/S1057521924002485) motivates testing the reaction.
- **B · Related companies.** Start with a beat and positive relative performance. Buy a lagging linked company whose relative return was at least −2%. Prefer documented relationships, otherwise use same GICS sub-industry as a competitor proxy. Rank gaps up to 50 points. Exclude other reporters from that batch. Both rules use prior membership and at least $100 million median daily dollar volume over the prior 20 sessions. B increased pooled profit in all 16 matched comparisons, though by itself it trailed by $0.73 in 2025. [Cohen and Frazzini](https://pages.stern.nyu.edu/~afrazzin/pdf/Economic%20Links%20and%20Predictable%20Returns%20-%20Cohen%20and%20Frazzini.pdf) motivate the commercial-link test. The four named relationships, tested in both directions, are [Apple and Broadcom](https://www.apple.com/newsroom/2023/05/apple-announces-multibillion-dollar-deal-with-broadcom/), [AWS and NVIDIA](https://blogs.nvidia.com/blog/aws-cloud-h100/), and Walmart with [P&G](https://www.sec.gov/Archives/edgar/data/80424/000008042424000083/pg-20240630.htm) and [PepsiCo](https://www.sec.gov/Archives/edgar/data/77476/000007747624000008/pep-20231230.htm).
- **C · Index pressure.** Trade the largest prior five-session relative loser among 024’s effective-date index removals for a same-day recovery. This proxies [index-related price pressure](https://papers.ssrn.com/sol3/Delivery.cfm?abstractid=427001). Eight of 16 had no quotes at either window. At the four base offsets the standalone portfolio added zero, one, one and zero entries respectively. No reliable inference about forced buying or selling.
- **D · Options stress.** Buy the first 030 reserve pullback when prior [Cboe](https://www.cboe.com/tradable_products/vix/vix_historical_data) nine-day implied volatility exceeded VIX and SPY puts traded more volume than calls. Sum historical Alpaca option volumes at the nearest $5 strike to the raw prior SPY close and both adjacent $5 strikes for the first Friday at least seven days from the observation. Skip incomplete inputs. Coverage was 463 of 488 sessions with 51 nominations. This measures market-wide activity without identifying buyer direction or company-specific options demand. No option trades. D reduced standalone drawdown by $19.52 but lagged on profit.
- **E · Strategy disagreement.** The 030 reserve list ranks liquid stocks by two-session relative pullback scaled by prior volatility. When its second candidate has a stronger 40-session trend ending before the pullback, give that stock the order. The opposite-choice diagnostic gives the first candidate the same budget on those 231 dates. E lost all 16 pooled comparisons. Reject this tie-break.

### Diagnostic portfolios

These additional base comparisons use four offsets each. The named and peer groups split the selected B nominations without replacing any choice. These diagnostics did not enter the 31-way selection.

| Portfolio | 2025 net | 2026 net | Pooled net | Use | DD | Added fills at zero offset |
|---|---:|---:|---:|---:|---:|---:|
| Named relationships (9 signals) | 652.36 | 2,760.17 | 3,405.54 | 50.99% | 1,411.29 | 3 |
| Industry peers (161 signals) | 695.18 | 2,793.02 | 3,480.35 | 51.58% | 1,441.81 | 29 |
| Opposite E choice | 519.32 | 2,855.13 | 3,373.58 | 52.74% | 1,454.69 | 76 |

At zero offset AB filled 61 additional trades, including 34 winners. Those trades earned $96.92 after direct costs. The portfolio gained $80.99 versus its same-offset control, so other positions contributed −$15.93. Across offsets AB had about 1,149 filled entries on 338 buying days and 487 active sessions, 40.46% overnight exposure and $3,509.24 costs. Control had about 1,086 entries on 328 buying days, 487 active sessions, 39.64% overnight exposure and $3,452.90 costs.

## Execution and selection

January 2, 2025 through December 11, 2026, 488 sessions. Each path starts once with $10,000 and reserves $1,300. Preserve the $7,500 weekly and rotation ceiling, $900 shared recovery allocation, $300 Friday allocation and $2,000 ticker limit. After the original morning strategies, offer up to $600 per new signal in A–E order at 10 a.m. Eastern. Stop when total invested cost including simultaneous reservations reaches $6,500 or remaining room drops below $150. Skip held, closed, pending or unclassified stocks. Existing sector and cash limits can reduce orders. Original strategies can exceed the supplemental target.

New buys require a recent quote, at most 20 basis points of spread, ask within 1% of the open and sufficient displayed size. Cap buys at the lower of five basis points above ask and 1% above the open. Expire after one minute. Sell against displayed bids 15 minutes before close up to two sessions later within the week, with C closing the same day. The new cache contains 461 SIP windows with 581,708 updates. D and E use 030 windows. Original weekly orders retain five-minute timing and IEX decisions. Model 8 basis points per side, regulatory charges, $99 per month for data and $80 total funding charges. No incremental feed fees. The 48 control rows reproduced and no fallback exits occurred.

Cross 32 portfolios with four supplemental offsets (0, 5, 10, 15 seconds) and four execution settings. Base uses one second of routing and 100 ms confirmation. Separately test five seconds, twice the depth with 500 ms confirmation, and 16 basis points per side. Require higher median net and utilization and closing drawdown at most 110% of control separately in 2025, 2026 and pooled. Require positive median paired pooled gains at baseline, in every stress and after dropping each offset’s strongest incremental week. Select the highest eligible 2025 net before checking 2026. Use 10,000 paired circular four-week block samples, seed 3801, with a one-sided 5% lower bound adjusted for 31 comparisons. Paired gains below match offsets before taking medians.

| Rules | Base | Slow | Strict | Double | Drop best week | Paired 95% range | Adjusted lower |
|---|---:|---:|---:|---:|---:|---|---:|
| A | -1.80 | -8.02 | -8.42 | -37.28 | -36.59 | -152.45 to 107.56 | -247.46 |
| B | 49.36 | 60.68 | 57.51 | 17.00 | 16.00 | -54.50 to 160.68 | -112.40 |
| C | 1.99 | 2.27 | 2.09 | 1.72 | 0.00 | -0.49 to 7.38 | -0.82 |
| D | -0.63 | 11.36 | 0.05 | -3.09 | -15.94 | -62.18 to 54.74 | -102.71 |
| E | -172.70 | -207.03 | -192.56 | -283.70 | -236.83 | -413.26 to 70.91 | -548.33 |
| AB | 64.33 | 56.59 | 69.09 | -1.26 | 10.03 | -105.94 to 223.54 | -211.54 |
| ABC | 59.97 | 56.74 | 71.30 | 0.50 | 5.68 | -110.04 to 223.18 | -211.69 |
| ABD | 43.45 | 54.90 | 67.39 | -17.51 | -10.84 | -122.07 to 216.39 | -224.59 |
| ABCD | 45.85 | 54.90 | 71.71 | -15.80 | -8.45 | -119.13 to 218.83 | -223.45 |
| ABCDE | -110.81 | -116.17 | -55.08 | -250.53 | -186.06 | -391.99 to 212.53 | -558.58 |

Both years were previously inspected. Offsets share dates. The adjustment cannot account for earlier studies, data corrections after inspection or selection of named relationships. Closing drawdown misses intraday losses. Utilization is invested cost before afternoon exits divided by starting capital. Annual classification maps, corporate actions, data gaps, fractional order handling and actual queue priority limit inference.

## Full grid

Medians across four supplemental offsets, in USD. Costs are rounded to whole dollars. DD is maximum closing drawdown. Entries count filled purchases. Active counts sessions with exposure or new entries. Use is the mean daily snapshot. Annual medians need not sum to the pooled median.

| Rules | 2025 net | DD | Use | 2026 net | DD | Use | Pooled net | DD | Use | Entries | Active | Costs | Screen |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| control | 673.34 | 1411.29 | 53.18% | 2749.42 | 1253.51 | 48.63% | 3415.97 | 1411.29 | 50.90% | 1085.5 | 487 | 3453 | Reference |
| A | 712.66 | 1420.25 | 54.17% | 2708.13 | 1235.90 | 49.22% | 3414.18 | 1420.25 | 51.73% | 1119.5 | 487 | 3483 | Fail |
| B | 672.61 | 1441.81 | 54.24% | 2803.77 | 1235.41 | 49.04% | 3468.52 | 1441.81 | 51.67% | 1118 | 487 | 3484 | Fail |
| C | 673.34 | 1408.82 | 53.20% | 2749.42 | 1253.51 | 48.63% | 3418.43 | 1408.82 | 50.91% | 1086 | 487 | 3453 | Fail |
| D | 678.60 | 1391.77 | 53.62% | 2744.28 | 1253.51 | 49.17% | 3407.26 | 1391.77 | 51.40% | 1104 | 487 | 3470 | Fail |
| E | 452.25 | 1434.84 | 54.83% | 2749.92 | 1221.43 | 50.54% | 3194.03 | 1434.84 | 52.72% | 1154 | 488 | 3515 | Fail |
| AB | 726.45 | 1434.14 | 55.11% | 2763.10 | 1217.79 | 49.61% | 3480.30 | 1434.14 | 52.42% | 1148.5 | 487 | 3509 | Fail |
| AC | 712.66 | 1417.69 | 54.18% | 2708.13 | 1235.90 | 49.22% | 3416.58 | 1417.69 | 51.74% | 1120 | 487 | 3483 | Fail |
| AD | 718.63 | 1400.06 | 54.55% | 2700.65 | 1235.90 | 49.73% | 3398.37 | 1400.06 | 52.18% | 1136 | 487 | 3498 | Fail |
| AE | 519.23 | 1438.49 | 55.75% | 2697.97 | 1205.57 | 51.15% | 3205.32 | 1438.49 | 53.46% | 1183 | 488 | 3541 | Fail |
| BC | 671.40 | 1439.29 | 54.25% | 2803.77 | 1235.41 | 49.04% | 3464.34 | 1439.29 | 51.68% | 1118.5 | 487 | 3484 | Fail |
| BD | 669.63 | 1421.91 | 54.61% | 2801.48 | 1235.41 | 49.58% | 3452.00 | 1421.91 | 52.14% | 1136.5 | 487 | 3500 | Fail |
| BE | 456.41 | 1457.43 | 55.70% | 2805.32 | 1194.80 | 51.00% | 3250.52 | 1457.43 | 53.40% | 1181.5 | 488 | 3541 | Fail |
| CD | 681.05 | 1389.30 | 53.63% | 2744.28 | 1253.51 | 49.17% | 3409.72 | 1389.30 | 51.41% | 1104.5 | 487 | 3470 | Fail |
| CE | 454.56 | 1432.37 | 54.87% | 2749.92 | 1221.43 | 50.54% | 3196.34 | 1432.37 | 52.73% | 1154.5 | 488 | 3516 | Fail |
| DE | 457.23 | 1415.32 | 55.25% | 2745.96 | 1224.30 | 51.07% | 3191.87 | 1415.32 | 53.17% | 1171.5 | 488 | 3530 | Fail |
| ABC | 722.09 | 1431.60 | 55.13% | 2763.10 | 1217.79 | 49.61% | 3475.94 | 1431.60 | 52.43% | 1149 | 487 | 3510 | Pass |
| ABD | 725.36 | 1414.13 | 55.46% | 2758.47 | 1217.79 | 50.12% | 3459.43 | 1414.13 | 52.87% | 1165 | 487 | 3524 | Fail |
| ABE | 519.57 | 1449.16 | 56.54% | 2754.93 | 1178.94 | 51.59% | 3260.93 | 1449.16 | 54.06% | 1208 | 488 | 3564 | Fail |
| ACD | 721.05 | 1397.52 | 54.57% | 2700.65 | 1235.90 | 49.73% | 3400.79 | 1397.52 | 52.19% | 1136.5 | 487 | 3498 | Fail |
| ACE | 515.61 | 1435.93 | 55.76% | 2697.97 | 1205.57 | 51.15% | 3201.70 | 1435.93 | 53.46% | 1184 | 488 | 3541 | Fail |
| ADE | 514.05 | 1418.28 | 56.13% | 2697.05 | 1208.16 | 51.68% | 3190.94 | 1418.28 | 53.87% | 1199.5 | 488 | 3555 | Fail |
| BCD | 672.06 | 1419.39 | 54.63% | 2801.48 | 1235.41 | 49.58% | 3454.44 | 1419.39 | 52.15% | 1137 | 487 | 3500 | Fail |
| BCE | 458.30 | 1454.90 | 55.72% | 2805.32 | 1194.80 | 51.00% | 3252.41 | 1454.90 | 53.41% | 1182.5 | 488 | 3542 | Fail |
| BDE | 487.41 | 1437.44 | 56.03% | 2801.36 | 1197.66 | 51.53% | 3269.66 | 1437.44 | 53.81% | 1197.5 | 488 | 3555 | Fail |
| CDE | 459.48 | 1412.85 | 55.28% | 2745.96 | 1224.30 | 51.07% | 3196.30 | 1412.85 | 53.19% | 1172 | 488 | 3531 | Fail |
| ABCD | 727.75 | 1411.59 | 55.47% | 2758.47 | 1217.79 | 50.12% | 3461.82 | 1411.59 | 52.87% | 1165.5 | 487 | 3525 | Fail |
| ABCE | 521.42 | 1446.60 | 56.55% | 2754.93 | 1178.94 | 51.59% | 3262.78 | 1446.60 | 54.07% | 1208.5 | 488 | 3565 | Fail |
| ABDE | 541.03 | 1428.95 | 56.85% | 2754.01 | 1181.80 | 52.11% | 3273.19 | 1428.95 | 54.46% | 1222.5 | 488 | 3577 | Fail |
| ACDE | 514.21 | 1415.72 | 56.16% | 2697.05 | 1208.16 | 51.68% | 3191.10 | 1415.72 | 53.89% | 1199.5 | 488 | 3556 | Fail |
| BCDE | 489.25 | 1434.91 | 56.06% | 2801.36 | 1197.66 | 51.53% | 3273.76 | 1434.91 | 53.83% | 1198.5 | 488 | 3556 | Fail |
| ABCDE | 542.89 | 1426.39 | 56.88% | 2754.01 | 1181.80 | 52.11% | 3275.04 | 1426.39 | 54.47% | 1223.5 | 488 | 3578 | Fail |

## Contribution across combinations

For each letter, compare all 16 matched pairs with and without that rule. Show the median change in net, the number of positive comparisons and the median change in drawdown. These overlapping comparisons are descriptive.

| Rule | 2025 gain | Wins | 2026 gain | Wins | Pooled gain | Wins | Pooled DD change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | +54.28 | 16 | -45.49 | 0 | +4.45 | 10 | -2.40 |
| B | +6.26 | 12 | +56.18 | 16 | +60.20 | 16 | +18.06 |
| C | +1.85 | 11 | +0.00 | 1 | +2.35 | 13 | -2.53 |
| D | +5.46 | 12 | -3.96 | 0 | -9.31 | 4 | -20.00 |
| E | -205.71 | 0 | -1.86 | 6 | -212.55 | 0 | +16.91 |

## Reproduction

Use a development checkout with the private 001–032 archives and 025 bare calendar repository. Run the following from the root. The input steps use the existing immutable files when present. New downloads require historical market-data access only. The offline scorer checks source hashes, blocks network access and confines writes to the verified study directory.

```powershell
$python = '.\.venv\Scripts\python.exe'
$inputs = 'scripts/experiments/information_inputs_039.py'
& $python -B $inputs signals
& $python -B $inputs verify
& $python -B $inputs quotes
& $python -B $inputs options
& $python -B scripts/experiments/information_039.py
```

Append `--report` to the last command to rescore saved paths. Use only `var/experiments/ql-cycle-039/verified/` for results. Parent and early result grids are invalid. Inputs remain private. The [038 report](COOPERATION_038.md) identifies 001, 018, 026, 030 and 032 references. Additional identifiers follow.

- 025 calendar Git tip `0d6ba365743f873c4c228997bb08a73863849120`
- EPS extraction `35b30a5bf35a33f1883892c6e8ec323f14d2add7639737472cb4c1c6cb2e2bd4`
- Verification `7158f3f2d467b17319c2fd6090a302149de0d58c9184f2c6bdb928081c1e3613`
- SIP windows and opens `0e5f48c89406994ee56fb24f0ce13f91c7075a6a143848707f08d2528d9eb652`
- Options signals `d1dbbf427145582c8dd65c2bb7da66c0520744fc51157214d305672d3f226f1c`
- Paths `728609a4f2964b8f4d3acc422cd2ec321140f8fff9625a74c877b310c5988204`
- Screen `1145d2dc1b7a82c0037f2902e8f5b66e726510b6081f93705349491b18ac4266`
