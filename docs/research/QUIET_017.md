# 017 · Improving Quiet Continuation

19 December 2026 · Simulation only · USD · January 2, 2025 to December 11, 2026

**Keep the fixed portfolio. Investigate lower bids with independent quote data.** No variant beat both benchmarks in both years under the prespecified execution assumptions. The lower limit alone produced the highest pooled net. The result changes materially with the rules used to infer fills from minute bars.

## Net portfolio results after costs

E extends winning trades. M filters by market conditions. C checks weekly momentum. L bids below the prior minute close. Each additional letter turns on another rule. Entry days count dates with at least one Quiet buy. Quiet costs are the modeled costs of the supplemental trades alone. All paths were active on 487 of 488 sessions.

| Variant | 2025 | 2026 | Net | Max DD | Day use | Overnight | Quiet buys | Entry days | Quiet costs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.19% | 45.81% | 0 | 0 | $0.00 |
| quiet | $1,013.95 | $3,341.33 | $4,355.28 | $1,451.17 | 64.54% | 49.98% | 339 | 187 | $333.22 |
| E | $1,127.60 | $3,089.91 | $4,217.52 | $1,494.70 | 65.21% | 50.89% | 320 | 184 | $313.45 |
| M | $1,199.84 | $2,887.72 | $4,087.56 | $1,370.72 | 60.84% | 48.13% | 193 | 109 | $185.33 |
| C | $957.62 | $3,221.67 | $4,179.29 | $1,383.84 | 60.10% | 47.76% | 152 | 81 | $155.80 |
| L | $1,005.62 | $3,715.69 | $4,721.32 | $1,367.51 | 59.26% | 47.34% | 126 | 92 | $122.70 |
| EM | $1,153.00 | $2,898.06 | $4,051.06 | $1,363.35 | 61.14% | 48.57% | 183 | 108 | $174.65 |
| EC | $985.15 | $3,105.79 | $4,090.94 | $1,450.20 | 60.51% | 48.22% | 148 | 81 | $151.46 |
| EL | $971.55 | $3,430.82 | $4,402.36 | $1,389.63 | 59.79% | 47.89% | 125 | 91 | $121.07 |
| MC | $1,105.82 | $3,068.13 | $4,173.95 | $1,327.32 | 58.48% | 46.95% | 90 | 49 | $91.33 |
| ML | $1,018.75 | $3,154.61 | $4,173.36 | $1,379.64 | 57.82% | 46.62% | 70 | 53 | $64.92 |
| CL | $1,052.29 | $3,293.76 | $4,346.05 | $1,327.61 | 57.53% | 46.48% | 53 | 37 | $53.53 |
| EMC | $1,047.18 | $3,014.05 | $4,061.24 | $1,319.90 | 58.66% | 47.16% | 88 | 49 | $88.80 |
| EML | $976.47 | $2,974.04 | $3,950.50 | $1,397.35 | 58.02% | 46.82% | 70 | 53 | $64.70 |
| ECL | $999.44 | $3,249.74 | $4,249.18 | $1,353.74 | 57.75% | 46.70% | 53 | 37 | $53.39 |
| MCL | $1,062.28 | $3,110.89 | $4,173.17 | $1,346.71 | 56.94% | 46.18% | 30 | 21 | $29.80 |
| EMCL | $1,022.83 | $3,086.77 | $4,109.59 | $1,346.71 | 57.01% | 46.25% | 30 | 21 | $29.76 |

## Findings

- **E** extended 90 positions. It was the only change to improve on fixed budgets in both years under the main assumptions, by $48.63 and $4.61 respectively. Pooled drawdown rose 11.6% and 2026 drawdown rose 20.7%. Profit fell by $137.76 versus unchanged Quiet.
- **M** allowed 164 of 282 dates. It was the sole rule passing the 2025-only selection screen. Carrying it forward produced $2,887.72 in 2026, trailing fixed by $197.58 and original Quiet by $453.61. This is the walk-forward result. Choosing the two-year winner with hindsight would obscure this failure.
- **C** allowed 118 dates. It reduced drawdown relative to unchanged Quiet but gave back $175.99 of profit. The combination of M and C produced a $9.68 gain versus fixed with slightly lower drawdown, while trailing in 2026.
- **L** added $557.04 versus fixed and $366.04 versus unchanged Quiet. Its first year trailed fixed by $73.35, followed by a $630.39 advantage in 2026. Before the insider history ended, its January–September 2026 gain versus fixed was already $412.56. The best incremental week accounted for $99.95. L's pooled drawdown rose 2.1% versus fixed and its 2026 drawdown fell by about 10.8%.
- **EMCL**, selected before scoring, allowed only 68 dates and placed 30 filled purchases on 21 dates. It trailed fixed by $54.68. Combining E and L was the highest-net multi-rule variant, still $318.95 behind L alone. None of the combinations passed.

