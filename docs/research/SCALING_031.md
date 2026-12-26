# 031 · Scaling confirmed stock picks

**No variant met the drawdown requirement.** Ten of the 63 configurations beat the control on median net profit and averaged 50–60% invested separately in both years. Their smallest pooled drawdown was $1,550.32, 53.8% higher than the $1,008.14 benchmark. The planned ceiling was $1,108.96. Retain the research control. No app, paper worker or account changes.

## What worked and what it cost

**Highest net profit.** A(2.5×)BC combines larger confirmed positions, flexible limits and recent strategy performance. It earned $3,624.27 after modeled costs, up $1,745.30 or 92.9% from the control. It averaged 53.52% invested after morning trading, 53.07% during market hours and 41.82% overnight. Its median closing drawdown grew to $1,669.92, up $661.78 or 65.6%. It recorded a median 1,029.5 filled allocations over 321 buying days and 487 active sessions, with $3,489.89 of modeled costs. The profit improvement came with larger positions and fewer fills.

| Portfolio | 2025 profit | 2026 profit | 2025 use | 2026 use | Pooled net | Pooled drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Capped 029 D | $452.68 | $1,402.93 | 44.64% | 38.34% | $1,878.97 | $1,008.14 |
| A(2×) | $668.06 | $2,448.47 | 51.33% | 47.15% | $3,136.76 | $1,302.72 |
| A(2.5×)C | $640.96 | $2,762.83 | 53.11% | 48.63% | $3,415.97 | $1,409.54 |
| A(1.5×)BCD | $463.87 | $2,583.87 | 54.56% | 50.34% | $3,030.21 | $1,550.32 |
| A(2.5×)BC | $776.41 | $2,795.14 | 55.79% | 51.14% | $3,624.27 | $1,669.92 |
| A(2.5×)BCDE | $355.23 | $2,991.64 | 60.30% | 55.49% | $3,295.69 | $1,877.41 |

**Timing and stress.** A(2.5×)BC beat the capped control on each of 20 fixed and ten random schedules in each year. Across both years its median paired lead remained $1,651.20 under longer latency, $1,366.61 with stricter fills, $1,486.05 at double friction and $1,361.52 after omitting the best incremental week on each path. Fixed-start profit dispersion fell from $214.57 to $189.70, while random-schedule dispersion rose from $143.90 to $210.17. Its adjusted lower bound was −$2,162.45. No variant cleared the uncertainty test. No 2025 configuration met all selection conditions, so the 2026 rankings are descriptive.

**Concentration.** The leading portfolio gained relative to control in 57 of 102 weeks averaged across fixed offsets. The best incremental week ended May 8, 2026 (+$348.96) and the worst ended June 26, 2026 (−$467.63). At second zero, QCOM, INTC, HPE, APP and MU contributed $1,545.07 of its $1,694.47 incremental trading profit, about 91%. This is attribution on one schedule, with names identified after the test. The adaptive and mix weekly strategies gained $1,120.58 and $1,192.32. Joint and followers gave up $379.88 and $243.22. The largest second-zero closing drawdown ran from January 23 to April 21, 2025. Only 64 of 488 mornings ended in the target range on that path, with 183 below and 241 above. Averages conceal wide daily variation.

**Which changes helped?** Adding 2× or 2.5× confirmation raised net in every one of 16 comparisons each, but raised drawdown in every one as well. Flexible caps increased both in all 32 comparisons. Confidence improved net in 30 of 32. Progressive buying helped net in only six of 32, with worse drawdown in all 32. Filtering the reserve reduced the available nominations from 2,664 to 875. The reserve still hurt profit in every comparison. On its own the basket lost a median $606.82 directly. Combined with the other four rules at 2.5×, it lost $206.08 directly.

**Next decision.** Test concentration limits on the confirmed weekly positions before increasing risk. Compare A(2.5×)C against a version with a sector cap and smaller increases when several stocks move together. This version without flexible caps retained much of the leading portfolio's gain while giving up $208.30 in profit and cutting drawdown by $260.39. Its 2026 utilization still missed the target. Preserve future dates for validation.

## Design

Each path starts with $10,000 and runs continuously over 488 US sessions from January 2, 2025 through December 11, 2026. All dates have already been studied. These are exploratory simulations, with no untouched market history available within the requested years.

**Control.** Use [029 D with the original $3,000 event ceiling](ALLOCATION_029.md). This combines the existing research versions of the adaptive, mix, followers and joint weekly plans with shared insider and mean-reversion trades, Friday trades, older event signals and scheduled earnings entries. The old and scheduled event groups target $1,000 and $500 respectively, with a defensive reduction for scheduled earnings. When weekly use is low a stronger event group can receive more room and larger targets within the ceiling. The [030 D reference](CAPITAL_030.md) adds a 1.5× boost on confirmed event targets, capped at $1,000. Both are research portfolios.

The five changes apply to the control. Use one A setting at most. All 15 combinations without A plus the 16 combinations at each of its three levels give 63 distinct configurations. For compatibility with the earlier single-letter study files, raw CSVs use A, F, G for the three levels. The report expands them.

