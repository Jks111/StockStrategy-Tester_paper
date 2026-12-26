# 032 · Can the confirmed portfolio keep $3,000 and limit drawdown to $1,200?

**Keep this in simulation.** No new configuration met all three targets. Across the 31 variants, six earned more than $3,000 after modeled costs, one averaged 50–60% invested, and none achieved median maximum drawdown of $1,200 or less. No individual combined-period path passed in 620 fixed or 310 daily randomized runs of the new variants. No 2025 configuration cleared the annual selection rules. All 2026 comparisons are descriptive.

### Where the trade-off appeared

- **031 A(2.5×)C remains the research reference.** No change or combination improved on its $3,415.97 net profit or 50.90% morning use. Its $1,409.54 closing drawdown exceeds the limit by $209.54. Exposure was 50.45% averaged over trading hours and 39.63% overnight. The median path recorded 1,084.5 buys on 328 purchase days and 487 active sessions. Stricter execution reduced the control's net to $2,895.99 and doubled friction reduced it to $2,510.04.
- **A, the correlation rule, had the best new profit.** It preserved $3,378.85 and reduced drawdown to $1,353.98, but invested 48.18%. It cut 2026 drawdown from $1,241.66 to $708.02 while 2025 drawdown remained $1,353.98. Annual net changed from $640.96 to $161.31 in 2025 and from $2,762.83 to $3,164.73 in 2026. On the first schedule alone WDC and STX added $531.44 relative to control in 2026. The improvement is concentrated and the effect changed between years.
- **A + C had the smallest drawdown above $3,000.** Net was $3,116.92, drawdown $1,323.04 and use 47.48%. Only $45.16 of median annual profit came from 2025. With stricter execution, net fell to $2,720.78. Doubling friction brought it to $2,274.59.
- **A + C + D produced the smallest overall drawdown of the new variants.** Drawdown remained $49.54 above the target. It cost about $681 of profit relative to control and left use at 45.57%. Across fixed times profit ranged from $2,538.86 to $3,054.75. Its randomized median was $2,818.37 with $1,252.36 drawdown. It bought a median 1,113.5 allocations across 328 buying days and 487 active days. The adjusted lower bound for weekly drawdown improvement was negative for every variant.
- **B hurt results.** Adding sector limits reduced profit across all 16 matched pairs. At second zero, information technology accounted for $1,600.32 of the $1,810.39 net reduction in B versus control. In particular, MU accounted for $882.68. These are portfolio differences including displaced trades on one schedule, with names identified after scoring.
- **C and D were inconsistent.** Adaptive multipliers reduced drawdown in 13 of 16 comparisons and the drawdown rule in 11, yet both cut profit in all 16. D alone had a higher 2026 drawdown of $1,429.09. E alone held morning use at 50.26%, but increased drawdown to $1,422.28 and averaged only 49.81% during trading hours. All five combined earned $893.04 with $1,489.97 drawdown. Avoid the combined version.

**Next study.** Separate the benefit of avoiding correlated downside moves from the cost of capping stocks that rise together. Predefine a downside-only correlation rule, compare it with unchanged 031 GC on new observations and record what the displaced trades would have earned. Avoid choosing favorable entry seconds. Leave the existing strategy and worker untouched.

## Design

The control is [031 A(2.5×)C](SCALING_031.md), saved as GC. It uses a 2.5× target on confirmed weekly and event entries and sizes them by the prior results of each strategy or event group in comparable market conditions. Confidence comes from trades closed strictly before the decision date. The 029 D capped and 031 A(2.5×)BC comparisons are outside the 31 new configurations. The five letters in the tables below refer only to this study.

| Rule | Implementation |
|---|---|
| A · Correlated positions | Use the previous 60 daily returns and require 40 matching observations. At each new order, cap the stock and existing peers with return correlations of at least 0.60 at $2,500 in total. Raise weekly targets 25% for names without another correlated weekly nominee. The limit is checked from each proposed name's perspective, so it does not cap an entire connected network. |
| B · Sector limits | Cap the new stock's sector at $2,000 or $3,000 when the prior five-session median return among then-active members is positive. Raise a weekly target 25% if the stock is its sector's only nominee and that sector is positive. The older $2,500 event sector check still applies. |
| C · Adaptive confirmation | Start at 2.5× and check SPY's prior close below its 20-day average and trailing ten-session daily volatility above 1.5%. Use 1.5× with one flag and 1× with both. Across 100 weekly entry dates, 60 used 2.5×, 31 used 1.5× and nine used 1×. |
| D · Drawdown protection | Compare the prior account close with the highest of the last 20 closes, including $10,000 during warm-up. Once the decline reaches $350, size new weekly and event orders at 65%. From $600, use 45%. A peak can roll out of the window. Existing holdings keep their exits. This cannot guarantee a hard loss limit. |
| E · Independent votes | For each weekly ticker, use the least similar pair of nominating baskets. Measure overlap as shared names divided by names in either basket. Use 2.5× below 50%, 1.75× for 50% to below 100%, and 1× for identical or single baskets. When C also applies, take the lower multiplier. Events already combine related votes. |