### Why lower limits changed the result

L filled 126 of 592 planned candidates on 92 days versus 339 of 512 on 187 days with original Quiet. Earlier missed fills left more slots available later. Of those fills, 104 ticker and date pairs overlapped. Original Quiet trades without an L counterpart lost $302.48. L-only trades lost $42.87. Holding the 126 L transactions, dollar sizes and exits fixed and repricing each at the original 09:46–09:49 entry rule attributes about $114.75 to the entry price itself. This is a retrospective decomposition conditional on a successful fill, not a tradable forecast.

Total portfolio costs fell from $1,348.52 to $1,138.07. Average investment fell by about $529 relative to original Quiet but rose by $307 relative to fixed. All three portfolios still had 11 sessions below $3,000 invested. L's paired block interval for incremental net versus fixed is roughly $81 to $1,037. Accounting for selection across all 16 variants brings the simultaneous one-sided lower bound to −$288. The evidence does not establish a reliable edge.

## Sensitivity to fill assumptions

The four additional checks were run after reviewing the main grid. They are exploratory and do not enter the decision screen. Each cell below shows the net change versus fixed budgets in the same scenario. Opens uses only minute opening prints. Lows also counts a minute whose lowest trade, plus the same cost cushion, reached the bid. Delayed leaves the original bid unchanged and ignores the first minute of possible fills. Double costs doubles both slippage and ticket charges. There is no queue simulation.

| Variant | Opens | Opens delayed | Lows | Lows delayed | Lows double cost |
| --- | ---: | ---: | ---: | ---: | ---: |
| L | $557.04 | $591.33 | $601.09 | $785.99 | $401.58 |
| EL | $238.09 | $272.62 | $233.39 | $526.58 | $167.71 |
| ML | $9.08 | $40.28 | $32.76 | $122.29 | −$160.02 |
| CL | $181.77 | $211.44 | $173.86 | $282.28 | −$14.99 |
| EML | −$213.78 | −$182.81 | −$167.39 | −$56.23 | −$298.81 |
| ECL | $84.90 | $114.19 | $59.04 | $195.43 | −$49.00 |
| MCL | $8.89 | $35.35 | −$14.35 | $31.55 | −$6.00 |
| EMCL | −$54.68 | −$28.13 | −$93.34 | −$42.81 | −$45.55 |

| L fill assumption | 2025 gain vs fixed | 2026 gain vs fixed | Net portfolio | Max DD | Use | Quiet buys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Prespecified minute opens | −$73.35 | $630.39 | $4,721.32 | $1,367.51 | 59.26% | 126 |
| Intraminute lows | $27.68 | $573.40 | $4,765.36 | $1,330.35 | 60.81% | 189 |
| Lows with one-minute wait | $195.01 | $590.98 | $4,950.27 | $1,327.58 | 60.31% | 168 |
| Lows with double costs | −$131.39 | $532.97 | $3,312.62 | $1,484.87 | 58.81% | 135 |

The intraminute rules can fill different stocks, including orders missed by the opening-print rule. The unlagged lows result in 2025 turns negative after dropping its best week. The double-cost comparison uses a fixed benchmark also charged double costs. The one-minute wait and doubled costs were tested separately. The apparent benefit of waiting cannot be inferred from these bars. A low trade can occur before an order arrives or without an executable ask. Validate the original bid and clock against independent bid/ask data with realistic latency and cancellations on fresh dates before considering any paper change.

## Other stress tests

All columns are differences in net versus fixed under the same conditions. Late moves the initial decision to 09:49, leaving only one minute before expiry. This differs from keeping the original price and delaying fills. L generated only nine fills in the late scenario. Partial rejects one in five primary weekly orders and halves another one in five. Missed suppresses every fourth weekly opening. Below $5k restricts new Quiet buys to accounts holding under $5,000 at cost before the batch. Drop best removes the largest incremental calendar week from the comparison.