| Change | Entry and sizing logic |
|---|---|
| A · Confirmation | Increase a weekly order when at least two weekly strategies nominate the same stock. For events, require at least two families using the 030 definitions. Correlated peer rules count once. Passive calendar listings add no votes. Multiply the normal target by 1.5, 2 or 2.5 before applying caps. Overlapping strategies can still share economic risks. |
| B · Flexible limits | Require at least three weekly nominations or a confirmed event. Boost the requested amount by at least 1.5× with a $1,500 order cap and $2,500 total ticker cap. Take the larger of A and B before confidence sizing. Other orders keep $1,000 and $2,000 limits. Existing portfolio and event group ceilings remain in force. |
| C · Strategy confidence | Use simulated control trades at second zero, including only exits strictly before today's open. Separate each weekly strategy and each event group by whether SPY closed above its 20-day moving average before the entry. In today's matching state, use the most recent 12 returns net of direct costs, at least six. A positive average multiplies size by 1.5 and a negative one by 0.75. Otherwise hold size unchanged. Apply this after confirmation and before caps. |
| D · Progressive buying | Check 10:00 ET over the first three sessions before the scheduled weekly exit. Require an existing adaptive, mix or followers position. Ignore joint positions in this signal because their early exit can change. Require a bid at least 0.25% over the combined cost basis and at least today's open. Exclude imminent known earnings. Submit once per ticker per weekly exit for up to the invested cost, $1,000 and remaining capacity. Keep the original exit and require combined sale depth. Weekly additions request at least $150 before shared capital checks. Remaining room can trim the fill to the weekly minimum of $1. |
| E · Market-conditioned reserve | Keep screened [030 reserve nominations](CAPITAL_030.md) only if SPY closed above its 20-day average and the median five-session return in the stock's sector was positive through yesterday, using historical membership. At 10:00 include D's full pending budgets. If committed capital is below $5,000, target $5,800 with up to four reserve positions of $1,000 each. Exit 15 minutes before the close on the third session or the last session of the week, whichever comes first. |