[Momentum Crashes](https://www.nber.org/papers/w20439) motivates the market state test. The cutoffs and combinations here are experimental. Weekly target increases apply before the $1,000 order ceiling. The portfolio reduction then applies before checking available room. Orders already submitted continue to reserve capital until expiry. The $2,000 ticker, $7,500 weekly-plus-event and $8,700 invested-cost ceilings remain in force. The shared insider, mean reversion and Friday orders remain unchanged.

## Evidence and comparisons

One continuous $10,000 account per path covers 488 US sessions from January 2, 2025 through December 11, 2026. All dates are exploratory. Use the same [historical earnings archive](PORTFOLIO_025.md) and [quote execution assumptions](BROKERS_026.md) as the prior study. There are 772 dated earnings file references across 386 mornings with a following session that week. Schedule changes can be missed. The insider panel ends in September 2026.

- Weekly polling uses IEX signals every 20 seconds from 09:31 until the 09:35 cutoff. Event decisions begin at 09:46, with 20 fixed start seconds from 0 to 19 and ten randomized daily schedules. The weekly polling schedule stays fixed. The 10:00 progressive buys and reserve basket are disabled.
- Use consolidated bid and ask history, one-second latency and 100 ms of full displayed depth. Simultaneous weekly orders in the same name must fit together. Sell at qualifying bids. Historical quotes cannot guarantee broker acceptance, fractional fills, queue priority or actual liquidity. The simulation includes spreads, an additional 0.08% per side, modeled regulatory and reporting charges, $2,376 in data fees and $80 for funding and withdrawal. Profits are before personal tax. Corporate actions use the earlier adjusted-price proxy.
- Use measures invested purchase cost after morning trading as a percentage of the starting balance. Time use integrates that cost between fills within regular hours. Overnight use samples closing holdings. Maximum drawdown is the largest drop from a previous closing high including starting capital. Intraday drawdown could be larger. A buy is a filled strategy allocation.
- The combined targets require net profit above $3,000, 50–60% morning use and drawdown at most $1,200. For each year require positive net, the same exposure range and drawdown ceiling. Choose the highest qualifying 2025 profit before checking 2026. Check actual simultaneous hits on individual paths, since separate medians can hide a failure. The [logged protocol](../QUANTLAB_EXPERIMENT_LOG.md) predates scoring.
- To assess uncertainty in drawdown reduction, average each week's changes across fixed starts, then use 5,000 paired circular four-week block samples with seed 27027. Recompute peak-to-trough loss at weekly closes on each resample. The lower bound is the 0.05/31 quantile of control drawdown minus candidate drawdown. It is a weekly sensitivity check, separate from the daily drawdown target. Repeated timing paths do not supply independent market samples.

## Paper readiness

The research account differs from the automatic worker. The [worker guide](../PAPER_WORKER_GUIDE.md) and the [actual sizing and order checks](../../src/quantlab/paper_basket.py) show fixed per-strategy limits and weekly slots. [Weekly entry observation](../../src/quantlab/weekly_watch.py) compares earlier pricing rules without controlling orders. It does not implement these confidence histories, risk overlays, scheduled earnings pipeline or portfolio accounting.

A paper candidate would need prospective earnings data with timestamps, a continuously updated reference ledger, order-by-order limits matching the worker, persistent peak and exposure state, and shadow comparisons through missed sessions, partial fills, stale inputs and restarts. Verify the research decision against actual observed quotes before considering a separately authorized paper change. Existing lots and exits belong to their original strategy. The present work has no order submission or worker startup path.

## Reproduction

Use the frozen [031 files](SCALING_031.md) and prior caches. Both commands are offline from the project root.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/run_032.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_032.py
```

Open `var/experiments/ql-cycle-032/report.html` for interactive comparisons. The same folder contains historical risk inputs, dated confidence estimates, daily, trade and order ledgers at second zero, strategy contributions, individual paths, stress scenarios, random schedules, weekly changes, input and result manifests and the decision file. Market data and account records stay local.

## All 31 configurations and three benchmarks

Medians over 20 fixed schedules. Hits count individual schedules achieving all three pooled targets together. Annual medians can differ from the combined median.

| Rules | 2025 net | 2026 net | Pooled net | Morning use | Drawdown | Fixed hits / 20 | Random hits / 10 |
|---|---:|---:|---:|---:|---:|---:|---:|
| 031 A(2.5×)C | $640.96 | $2,762.83 | $3,415.97 | 50.90% | $1,409.54 | 0 | 0 |
| 029 D capped | $452.68 | $1,402.93 | $1,878.97 | 41.61% | $1,008.14 | 0 | 0 |
| 031 A(2.5×)BC | $776.41 | $2,795.14 | $3,624.27 | 53.52% | $1,669.92 | 0 | 0 |
| A | $161.31 | $3,164.73 | $3,378.85 | 48.18% | $1,353.98 | 0 | 0 |
| B | -$355.81 | $1,931.00 | $1,588.55 | 44.35% | $1,475.65 | 0 | 0 |
| C | $666.25 | $2,476.82 | $3,153.59 | 49.78% | $1,371.11 | 0 | 0 |
| D | $522.45 | $2,518.24 | $3,025.94 | 48.44% | $1,429.09 | 0 | 0 |
| E | $549.12 | $2,723.81 | $3,271.21 | 50.26% | $1,422.28 | 0 | 0 |
| AB | -$710.19 | $1,966.81 | $1,251.01 | 43.02% | $1,542.64 | 0 | 0 |
| AC | $45.16 | $3,034.26 | $3,116.92 | 47.48% | $1,323.04 | 0 | 0 |
| AD | $100.74 | $2,928.91 | $2,989.89 | 46.35% | $1,353.84 | 0 | 0 |
| AE | -$47.29 | $3,148.38 | $3,137.46 | 47.84% | $1,481.68 | 0 | 0 |
| BC | -$507.46 | $1,805.42 | $1,288.89 | 43.45% | $1,361.49 | 0 | 0 |
| BD | -$451.94 | $1,696.18 | $1,269.23 | 42.67% | $1,382.97 | 0 | 0 |
| BE | -$471.16 | $2,010.20 | $1,533.10 | 43.74% | $1,474.61 | 0 | 0 |
| CD | $649.74 | $2,227.42 | $2,838.86 | 47.13% | $1,474.51 | 0 | 0 |
| CE | $504.74 | $2,362.99 | $2,863.18 | 49.20% | $1,364.72 | 0 | 0 |
| DE | $440.43 | $2,531.28 | $2,948.63 | 47.87% | $1,384.45 | 0 | 0 |
| ABC | -$847.77 | $1,878.53 | $1,044.96 | 42.44% | $1,587.36 | 0 | 0 |
| ABD | -$781.39 | $1,768.60 | $1,008.96 | 41.66% | $1,595.56 | 0 | 0 |
| ABE | -$803.05 | $1,997.52 | $1,193.64 | 42.73% | $1,576.94 | 0 | 0 |
| ACD | $32.89 | $2,714.18 | $2,734.56 | 45.57% | $1,249.54 | 0 | 0 |
| ACE | -$168.98 | $3,021.34 | $2,877.81 | 46.88% | $1,401.59 | 0 | 0 |
| ADE | -$118.29 | $2,910.73 | $2,773.55 | 46.00% | $1,402.58 | 0 | 0 |
| BCD | -$450.51 | $1,525.67 | $1,099.90 | 41.80% | $1,300.98 | 0 | 0 |
| BCE | -$518.27 | $1,793.92 | $1,263.16 | 42.88% | $1,367.01 | 0 | 0 |
| BDE | -$564.04 | $1,865.94 | $1,336.07 | 42.08% | $1,411.25 | 0 | 0 |
| CDE | $476.14 | $2,117.82 | $2,569.42 | 46.60% | $1,442.72 | 0 | 0 |
| ABCD | -$753.73 | $1,641.35 | $894.57 | 40.97% | $1,497.19 | 0 | 0 |
| ABCE | -$853.69 | $1,855.35 | $1,011.77 | 42.19% | $1,574.88 | 0 | 0 |
| ABDE | -$851.43 | $1,846.58 | $1,009.24 | 41.38% | $1,606.34 | 0 | 0 |
| ACDE | -$183.47 | $2,717.25 | $2,518.46 | 44.89% | $1,297.21 | 0 | 0 |
| BCDE | -$483.29 | $1,608.04 | $1,138.18 | 41.15% | $1,309.14 | 0 | 0 |
| ABCDE | -$765.60 | $1,651.12 | $893.04 | 40.66% | $1,489.97 | 0 | 0 |

## Exposure, drawdown and activity

Use and closing drawdown are shown by year. Other columns are pooled. Fractional counts are the midpoint of two schedules.

| Rules | 2025 use | 2026 use | 2025 DD | 2026 DD | Time use | Overnight | Buys | Buy days | Active days | Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 031 A(2.5×)C | 53.11% | 48.63% | $1,409.54 | $1,241.66 | 50.45% | 39.63% | 1084.5 | 328 | 487 | $3,452.77 |
| 029 D capped | 44.64% | 38.34% | $989.47 | $1,004.78 | 41.18% | 32.17% | 1324.5 | 336.5 | 487 | $3,318.23 |
| 031 A(2.5×)BC | 55.79% | 51.14% | $1,669.92 | $1,532.61 | 53.07% | 41.82% | 1029.5 | 321 | 487 | $3,489.89 |
| A | 48.49% | 47.95% | $1,353.98 | $708.02 | 47.78% | 37.54% | 1042 | 327 | 487 | $3,409.00 |
| B | 46.57% | 42.13% | $1,475.65 | $578.03 | 43.94% | 34.38% | 995.5 | 330.5 | 487 | $3,347.28 |
| C | 51.82% | 47.68% | $1,214.49 | $1,371.11 | 49.34% | 38.74% | 1143 | 330 | 487 | $3,438.85 |
| D | 50.03% | 46.71% | $1,293.56 | $1,429.09 | 48.01% | 37.83% | 1122 | 328 | 487 | $3,402.40 |
| E | 52.75% | 47.68% | $1,422.28 | $1,262.66 | 49.81% | 39.13% | 1126.5 | 328 | 487 | $3,438.64 |
| AB | 43.73% | 42.31% | $1,542.64 | $580.85 | 42.62% | 33.36% | 963 | 327 | 487 | $3,320.17 |
| AC | 47.88% | 47.16% | $1,323.04 | $787.84 | 47.07% | 37.00% | 1093 | 327 | 487 | $3,399.84 |
| AD | 46.20% | 46.60% | $1,353.84 | $845.20 | 45.96% | 36.21% | 1072 | 326 | 487 | $3,370.58 |
| AE | 48.80% | 46.88% | $1,481.68 | $688.77 | 47.44% | 37.22% | 1080 | 329 | 487 | $3,399.26 |
| BC | 45.67% | 41.14% | $1,361.49 | $578.03 | 43.03% | 33.64% | 1044 | 332 | 487 | $3,336.33 |
| BD | 43.91% | 41.36% | $1,382.97 | $622.11 | 42.27% | 33.16% | 1019 | 331 | 487 | $3,311.65 |
| BE | 46.33% | 41.11% | $1,474.61 | $578.15 | 43.32% | 33.87% | 1027 | 331 | 487 | $3,334.34 |
| CD | 48.98% | 45.07% | $1,133.46 | $1,474.51 | 46.72% | 36.79% | 1161.5 | 330 | 487 | $3,384.59 |
| CE | 51.54% | 46.75% | $1,260.07 | $1,364.72 | 48.76% | 38.31% | 1169.5 | 330 | 487 | $3,424.50 |
| DE | 49.79% | 45.80% | $1,301.36 | $1,384.45 | 47.45% | 37.40% | 1161.5 | 328 | 487 | $3,392.10 |
| ABC | 43.44% | 41.41% | $1,587.36 | $580.75 | 42.03% | 32.89% | 1001.5 | 328 | 487 | $3,314.52 |
| ABD | 41.90% | 41.55% | $1,595.56 | $634.16 | 41.27% | 32.36% | 992 | 326 | 487 | $3,291.52 |
| ABE | 44.07% | 41.36% | $1,576.94 | $580.85 | 42.32% | 33.14% | 997.5 | 327 | 487 | $3,312.86 |
| ACD | 45.53% | 45.54% | $1,249.54 | $900.76 | 45.18% | 35.52% | 1113.5 | 328 | 487 | $3,359.95 |
| ACE | 47.71% | 46.03% | $1,401.59 | $724.16 | 46.47% | 36.47% | 1116 | 328 | 487 | $3,385.73 |
| ADE | 46.33% | 45.63% | $1,402.58 | $788.97 | 45.60% | 35.87% | 1107 | 328 | 487 | $3,361.56 |
| BCD | 43.23% | 40.30% | $1,300.98 | $664.27 | 41.41% | 32.45% | 1057 | 332.5 | 487 | $3,300.37 |
| BCE | 45.40% | 40.26% | $1,367.01 | $580.19 | 42.46% | 33.17% | 1065 | 333 | 487 | $3,324.04 |
| BDE | 43.73% | 40.40% | $1,411.25 | $608.18 | 41.67% | 32.67% | 1055 | 332 | 487 | $3,300.98 |
| CDE | 48.75% | 44.30% | $1,161.27 | $1,442.72 | 46.19% | 36.38% | 1186.5 | 330 | 487 | $3,372.34 |
| ABCD | 41.30% | 40.70% | $1,497.19 | $668.15 | 40.59% | 31.81% | 1028.5 | 329 | 487 | $3,282.49 |
| ABCE | 43.61% | 40.76% | $1,574.88 | $580.85 | 41.79% | 32.70% | 1029 | 328 | 487 | $3,307.79 |
| ABDE | 42.10% | 40.76% | $1,606.34 | $616.22 | 40.99% | 32.17% | 1022 | 326 | 487 | $3,284.99 |
| ACDE | 45.26% | 44.51% | $1,297.21 | $819.06 | 44.50% | 34.97% | 1135.5 | 329 | 487 | $3,345.16 |
| BCDE | 42.89% | 39.29% | $1,309.14 | $651.83 | 40.76% | 31.91% | 1080.5 | 333 | 487 | $3,287.28 |
| ABCDE | 41.37% | 40.12% | $1,489.97 | $644.88 | 40.28% | 31.58% | 1051.5 | 329 | 487 | $3,275.61 |

## Timing, stress and uncertainty

SD measures variation of net profit across the 20 fixed schedules. Random columns summarize ten daily randomized schedules. Stress numbers are absolute median after-cost profit. Slow uses five seconds of latency. Strict requires twice the depth held for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Each stress tests seconds 0, 5, 10 and 15. The final column is the adjusted lower bound of the reduction in weekly closing drawdown.

| Rules | SD | Random net | Random use | Random DD | Slow | Strict | Double | DD reduction bound |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 031 A(2.5×)C | $152.83 | $3,459.01 | 50.84% | $1,403.54 | $3,428.47 | $2,895.99 | $2,510.04 | $0.00 |
| 029 D capped | $214.57 | $1,937.37 | 41.59% | $1,024.54 | $2,056.53 | $1,765.10 | $1,117.94 | -$322.86 |
| 031 A(2.5×)BC | $189.70 | $3,657.77 | 53.48% | $1,671.79 | $3,703.21 | $3,070.27 | $2,610.22 | -$977.89 |
| A | $172.20 | $3,401.64 | 48.19% | $1,379.25 | $3,465.99 | $2,915.85 | $2,464.99 | -$541.53 |
| B | $118.54 | $1,620.54 | 44.37% | $1,473.67 | $1,621.30 | $1,120.88 | $637.63 | -$1,521.86 |
| C | $154.39 | $3,190.16 | 49.75% | $1,340.03 | $3,156.47 | $2,646.92 | $2,222.16 | -$389.49 |
| D | $134.43 | $3,082.42 | 48.42% | $1,409.31 | $2,962.25 | $2,640.25 | $2,104.20 | -$540.88 |
| E | $163.15 | $3,326.04 | 50.25% | $1,427.57 | $3,316.86 | $2,839.43 | $2,350.29 | -$336.36 |
| AB | $127.94 | $1,287.75 | 43.00% | $1,541.22 | $1,357.16 | $833.70 | $406.41 | -$1,596.19 |
| AC | $168.97 | $3,140.18 | 47.51% | $1,335.22 | $3,189.56 | $2,720.78 | $2,274.59 | -$551.59 |
| AD | $144.62 | $3,135.47 | 46.36% | $1,356.33 | $3,124.12 | $2,649.91 | $2,046.65 | -$608.22 |
| AE | $157.49 | $3,117.47 | 47.81% | $1,533.02 | $3,192.15 | $2,734.23 | $2,281.50 | -$568.66 |
| BC | $101.81 | $1,327.81 | 43.42% | $1,376.23 | $1,297.55 | $910.30 | $486.71 | -$1,495.46 |
| BD | $100.46 | $1,301.10 | 42.68% | $1,386.09 | $1,251.82 | $865.79 | $456.97 | -$1,496.54 |
| BE | $124.33 | $1,553.76 | 43.74% | $1,473.89 | $1,536.65 | $1,122.47 | $649.50 | -$1,566.35 |
| CD | $171.33 | $2,881.09 | 47.18% | $1,446.08 | $2,819.55 | $2,467.36 | $1,891.66 | -$698.11 |
| CE | $161.35 | $2,898.54 | 49.18% | $1,329.62 | $2,894.61 | $2,421.12 | $1,920.50 | -$533.09 |
| DE | $152.18 | $2,971.07 | 47.95% | $1,365.45 | $2,929.92 | $2,653.91 | $1,976.95 | -$692.62 |
| ABC | $128.19 | $1,059.25 | 42.43% | $1,597.73 | $1,107.80 | $614.84 | $93.00 | -$1,630.34 |
| ABD | $92.65 | $1,038.20 | 41.64% | $1,607.04 | $1,056.28 | $518.18 | $205.54 | -$1,740.35 |
| ABE | $129.07 | $1,222.86 | 42.73% | $1,572.16 | $1,277.97 | $781.09 | $362.89 | -$1,657.47 |
| ACD | $133.33 | $2,818.37 | 45.47% | $1,252.36 | $2,820.67 | $2,381.52 | $1,898.73 | -$600.75 |
| ACE | $154.65 | $2,871.11 | 46.85% | $1,486.28 | $2,927.18 | $2,489.56 | $2,035.48 | -$615.09 |
| ADE | $119.97 | $2,868.96 | 45.94% | $1,482.38 | $2,804.05 | $2,506.95 | $1,953.97 | -$590.40 |
| BCD | $92.07 | $1,137.51 | 41.81% | $1,272.09 | $1,070.91 | $716.90 | $336.85 | -$1,575.15 |
| BCE | $109.35 | $1,284.01 | 42.83% | $1,364.90 | $1,239.09 | $890.05 | $465.83 | -$1,471.83 |
| BDE | $119.55 | $1,333.94 | 42.17% | $1,412.42 | $1,238.20 | $912.25 | $452.16 | -$1,488.68 |
| CDE | $180.54 | $2,592.72 | 46.65% | $1,412.12 | $2,579.46 | $2,241.13 | $1,594.56 | -$883.37 |
| ABCD | $95.64 | $957.11 | 40.96% | $1,534.43 | $903.76 | $437.31 | $21.37 | -$1,634.10 |
| ABCE | $130.09 | $1,026.75 | 42.20% | $1,585.50 | $1,073.44 | $608.90 | $102.25 | -$1,598.81 |
| ABDE | $98.90 | $1,049.47 | 41.35% | $1,634.33 | $1,026.13 | $549.79 | $215.06 | -$1,752.03 |
| ACDE | $128.86 | $2,592.95 | 44.76% | $1,379.60 | $2,604.13 | $2,215.95 | $1,713.41 | -$607.05 |
| BCDE | $103.40 | $1,163.85 | 41.23% | $1,297.10 | $1,059.13 | $762.09 | $350.69 | -$1,482.74 |
| ABCDE | $109.86 | $923.66 | 40.64% | $1,522.31 | $889.57 | $469.86 | $19.77 | -$1,578.77 |

## What each change contributed

Each comparison adds one rule while holding the others fixed. Counts show the number of improvements across 16 matched pairs. The final three columns show median differences.

| Rule | Net up | Use up | DD down | Timing SD down | Random net up | Net change | Use change | DD change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 1 | 0 | 5 | 7 | 2 | -$190.21 | -1.44 pp | $63.20 |
| B | 0 | 0 | 4 | 16 | 0 | -$1,795.87 | -5.25 pp | $80.69 |
| C | 0 | 0 | 13 | 8 | 0 | -$255.21 | -0.89 pp | -$81.04 |
| D | 0 | 0 | 11 | 14 | 0 | -$304.25 | -1.78 pp | -$59.19 |
| E | 3 | 0 | 6 | 4 | 3 | -$67.34 | -0.57 pp | $9.47 |