| Variant | Base | Double | Late | Partial | Missed | Below $5k | Drop best week |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| quiet | $191.00 | −$82.66 | $148.74 | $161.43 | $255.98 | −$138.20 | $79.82 |
| E | $53.24 | −$151.49 | −$21.94 | $98.99 | $200.54 | −$236.09 | −$69.70 |
| M | −$76.71 | −$213.37 | $95.43 | −$157.06 | $29.03 | −$52.15 | −$157.31 |
| C | $15.02 | −$172.94 | $38.73 | −$61.77 | $157.32 | −$355.51 | −$82.54 |
| L | $557.04 | $327.75 | $5.10 | $477.96 | $521.18 | $128.43 | $457.09 |
| EM | −$113.22 | −$223.90 | $27.90 | −$98.77 | $105.77 | −$46.29 | −$216.98 |
| EC | −$73.34 | −$227.10 | −$165.03 | −$32.79 | $124.30 | −$375.05 | −$195.94 |
| EL | $238.09 | $88.77 | −$43.50 | $209.57 | $359.40 | $58.66 | $113.04 |
| MC | $9.68 | −$48.72 | $85.87 | −$37.98 | $96.06 | −$83.44 | −$43.16 |
| ML | $9.08 | −$42.32 | −$25.96 | −$60.37 | $1.21 | −$83.43 | −$38.59 |
| CL | $181.77 | $47.47 | $20.30 | $82.82 | $101.27 | −$61.59 | $81.82 |
| EMC | −$103.04 | −$119.38 | −$21.72 | −$49.98 | $80.58 | −$102.32 | −$155.88 |
| EML | −$213.78 | −$209.35 | −$19.98 | −$250.18 | −$63.08 | −$94.80 | −$253.44 |
| ECL | $84.90 | −$13.97 | $0.96 | $170.05 | $142.34 | −$130.98 | −$40.14 |
| MCL | $8.89 | −$0.80 | −$15.58 | −$21.05 | −$54.43 | −$21.00 | −$38.78 |
| EMCL | −$54.68 | −$46.60 | −$9.60 | $37.22 | $30.28 | −$41.92 | −$90.69 |

## Annual risk and coverage

The matched reference invests the Quiet dollars in SPY at the same minutes and exits on the same dates. Total purchases count all strategies including separate orders in overlapping stocks. Pooled differences can include changes to later base purchases caused by available cash. The 016 passive benchmark bought SPY once with $1,300 cash set aside and earned $1,898.08 with a $1,695.52 drawdown.

| Variant | 2025 DD | 2026 DD | Jan–Sep 2025 | Jan–Sep 2026 | Oct–Dec 11, 2026 | Quiet net | Matched SPY | Total buys |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | $1,339.81 | $1,023.10 | $977.96 | $3,085.91 | −$0.61 | $0.00 | $0.00 | 2142 |
| quiet | $1,451.17 | $1,174.29 | $1,063.77 | $3,038.11 | $303.22 | $200.07 | −$288.10 | 2481 |
| E | $1,494.70 | $1,235.09 | $1,129.44 | $2,933.92 | $155.99 | $70.28 | −$371.79 | 2462 |
| M | $1,370.72 | $1,035.40 | $1,129.93 | $2,965.66 | −$77.94 | −$76.71 | −$169.55 | 2335 |
| C | $1,383.84 | $975.13 | $1,002.74 | $3,262.62 | −$40.95 | $17.35 | −$155.04 | 2294 |
| L | $1,367.51 | $912.94 | $960.83 | $3,498.47 | $217.23 | $557.04 | −$5.55 | 2268 |
| EM | $1,363.35 | $1,021.92 | $1,075.57 | $2,990.82 | −$92.76 | −$113.22 | −$178.94 | 2325 |
| EC | $1,450.20 | $974.53 | $1,021.79 | $3,200.62 | −$94.83 | −$58.84 | −$238.22 | 2290 |
| EL | $1,389.63 | $914.37 | $931.71 | $3,298.21 | $132.61 | $239.39 | −$88.07 | 2267 |
| MC | $1,327.32 | $1,015.35 | $1,089.42 | $3,134.28 | −$66.15 | $9.68 | −$48.40 | 2232 |
| ML | $1,379.64 | $977.79 | $944.02 | $3,204.89 | −$50.28 | $9.08 | −$33.61 | 2212 |
| CL | $1,327.61 | $990.53 | $976.95 | $3,335.12 | −$41.36 | $181.77 | −$21.03 | 2195 |
| EMC | $1,319.90 | $1,015.35 | $1,062.78 | $3,099.08 | −$85.03 | −$103.04 | −$81.97 | 2230 |
| EML | $1,397.35 | $1,007.22 | $918.98 | $3,045.23 | −$71.20 | −$211.05 | −$56.21 | 2212 |
| ECL | $1,353.74 | $990.53 | $945.43 | $3,315.32 | −$65.58 | $84.90 | −$48.74 | 2195 |
| MCL | $1,346.71 | $1,027.67 | $953.08 | $3,138.86 | −$27.97 | $8.89 | −$13.92 | 2172 |
| EMCL | $1,346.71 | $1,027.67 | $947.24 | $3,135.65 | −$48.88 | −$54.68 | −$21.22 | 2172 |