[Moskowitz and Grinblatt](https://onlinelibrary.wiley.com/doi/full/10.1111/0022-1082.00146) motivate testing sector strength. SPY qualified on 308 of the 488 mornings. The five-day filter and the sizing rules here are new hypotheses. The reserve still inherits the prior data-informed minimum volatility screen. Missing delisting proceeds and changes in sector classification remain limitations.

## Data and execution

- The [025 archived earnings calendar](PORTFOLIO_025.md) uses 772 dated file references on 386 mornings with another session in the same week. Only explicit after-close and next-session premarket releases known by 09:15 ET qualify. The [archive](https://github.com/wchen9/OhEarningsCal/tree/0d6ba365743f873c4c228997bb08a73863849120) uses commit timestamps as availability proxies. Schedule revisions, other announcements during the holding period and unconfirmed release times can still matter. The insider panel ends in September 2026.
- Keep the [026 quote model](BROKERS_026.md) with IEX opening signals and consolidated historical bid/ask checks. Weekly polls start at 09:31 every 20 seconds and end before 09:35. Weekly siblings must fit the displayed size together. The new [historical SIP](https://docs.alpaca.markets/us/reference/stockquotes-1) cache contains 2,935,599 quote updates across 3,995 symbol-date windows on 300 mornings for 401 stocks. The 34 empty windows cannot trigger an addition. Cached opens map prices to the daily valuation scale. Old and scheduled earnings quotes and the 030 reserve tape remain frozen.
- For 09:46 event and 10:00 supplemental entries require a valid quote under five seconds old, spread no more than 0.2% of ask and ask within 1% of the open. Cap the limit at the lower of 0.05% above the ask and 1% above the open, rounded down to cents. Orders arrive after one second and expire at the end of their minute. Require full displayed depth for 100 ms. Resting orders can pay their limit. Exits check displayed bids. Quote evidence cannot guarantee actual fractional fills, routing, partial execution or queue priority.
- Hold $1,300 cash in reserve. Weekly plus supplemental holdings are capped at $7,500, insider and shared trades at $900, Friday at $300 and total invested cost at $8,700. Event and progressive orders respect $2,500 of sector headroom. Reserve positions sit outside the $3,000 primary event pool. Unfilled orders reserve capital through expiry. Limits are applied to nominal targets in the original order of submission, so a larger early order can crowd out another trade.
- Include the spread in fill prices, an additional 0.08% per side, date-specific modeled regulatory and reporting charges, $2,376 for data and $80 for funding and withdrawal. Figures are USD before personal tax. The previous adjusted-price proxy for corporate actions remains in place. These fees are held fixed for comparison with prior simulations.
- Morning utilization is average invested cost after morning orders divided by $10,000. Time use integrates that cost between fills within regular hours, allowing for shortened sessions. Overnight exposure uses closing holdings. Drawdown uses daily closing equity including starting capital. Intraday losses could be larger. A buy is a filled strategy allocation, including a separate addition to an existing holding. Active days include carried positions.

## Decision rules

Apply the [logged criteria](../QUANTLAB_EXPERIMENT_LOG.md) to all 63 variants. Use 20 fixed start seconds from 0 to 19 at 09:46 and the same offset at 10:00, plus ten matched random daily schedules. The weekly polling clock stays fixed. For each year and pooled, require higher median net profit, 50–60% morning use, at most 10% more median closing drawdown and at least 15 fixed and seven randomized profit wins. Select the highest-profit qualifying 2025 variant and check 2026. Retain the control if none qualifies.

Also require positive paired improvement in each execution stress and after dropping each path's strongest relative week. Require a positive lower bound at 0.05/63 using 5,000 circular four-week resamples of the timing-averaged paired weekly changes. This accounts only for this cycle's candidates. Different entry schedules share the same underlying market history. Independent annual medians need not sum to the pooled median.

## Results for every configuration

Figures show medians over 20 fixed start times. Wins compare the portfolio with capped 029 D at the same second. SD measures how much pooled net profit varies across starts.

| Rules | 2025 net | 2026 net | Pooled net | Morning use | Drawdown | SD | 2025 wins | 2026 wins | Pooled wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | $452.68 | $1,402.93 | $1,878.97 | 41.61% | $1,008.14 | $214.57 | - | - | - |
| 030 D | $505.71 | $1,422.20 | $1,941.02 | 41.72% | $997.97 | $197.22 | 20 | 20 | 20 |
| A(1.5×) | $587.50 | $2,096.06 | $2,708.49 | 46.95% | $1,207.92 | $238.43 | 19 | 20 | 20 |
| A(2×) | $668.06 | $2,448.47 | $3,136.76 | 49.33% | $1,302.72 | $219.25 | 20 | 20 | 20 |
| A(2.5×) | $679.35 | $2,521.46 | $3,222.88 | 50.40% | $1,382.94 | $213.20 | 20 | 20 | 20 |
| B | $763.94 | $2,029.28 | $2,798.77 | 47.71% | $1,342.93 | $223.09 | 20 | 20 | 20 |
| C | $490.42 | $1,705.27 | $2,192.72 | 44.72% | $1,241.85 | $223.61 | 14 | 20 | 20 |
| D | $424.04 | $1,523.80 | $1,940.86 | 43.41% | $1,059.80 | $205.78 | 3 | 20 | 19 |
| E | -$45.69 | $1,289.96 | $1,295.73 | 48.61% | $1,071.80 | $309.68 | 0 | 0 | 0 |
| A(1.5×)B | $552.01 | $2,329.38 | $2,870.41 | 49.48% | $1,495.87 | $220.86 | 17 | 20 | 20 |
| A(2×)B | $754.41 | $2,541.89 | $3,341.25 | 52.27% | $1,567.87 | $243.56 | 20 | 20 | 20 |
| A(2.5×)B | $782.21 | $2,614.64 | $3,454.78 | 53.15% | $1,638.03 | $233.96 | 20 | 20 | 20 |
| A(1.5×)C | $528.82 | $2,349.13 | $2,881.81 | 48.74% | $1,232.20 | $189.63 | 17 | 20 | 20 |
| A(2×)C | $474.14 | $2,591.36 | $3,068.29 | 50.35% | $1,384.36 | $174.78 | 7 | 20 | 20 |
| A(2.5×)C | $640.96 | $2,762.83 | $3,415.97 | 50.90% | $1,409.54 | $152.83 | 20 | 20 | 20 |
| A(1.5×)D | $471.80 | $2,116.58 | $2,605.40 | 48.54% | $1,346.17 | $218.39 | 12 | 20 | 20 |
| A(2×)D | $548.46 | $2,465.56 | $3,014.01 | 50.61% | $1,504.90 | $227.40 | 14 | 20 | 20 |
| A(2.5×)D | $575.97 | $2,562.24 | $3,138.93 | 51.35% | $1,512.56 | $217.82 | 17 | 20 | 20 |
| A(1.5×)E | $258.73 | $2,035.27 | $2,363.20 | 52.43% | $1,281.58 | $302.45 | 0 | 20 | 20 |
| A(2×)E | $425.11 | $2,410.76 | $2,905.97 | 54.23% | $1,363.36 | $255.06 | 4 | 20 | 20 |
| A(2.5×)E | $426.61 | $2,507.02 | $3,019.83 | 55.04% | $1,440.21 | $244.36 | 5 | 20 | 20 |
| BC | $711.79 | $2,276.87 | $2,976.49 | 49.85% | $1,553.70 | $180.04 | 20 | 20 | 20 |
| BD | $640.88 | $2,113.22 | $2,768.40 | 49.14% | $1,430.18 | $232.87 | 20 | 20 | 20 |
| BE | $277.69 | $1,945.50 | $2,312.14 | 53.07% | $1,422.52 | $326.60 | 2 | 20 | 20 |
| CD | $430.47 | $1,813.98 | $2,243.57 | 46.54% | $1,250.51 | $202.11 | 6 | 20 | 20 |
| CE | $110.02 | $1,622.59 | $1,727.43 | 50.48% | $1,242.66 | $275.52 | 0 | 20 | 3 |
| DE | $0.67 | $1,384.14 | $1,440.19 | 49.83% | $1,115.90 | $282.48 | 0 | 7 | 0 |
| A(1.5×)BC | $612.75 | $2,479.76 | $3,077.75 | 51.25% | $1,543.79 | $171.25 | 20 | 20 | 20 |
| A(2×)BC | $625.24 | $2,761.65 | $3,390.67 | 52.78% | $1,700.65 | $175.54 | 20 | 20 | 20 |
| A(2.5×)BC | $776.41 | $2,795.14 | $3,624.27 | 53.52% | $1,669.92 | $189.70 | 20 | 20 | 20 |
| A(1.5×)BD | $389.14 | $2,333.14 | $2,718.49 | 50.93% | $1,615.81 | $206.84 | 3 | 20 | 20 |
| A(2×)BD | $535.16 | $2,528.70 | $3,103.08 | 53.44% | $1,743.47 | $232.53 | 16 | 20 | 20 |
| A(2.5×)BD | $659.53 | $2,676.77 | $3,343.12 | 53.97% | $1,741.01 | $222.41 | 20 | 20 | 20 |
| A(1.5×)BE | $182.54 | $2,263.18 | $2,427.40 | 54.34% | $1,569.63 | $274.90 | 0 | 20 | 20 |
| A(2×)BE | $431.44 | $2,551.63 | $3,048.54 | 56.65% | $1,625.59 | $289.33 | 8 | 20 | 20 |
| A(2.5×)BE | $500.96 | $2,686.97 | $3,251.59 | 57.18% | $1,695.84 | $267.04 | 16 | 20 | 20 |
| A(1.5×)CD | $402.37 | $2,457.85 | $2,834.60 | 50.04% | $1,319.92 | $165.55 | 3 | 20 | 20 |
| A(2×)CD | $376.00 | $2,670.57 | $3,030.00 | 51.38% | $1,498.04 | $149.50 | 3 | 20 | 20 |
| A(2.5×)CD | $540.77 | $2,900.97 | $3,412.79 | 51.84% | $1,559.54 | $142.69 | 17 | 20 | 20 |
| A(1.5×)CE | $227.94 | $2,341.40 | $2,591.69 | 53.68% | $1,273.63 | $211.97 | 0 | 20 | 20 |
| A(2×)CE | $201.98 | $2,597.77 | $2,827.73 | 54.84% | $1,443.67 | $187.39 | 0 | 20 | 20 |
| A(2.5×)CE | $362.30 | $2,756.43 | $3,140.91 | 55.17% | $1,468.30 | $194.79 | 0 | 20 | 20 |
| A(1.5×)DE | $152.58 | $2,080.72 | $2,302.77 | 53.58% | $1,400.20 | $297.13 | 0 | 20 | 20 |
| A(2×)DE | $285.07 | $2,426.95 | $2,760.86 | 55.31% | $1,548.45 | $279.41 | 0 | 20 | 20 |
| A(2.5×)DE | $316.86 | $2,570.12 | $2,942.01 | 55.92% | $1,556.01 | $267.82 | 0 | 20 | 20 |
| BCD | $573.77 | $2,383.42 | $2,921.54 | 51.41% | $1,558.65 | $174.57 | 17 | 20 | 20 |
| BCE | $309.22 | $2,267.41 | $2,561.67 | 54.72% | $1,552.27 | $272.67 | 0 | 20 | 20 |
| BDE | $268.15 | $2,045.02 | $2,359.83 | 54.29% | $1,472.35 | $314.48 | 0 | 20 | 20 |
| CDE | $78.13 | $1,744.26 | $1,807.97 | 52.05% | $1,263.10 | $266.14 | 0 | 20 | 5 |
| A(1.5×)BCD | $463.87 | $2,583.87 | $3,030.21 | 52.44% | $1,550.32 | $139.37 | 11 | 20 | 20 |
| A(2×)BCD | $468.72 | $2,825.07 | $3,306.76 | 53.68% | $1,802.71 | $155.11 | 9 | 20 | 20 |
| A(2.5×)BCD | $618.73 | $2,937.00 | $3,522.35 | 54.36% | $1,832.16 | $170.20 | 19 | 20 | 20 |
| A(1.5×)BCE | $283.02 | $2,492.01 | $2,819.05 | 55.68% | $1,554.48 | $212.48 | 0 | 20 | 20 |
| A(2×)BCE | $380.72 | $2,814.47 | $3,215.73 | 56.84% | $1,766.02 | $202.87 | 3 | 20 | 20 |
| A(2.5×)BCE | $549.64 | $2,832.11 | $3,405.79 | 57.33% | $1,732.49 | $221.25 | 19 | 20 | 20 |
| A(1.5×)BDE | $27.03 | $2,289.00 | $2,341.09 | 55.54% | $1,663.03 | $274.49 | 0 | 20 | 20 |
| A(2×)BDE | $228.87 | $2,556.73 | $2,812.96 | 57.59% | $1,792.21 | $281.32 | 0 | 20 | 20 |
| A(2.5×)BDE | $378.59 | $2,740.20 | $3,167.72 | 57.98% | $1,781.53 | $258.57 | 3 | 20 | 20 |
| A(1.5×)CDE | $91.72 | $2,447.76 | $2,538.02 | 54.75% | $1,371.20 | $213.21 | 0 | 20 | 20 |
| A(2×)CDE | $121.35 | $2,688.99 | $2,818.20 | 55.82% | $1,549.51 | $174.23 | 0 | 20 | 20 |
| A(2.5×)CDE | $271.33 | $2,893.29 | $3,126.85 | 56.13% | $1,603.05 | $190.88 | 0 | 20 | 20 |
| BCDE | $227.95 | $2,346.25 | $2,585.01 | 56.10% | $1,556.36 | $258.86 | 0 | 20 | 20 |
| A(1.5×)BCDE | $150.49 | $2,599.51 | $2,746.84 | 56.69% | $1,577.40 | $196.53 | 0 | 20 | 20 |
| A(2×)BCDE | $194.25 | $2,870.65 | $3,088.40 | 57.57% | $1,856.72 | $185.42 | 1 | 20 | 20 |
| A(2.5×)BCDE | $355.23 | $2,991.64 | $3,295.69 | 58.09% | $1,877.41 | $213.51 | 2 | 20 | 20 |

## Exposure, drawdown and activity

Use and closing drawdown are shown by year. Other columns are pooled. Fractional counts are the midpoint of two schedules.

| Rules | 2025 use | 2026 use | 2025 DD | 2026 DD | Time use | Overnight | Buys | Buy days | Active days | Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | 44.64% | 38.34% | $989.47 | $1,004.78 | 41.18% | 32.17% | 1324.5 | 336.5 | 487 | $3,318.23 |
| 030 D | 44.72% | 38.45% | $989.47 | $983.50 | 41.29% | 32.23% | 1324.5 | 336.5 | 487 | $3,322.70 |
| A(1.5×) | 49.43% | 44.32% | $1,200.71 | $1,169.95 | 46.50% | 36.49% | 1251 | 333 | 487 | $3,404.73 |
| A(2×) | 51.33% | 47.15% | $1,302.72 | $1,193.24 | 48.88% | 38.33% | 1159.5 | 329 | 487 | $3,434.69 |
| A(2.5×) | 52.17% | 48.41% | $1,382.94 | $1,212.32 | 49.94% | 39.17% | 1085 | 328 | 487 | $3,445.94 |
| B | 50.54% | 44.69% | $1,316.08 | $1,342.75 | 47.26% | 37.15% | 1240.5 | 327.5 | 487 | $3,412.40 |
| C | 47.03% | 42.33% | $982.05 | $1,241.85 | 44.26% | 34.70% | 1291.5 | 335.5 | 487 | $3,367.33 |
| D | 46.61% | 40.08% | $1,059.80 | $1,009.38 | 42.92% | 33.50% | 1386.5 | 352 | 487 | $3,355.56 |
| E | 52.50% | 44.57% | $1,071.80 | $1,011.71 | 47.85% | 36.24% | 1475 | 368 | 487 | $3,550.57 |
| A(1.5×)B | 51.98% | 46.82% | $1,495.87 | $1,383.86 | 49.03% | 38.60% | 1219 | 326.5 | 487 | $3,441.70 |
| A(2×)B | 54.51% | 49.96% | $1,564.31 | $1,489.29 | 51.82% | 40.80% | 1114.5 | 323 | 487 | $3,478.67 |
| A(2.5×)B | 54.93% | 51.25% | $1,638.03 | $1,502.21 | 52.69% | 41.49% | 1037.5 | 323 | 487 | $3,484.43 |
| A(1.5×)C | 50.98% | 46.42% | $1,215.79 | $1,217.89 | 48.29% | 37.91% | 1191.5 | 331 | 487 | $3,423.93 |
| A(2×)C | 52.71% | 47.95% | $1,384.36 | $1,231.63 | 49.90% | 39.21% | 1132 | 330 | 487 | $3,447.20 |
| A(2.5×)C | 53.11% | 48.63% | $1,409.54 | $1,241.66 | 50.45% | 39.63% | 1084.5 | 328 | 487 | $3,452.77 |
| A(1.5×)D | 51.43% | 45.61% | $1,346.17 | $1,149.39 | 48.05% | 37.70% | 1300 | 346 | 487 | $3,435.74 |
| A(2×)D | 52.99% | 48.20% | $1,504.90 | $1,203.38 | 50.14% | 39.33% | 1200.5 | 342 | 487 | $3,458.36 |
| A(2.5×)D | 53.48% | 49.19% | $1,512.56 | $1,226.52 | 50.88% | 39.94% | 1120 | 339 | 487 | $3,464.23 |
| A(1.5×)E | 55.18% | 49.50% | $1,281.58 | $1,175.84 | 51.73% | 39.70% | 1367.5 | 358.5 | 487 | $3,582.10 |
| A(2×)E | 56.48% | 51.88% | $1,363.36 | $1,234.86 | 53.56% | 41.25% | 1265 | 353 | 487 | $3,592.58 |
| A(2.5×)E | 57.18% | 52.79% | $1,440.21 | $1,253.43 | 54.38% | 41.94% | 1181 | 352.5 | 487 | $3,595.60 |
| BC | 51.93% | 47.69% | $1,285.35 | $1,553.70 | 49.39% | 38.88% | 1182 | 325 | 487 | $3,437.07 |
| BD | 52.10% | 46.05% | $1,410.61 | $1,347.35 | 48.66% | 38.25% | 1291 | 339 | 487 | $3,442.20 |
| BE | 56.18% | 49.95% | $1,411.73 | $1,371.40 | 52.37% | 40.30% | 1356.5 | 355 | 487 | $3,592.40 |
| CD | 49.01% | 43.97% | $1,056.26 | $1,250.51 | 46.04% | 36.10% | 1346.5 | 347 | 487 | $3,402.37 |
| CE | 53.08% | 47.80% | $1,067.53 | $1,242.66 | 49.77% | 38.05% | 1417.5 | 363 | 487 | $3,558.29 |
| DE | 53.50% | 46.00% | $1,115.90 | $1,016.49 | 49.05% | 37.29% | 1521 | 380.5 | 487 | $3,564.19 |
| A(1.5×)BC | 53.22% | 49.22% | $1,405.92 | $1,543.79 | 50.79% | 40.03% | 1151.5 | 326 | 487 | $3,460.89 |
| A(2×)BC | 54.97% | 50.54% | $1,700.65 | $1,498.54 | 52.32% | 41.25% | 1078.5 | 322.5 | 487 | $3,481.40 |
| A(2.5×)BC | 55.79% | 51.14% | $1,669.92 | $1,532.61 | 53.07% | 41.82% | 1029.5 | 321 | 487 | $3,489.89 |
| A(1.5×)BD | 53.71% | 48.09% | $1,615.81 | $1,382.81 | 50.46% | 39.71% | 1264 | 338 | 487 | $3,470.75 |
| A(2×)BD | 55.79% | 51.00% | $1,743.47 | $1,493.02 | 52.97% | 41.70% | 1155 | 334.5 | 487 | $3,499.20 |
| A(2.5×)BD | 55.79% | 52.08% | $1,741.01 | $1,503.80 | 53.50% | 42.13% | 1070.5 | 332 | 487 | $3,499.70 |
| A(1.5×)BE | 56.90% | 51.68% | $1,569.63 | $1,418.33 | 53.67% | 41.44% | 1322.5 | 351 | 487 | $3,603.40 |
| A(2×)BE | 58.85% | 54.18% | $1,625.59 | $1,503.94 | 56.01% | 43.39% | 1205 | 345 | 487 | $3,616.87 |
| A(2.5×)BE | 59.05% | 55.09% | $1,695.84 | $1,501.85 | 56.54% | 43.79% | 1121 | 345.5 | 487 | $3,615.88 |
| A(1.5×)CD | 52.52% | 47.54% | $1,319.92 | $1,223.39 | 49.57% | 38.93% | 1235 | 343 | 487 | $3,449.35 |
| A(2×)CD | 53.85% | 48.88% | $1,498.04 | $1,214.36 | 50.92% | 40.01% | 1167 | 340.5 | 487 | $3,467.18 |
| A(2.5×)CD | 54.15% | 49.52% | $1,559.54 | $1,254.49 | 51.38% | 40.41% | 1117.5 | 336 | 487 | $3,470.30 |
| A(1.5×)CE | 56.00% | 51.20% | $1,273.63 | $1,219.61 | 53.01% | 40.80% | 1297 | 357 | 487 | $3,586.25 |
| A(2×)CE | 57.18% | 52.36% | $1,443.67 | $1,236.24 | 54.19% | 41.81% | 1229 | 353 | 487 | $3,595.74 |
| A(2.5×)CE | 57.58% | 52.62% | $1,468.30 | $1,282.74 | 54.53% | 42.13% | 1174.5 | 350 | 487 | $3,592.48 |
| A(1.5×)DE | 56.43% | 50.54% | $1,400.20 | $1,166.10 | 52.88% | 40.72% | 1402 | 367 | 487 | $3,593.42 |
| A(2×)DE | 57.75% | 52.72% | $1,548.45 | $1,249.98 | 54.63% | 42.16% | 1298 | 362.5 | 487 | $3,606.87 |
| A(2.5×)DE | 58.23% | 53.43% | $1,556.01 | $1,268.57 | 55.25% | 42.66% | 1213.5 | 361 | 487 | $3,608.55 |
| BCD | 53.65% | 49.14% | $1,359.86 | $1,558.65 | 50.92% | 40.12% | 1224 | 336 | 487 | $3,467.30 |
| BCE | 56.76% | 52.55% | $1,372.70 | $1,552.27 | 54.05% | 41.72% | 1285 | 351.5 | 487 | $3,598.35 |
| BDE | 57.33% | 51.12% | $1,457.42 | $1,376.15 | 53.57% | 41.29% | 1398.5 | 364.5 | 487 | $3,607.71 |
| CDE | 54.66% | 49.25% | $1,110.12 | $1,263.10 | 51.32% | 39.32% | 1464.5 | 372 | 487 | $3,581.93 |
| A(1.5×)BCD | 54.56% | 50.34% | $1,510.31 | $1,550.32 | 51.97% | 40.95% | 1192.5 | 336 | 487 | $3,483.61 |
| A(2×)BCD | 55.85% | 51.49% | $1,802.71 | $1,508.38 | 53.21% | 41.90% | 1109.5 | 332 | 487 | $3,498.95 |
| A(2.5×)BCD | 56.51% | 52.05% | $1,832.16 | $1,545.44 | 53.89% | 42.45% | 1059 | 328.5 | 487 | $3,505.96 |
| A(1.5×)BCE | 57.70% | 53.47% | $1,466.63 | $1,554.48 | 55.03% | 42.60% | 1247 | 349 | 487 | $3,605.68 |
| A(2×)BCE | 58.95% | 54.52% | $1,766.02 | $1,511.98 | 56.20% | 43.59% | 1163 | 344.5 | 487 | $3,614.41 |
| A(2.5×)BCE | 59.58% | 54.75% | $1,732.49 | $1,552.06 | 56.71% | 44.01% | 1111.5 | 342.5 | 487 | $3,616.29 |
| A(1.5×)BDE | 58.13% | 52.70% | $1,663.03 | $1,421.04 | 54.85% | 42.42% | 1357 | 361 | 487 | $3,617.52 |
| A(2×)BDE | 59.88% | 55.04% | $1,792.21 | $1,506.89 | 56.93% | 44.13% | 1241 | 355.5 | 487 | $3,631.55 |
| A(2.5×)BDE | 59.80% | 55.82% | $1,781.53 | $1,505.33 | 57.33% | 44.43% | 1150 | 353 | 487 | $3,628.76 |
| A(1.5×)CDE | 57.23% | 52.13% | $1,371.20 | $1,228.74 | 54.07% | 41.66% | 1336 | 366 | 487 | $3,602.76 |
| A(2×)CDE | 58.41% | 53.06% | $1,549.51 | $1,228.49 | 55.15% | 42.59% | 1265 | 362 | 487 | $3,611.40 |
| A(2.5×)CDE | 58.62% | 53.38% | $1,603.05 | $1,299.13 | 55.48% | 42.87% | 1209 | 356 | 487 | $3,610.57 |
| BCDE | 58.15% | 53.78% | $1,416.17 | $1,556.36 | 55.41% | 42.83% | 1323.5 | 360.5 | 487 | $3,618.84 |
| A(1.5×)BCDE | 58.77% | 54.37% | $1,564.71 | $1,563.62 | 56.02% | 43.41% | 1280.5 | 357 | 487 | $3,622.53 |
| A(2×)BCDE | 59.68% | 55.33% | $1,856.72 | $1,524.61 | 56.92% | 44.15% | 1193 | 352 | 487 | $3,627.42 |
| A(2.5×)BCDE | 60.30% | 55.49% | $1,877.41 | $1,558.22 | 57.45% | 44.58% | 1142 | 348 | 487 | $3,631.06 |

## Timing and stress tests

Random net and the three random win counts use ten matched daily schedules. The remaining columns show changes from the benchmark. Slow uses five seconds of latency. Strict requires twice the depth held for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Each stress tests seconds 0, 5, 10 and 15. Omit best subtracts the best relative week per path. Lower is the multiple-testing adjusted weekly bootstrap bound.

| Rules | Random net | 2025 wins | 2026 wins | Pooled wins | Slow | Strict | Double | Omit best | Lower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 029 D capped | $1,937.37 | - | - | - | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| 030 D | $1,995.75 | 10 | 10 | 10 | $44.76 | $52.02 | $40.88 | $30.85 | -$68.78 |
| A(1.5×) | $2,749.15 | 10 | 10 | 10 | $801.85 | $603.91 | $650.54 | $667.18 | -$720.15 |
| A(2×) | $3,179.07 | 10 | 10 | 10 | $1,215.07 | $974.15 | $1,081.42 | $1,009.25 | -$952.23 |
| A(2.5×) | $3,258.75 | 10 | 10 | 10 | $1,299.83 | $1,040.25 | $1,136.14 | $1,067.67 | -$1,203.64 |
| B | $2,837.16 | 10 | 10 | 10 | $872.04 | $739.43 | $697.64 | $620.90 | -$971.43 |
| C | $2,267.52 | 7 | 10 | 10 | $237.08 | $138.03 | $196.73 | $160.75 | -$966.33 |
| D | $2,000.12 | 2 | 10 | 7 | $42.15 | $70.07 | -$15.36 | -$12.50 | -$418.03 |
| E | $1,326.25 | 0 | 0 | 0 | -$606.06 | -$665.18 | -$825.96 | -$697.10 | -$1,397.25 |
| A(1.5×)B | $2,893.56 | 8 | 10 | 10 | $962.99 | $659.97 | $704.60 | $645.48 | -$1,335.90 |
| A(2×)B | $3,330.96 | 10 | 10 | 10 | $1,424.23 | $1,113.47 | $1,164.32 | $1,057.15 | -$1,743.99 |
| A(2.5×)B | $3,460.26 | 10 | 10 | 10 | $1,544.26 | $1,236.58 | $1,332.57 | $1,191.79 | -$1,901.34 |
| A(1.5×)C | $2,933.62 | 10 | 10 | 10 | $913.70 | $724.61 | $787.72 | $782.98 | -$1,091.61 |
| A(2×)C | $3,113.13 | 5 | 10 | 10 | $1,074.74 | $872.03 | $1,005.18 | $921.42 | -$1,518.79 |
| A(2.5×)C | $3,459.01 | 10 | 10 | 10 | $1,446.12 | $1,192.02 | $1,374.55 | $1,235.90 | -$1,458.25 |
| A(1.5×)D | $2,651.21 | 6 | 10 | 10 | $662.65 | $483.43 | $468.04 | $546.59 | -$1,011.12 |
| A(2×)D | $3,016.32 | 6 | 10 | 10 | $1,009.55 | $781.13 | $784.19 | $911.33 | -$1,306.52 |
| A(2.5×)D | $3,157.84 | 9 | 10 | 10 | $1,170.78 | $943.39 | $956.59 | $988.33 | -$1,376.11 |
| A(1.5×)E | $2,321.33 | 0 | 10 | 10 | $400.96 | $47.74 | $131.74 | $279.84 | -$1,088.54 |
| A(2×)E | $2,816.16 | 1 | 10 | 10 | $897.06 | $426.46 | $591.87 | $695.02 | -$1,306.52 |
| A(2.5×)E | $2,912.42 | 1 | 10 | 10 | $1,011.86 | $586.43 | $624.54 | $817.32 | -$1,475.09 |
| BC | $3,044.19 | 10 | 10 | 10 | $1,002.30 | $729.16 | $843.00 | $751.45 | -$1,519.76 |
| BD | $2,809.93 | 10 | 10 | 10 | $838.31 | $715.26 | $568.32 | $587.77 | -$1,094.09 |
| BE | $2,364.10 | 2 | 10 | 10 | $343.48 | $51.05 | -$21.48 | $82.10 | -$1,560.72 |
| CD | $2,296.57 | 3 | 10 | 10 | $244.60 | $96.11 | $100.57 | $218.10 | -$1,106.30 |
| CE | $1,825.93 | 0 | 10 | 3 | -$196.19 | -$464.05 | -$446.36 | -$278.76 | -$1,526.15 |
| DE | $1,502.75 | 0 | 5 | 0 | -$467.23 | -$588.52 | -$744.12 | -$562.87 | -$1,409.83 |
| A(1.5×)BC | $3,127.68 | 10 | 10 | 10 | $1,095.38 | $790.79 | $947.97 | $831.68 | -$1,805.90 |
| A(2×)BC | $3,417.74 | 10 | 10 | 10 | $1,410.00 | $1,110.52 | $1,226.68 | $1,099.26 | -$2,226.84 |
| A(2.5×)BC | $3,657.77 | 10 | 10 | 10 | $1,651.20 | $1,366.61 | $1,486.05 | $1,361.52 | -$2,162.45 |
| A(1.5×)BD | $2,770.06 | 1 | 10 | 10 | $780.33 | $519.37 | $457.66 | $470.25 | -$1,636.74 |
| A(2×)BD | $3,074.18 | 6 | 10 | 10 | $1,068.26 | $825.88 | $751.73 | $845.97 | -$2,135.58 |
| A(2.5×)BD | $3,355.80 | 10 | 10 | 10 | $1,352.59 | $1,102.93 | $1,139.86 | $1,107.45 | -$2,124.02 |
| A(1.5×)BE | $2,434.79 | 0 | 10 | 10 | $476.98 | $3.14 | $119.68 | $229.27 | -$1,747.27 |
| A(2×)BE | $2,970.51 | 3 | 10 | 10 | $1,100.76 | $588.97 | $633.21 | $733.75 | -$2,085.48 |
| A(2.5×)BE | $3,206.80 | 4 | 10 | 10 | $1,295.04 | $828.19 | $894.65 | $944.83 | -$2,220.54 |
| A(1.5×)CD | $2,918.68 | 1 | 10 | 10 | $835.62 | $687.00 | $681.76 | $752.43 | -$1,336.38 |
| A(2×)CD | $3,089.25 | 1 | 10 | 10 | $1,028.93 | $840.54 | $988.66 | $913.72 | -$1,668.75 |
| A(2.5×)CD | $3,466.55 | 7 | 10 | 10 | $1,418.87 | $1,205.62 | $1,325.79 | $1,284.77 | -$1,478.26 |
| A(1.5×)CE | $2,641.51 | 0 | 10 | 10 | $593.52 | $241.30 | $323.65 | $498.44 | -$1,353.76 |
| A(2×)CE | $2,821.84 | 0 | 10 | 10 | $800.92 | $474.07 | $595.94 | $701.79 | -$1,825.77 |
| A(2.5×)CE | $3,181.82 | 0 | 10 | 10 | $1,170.61 | $810.76 | $880.26 | $991.33 | -$1,784.68 |
| A(1.5×)DE | $2,229.75 | 0 | 10 | 10 | $286.63 | -$43.84 | -$2.37 | $177.59 | -$1,312.86 |
| A(2×)DE | $2,658.96 | 0 | 10 | 10 | $654.89 | $295.76 | $225.25 | $604.23 | -$1,571.26 |
| A(2.5×)DE | $2,824.97 | 0 | 10 | 10 | $873.26 | $504.24 | $456.37 | $734.17 | -$1,598.27 |
| BCD | $3,023.61 | 10 | 10 | 10 | $921.07 | $653.03 | $717.12 | $727.24 | -$1,685.07 |
| BCE | $2,587.10 | 1 | 10 | 10 | $625.04 | $151.67 | $259.79 | $379.06 | -$1,950.07 |
| BDE | $2,353.76 | 1 | 10 | 10 | $357.55 | $73.84 | -$58.52 | $136.98 | -$1,618.66 |
| CDE | $1,875.19 | 0 | 10 | 3 | -$179.97 | -$459.27 | -$453.72 | -$203.55 | -$1,593.36 |
| A(1.5×)BCD | $3,121.22 | 6 | 10 | 10 | $1,024.39 | $757.08 | $855.14 | $818.56 | -$2,079.99 |
| A(2×)BCD | $3,347.83 | 4 | 10 | 10 | $1,308.68 | $1,031.40 | $1,068.17 | $1,044.28 | -$2,332.13 |
| A(2.5×)BCD | $3,593.14 | 9 | 10 | 10 | $1,560.81 | $1,252.92 | $1,238.74 | $1,325.88 | -$2,239.13 |
| A(1.5×)BCE | $2,825.50 | 0 | 10 | 10 | $835.60 | $289.21 | $457.57 | $585.24 | -$2,168.90 |
| A(2×)BCE | $3,204.48 | 1 | 10 | 10 | $1,189.83 | $717.67 | $705.60 | $940.87 | -$2,265.71 |
| A(2.5×)BCE | $3,434.23 | 7 | 10 | 10 | $1,440.67 | $991.13 | $963.15 | $1,195.37 | -$2,352.46 |
| A(1.5×)BDE | $2,298.64 | 0 | 10 | 10 | $329.67 | -$102.32 | -$40.11 | $94.75 | -$1,938.81 |
| A(2×)BDE | $2,718.75 | 0 | 10 | 10 | $824.58 | $390.52 | $259.32 | $575.41 | -$2,385.41 |
| A(2.5×)BDE | $3,092.89 | 0 | 10 | 10 | $1,154.22 | $733.83 | $713.02 | $884.32 | -$2,380.82 |
| A(1.5×)CDE | $2,588.84 | 0 | 10 | 10 | $505.03 | $195.34 | $234.65 | $475.59 | -$1,518.66 |
| A(2×)CDE | $2,827.99 | 0 | 10 | 10 | $790.96 | $453.78 | $549.61 | $685.10 | -$1,997.64 |
| A(2.5×)CDE | $3,123.31 | 0 | 10 | 10 | $1,182.44 | $850.31 | $837.94 | $980.97 | -$1,833.27 |
| BCDE | $2,585.44 | 0 | 10 | 10 | $593.26 | $128.67 | $246.76 | $399.25 | -$2,127.86 |
| A(1.5×)BCDE | $2,731.10 | 0 | 10 | 10 | $707.68 | $268.85 | $303.29 | $575.95 | -$2,413.36 |
| A(2×)BCDE | $3,110.35 | 0 | 10 | 10 | $1,112.52 | $618.30 | $523.65 | $813.90 | -$2,553.49 |
| A(2.5×)BCDE | $3,322.78 | 1 | 10 | 10 | $1,330.37 | $922.44 | $704.84 | $1,066.18 | -$2,482.14 |

## What each change contributed

Each comparison adds one rule while holding the others fixed. Counts show the number of improvements. The final three columns show median differences. Each confirmation multiplier is compared with no A across 16 settings. Each remaining rule has 32 pairs across the four possible confirmation settings.

| Rule | Pairs | Net up | Use up | DD down | Timing SD down | Random net up | Net change | Use change | DD change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A(1.5×) | 16 | 14 | 16 | 3 | 13 | 14 | $424.20 | +2.24 pp | $127.61 |
| A(2×) | 16 | 16 | 16 | 0 | 13 | 16 | $761.41 | +4.33 pp | $266.97 |
| A(2.5×) | 16 | 16 | 16 | 0 | 13 | 16 | $1,054.34 | +4.76 pp | $309.11 |
| B | 32 | 32 | 32 | 0 | 12 | 32 | $226.53 | +2.47 pp | $277.60 |
| C | 32 | 30 | 31 | 7 | 31 | 31 | $198.38 | +1.08 pp | $53.58 |
| D | 32 | 6 | 32 | 0 | 26 | 6 | -$66.32 | +1.11 pp | $102.52 |
| E | 32 | 0 | 32 | 2 | 0 | 0 | -$288.03 | +4.62 pp | $51.38 |

## Reproduction and audit

Use the frozen [030 snapshots](CAPITAL_030.md) and 030 second-zero trades from the local research folder. Run from the repository root. The first command retrieves any missing opening prices and 10:00 quote windows. Skip it when the complete cache is present. Both subsequent commands run offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_031.py
.\.venv\Scripts\python.exe -B scripts/experiments/run_031.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_031.py
```

Open `var/experiments/ql-cycle-031/report.html` for interactive comparisons. The same folder contains the input and result digests, confidence history, weekly changes, per-path metrics, timing and stress schedules, progressive and reserve trades, paired comparisons, second-zero ledgers and decision file. Raw market data stays local.

The 65 portfolios each have 20 fixed, 12 stress and ten random schedules, for 2,730 runs. Another 65 second-ten repeats bypass the execution and retry caches. Timing schedules use seed 27028. The bootstrap uses seed 27027. Independent recomputation from the control trade history verified 2,854 dated confidence readings, and the 027–030 summary files reproduced byte for byte with the updated scoring utilities.

All 84 control paths reproduced, and the 65 repeated metrics sets matched exactly. At second zero, 31,720 daily records, 80,865 completed allocations and 237,845 orders or skipped attempts reconciled. No sale required a fallback mark. The initial validation incorrectly applied the event minimum of $150 to weekly additions after capital checks. The corrected audit applies the actual rules without changing any trades. Across fixed and random schedules, 520 of 42,497 additions were trimmed below $150, with a smallest fill of $2.62. The leading A(2.5×)BC portfolio does not use additions.