## Protocol

The [pre-score plan](../QUANTLAB_EXPERIMENT_LOG.md) freezes all subsets of four changes. The primary proposal was EMCL. Fixed means the 014 portfolio without Quiet. Quiet is the original [016 implementation](INDEPENDENT_016.md). Entry signals require a 1–8% positive overnight move relative to the stock's sector, further relative gains during the day and at most 1.2 times normal dollar volume. Signals use completed prior sessions. The experiment reuses 1,512 ranked Quiet candidates, excluding weekly picks. It preserves the same universe, budget and ranking across all alternatives.

- **E · Adaptive exit.** After a profitable first close beating SPY since the same entry minute, hold one more session beyond the usual next-session close, capped at the last close of the week. Decide using the previous close. No extensions across weekends.
- **M · Market filter.** Buy only when SPY closed above its 20-day moving average and ten-day volatility was at most 1.25 times trailing 60-day volatility. This adapts the 014 rule, motivated by research on [momentum crashes](https://www.nber.org/papers/w20439).
- **C · Weekly coordination.** Allow purchases if no weekly positions remain or their combined return, weighted by cost, is below SPY through the prior close. Each comparison starts at the weekly lot's entry minute. Exclude positions already sold at the open. No forced sale funds Quiet.
- **L · Lower limit.** After the first eligible completed minute inside the 1% opening band, submit once at 0.1% below its close, rounded down to cents and capped at 101% of the open. A subsequent minute open plus modeled slippage must reach the bid by 09:49. Pay the bid even if the opening print would imply a better price. The slippage cushion applies to fill eligibility and is included in the modeled purchase price. No rebate. [Execution research](https://igier.unibocconi.eu/sites/default/files/media/attach/160502.pdf) motivates counting missed fills and adverse selection.

Each path uses one continuous $10,000 cash ledger and 488 sessions. Quiet may reuse up to $3,000 of the weekly budget in four distinct sectors, at most $750 per order. It retains the $1,000 reserve, $300 manual, $900 shared and $300 Friday budgets. Entry attempts run from 09:46 through 09:49 New York time on sessions two through the penultimate weekly session. Weekly and insider windows remain unchanged. The model charges 8 basis points plus $0.01 per side. Daily closing drawdown includes unrealized moves and can miss intraday losses. Utilization is holdings at cost after morning trading as a percentage of the initial $10,000. Annual drawdown starts from the prior closing equity.

Passing requires beating both fixed and unchanged Quiet in each year, raising use above fixed, keeping annual and pooled drawdown within 10% of fixed, and trading Quiet on at least 20 dates per year. Quiet trades must beat matched SPY overall. Pooled gains versus fixed must survive doubled costs and removal of the strongest incremental week. Rank 2025-only passes using 2025 net before checking 2026. All periods were previously studied. The 2026 insider history stops in September. October onward has no fresh filing signals. None of these dates is an untouched holdout.

The uncertainty check resamples the same circular four-week blocks for all policies, 5,000 draws with seed 17017. The simultaneous lower bound subtracts the 95th percentile of the largest centered gain across the 16 paths with Quiet. This addresses selection within the grid only. It cannot remove earlier research bias, execution uncertainty or missing insider data.

## Reproduction

Run offline at the root using the [016 local datasets and outputs](INDEPENDENT_016.md#reproduction).

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quiet_017.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_quiet_017.py
```

Local balances, candidates selected for purchase, trades, decisions, intervals, screens and summary are in `var/experiments/ql-cycle-017/`. The replay checks every common fixed and original Quiet metric against the prior summary. The frozen candidate SHA-256 digest is `29a3406b6217e5af2ee6d4ce34b5b947be9c6950c4427a5b7f3e21971aae8735`. The 017 summary digest is `c3afc482bc6e07b157db112f889329dbd73894813750be30552079074f35465e`.
