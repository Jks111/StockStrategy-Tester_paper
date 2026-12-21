# 024 · Five event strategies for unused capital

**Keep the paper worker unchanged.** Sector peers, insider clusters and index removals together (BCD) produced the highest simulated profit, $4,328.54 after costs. They added $276.46, put $427.41 more to work on an average morning and reduced closing drawdown from $873.34 to $787.95. Of the additional net profit, $257.40 came in 2025 and only $19.07 in 2026. The 2025 selection procedure chose BC, which fell $6.80 behind in 2026. None of the 31 additions passed the complete screen.

## What earned the money?

**Most of the apparent sector effect coincided with the purchased companies reporting their own results.** Adding B alone earned $245.32 from 114 purchases. Ten positions were held when the peer itself filed item 2.02. Those ten earned $218.17, roughly 89% of B's net gain. The other 104 earned $27.15. In 2025, the six overlapping trades earned $212.24. In 2026, the four overlapping trades earned $5.92. This may reflect earnings risk or chance. The timing of an SEC filing need not match the first public announcement. The [attribution check](../../scripts/experiments/attribution_024.py) uses subsequent filings only after the replay and never as a trading input.

| Event contribution within BCD | 2025 net | 2026 net | Total buys |
|---|---:|---:|---:|
| B · Sector peers | $237.30 | −$11.45 | 112 |
| C · Insider clusters | $21.28 | $4.65 | 13 |
| D · Index removals | −$1.19 | $25.86 | 4 |

The BCD portfolio made 1,341 purchases over 289 buy days, was active on 486 of 488 sessions and averaged 31.56% of original capital held overnight. Total costs were $794.67, including $154.70 on 129 additional purchases. Excluding its three most profitable event trades (TTWO, BEN and BSX) leaves $58.13 of incremental net in an attribution calculation. The highest single trade was $85.52. The removal strategy had four fills from 19 signals, with eight missing opens. Its $39.48 CPB trade alone exceeded its $24.68 net gain.

**Competition matters.** B, C and D earned $354.32 in summed standalone increments before accounting for overlap. In combination the sector and slot rules blocked GE, MDT and LLY, costing about $77.86 of that hypothetical total. Pairing A and B brought B down to 80 trades earning $6.67, versus 114 earning $245.32 alone. Prioritizing the original reporting company can consume the sector slot the peer needs. E increased use and reduced profit in every one of its 16 matched comparisons. E alone lost $626.02, including $225.19 costs. It also lost money before costs in both years.

## All combinations

January 2, 2025 through December 11, 2026. Use is the mean cost of holdings after morning trading divided by $10,000. Drawdown is the largest decline from a prior daily closing equity high. All net figures include costs. Buys count allocations, including separate weekly allocations filled through a shared stock order. Totals and differences are calculated before rounding.

| Rules | 2025 net | 2026 net | Total net | Use | Drawdown | Event buys | All buys | Active days |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Reference | $1,668.53 | $2,383.54 | $4,052.08 | 35.47% | $873.34 | 0 | 1,212 | 481 |
| A | $1,702.70 | $2,278.34 | $3,981.03 | 37.87% | $923.78 | 74 | 1,286 | 483 |
| B | $1,915.67 | $2,381.72 | $4,297.39 | 39.19% | $817.78 | 114 | 1,326 | 486 |
| C | $1,748.21 | $2,388.19 | $4,136.40 | 35.98% | $873.79 | 14 | 1,226 | 481 |
| D | $1,667.35 | $2,409.41 | $4,076.75 | 35.63% | $852.42 | 4 | 1,216 | 481 |
| E | $1,382.26 | $2,043.80 | $3,426.05 | 38.31% | $974.21 | 187 | 1,399 | 484 |
| AB | $1,774.83 | $2,203.05 | $3,977.88 | 40.34% | $942.79 | 148 | 1,360 | 486 |
| AC | $1,787.97 | $2,282.99 | $4,070.96 | 38.33% | $923.33 | 87 | 1,299 | 483 |
| AD | $1,701.51 | $2,304.20 | $4,005.71 | 38.03% | $884.31 | 78 | 1,290 | 483 |
| AE | $1,489.25 | $1,931.90 | $3,421.15 | 40.63% | $914.03 | 257 | 1,469 | 485 |
| BC | $1,927.12 | $2,376.74 | $4,303.86 | 39.59% | $826.96 | 125 | 1,337 | 486 |
| BD | $1,914.48 | $2,407.59 | $4,322.07 | 39.35% | $778.31 | 118 | 1,330 | 486 |
| BE | $1,643.63 | $2,062.02 | $3,705.66 | 41.94% | $880.60 | 296 | 1,508 | 487 |
| CD | $1,747.02 | $2,414.06 | $4,161.08 | 36.13% | $873.04 | 18 | 1,230 | 481 |
| CE | $1,473.12 | $2,060.56 | $3,533.68 | 38.79% | $994.83 | 199 | 1,411 | 484 |
| DE | $1,357.48 | $2,073.13 | $3,430.61 | 38.44% | $997.05 | 189 | 1,401 | 484 |
| ABC | $1,781.73 | $2,198.07 | $3,979.80 | 40.66% | $968.17 | 158 | 1,370 | 486 |
| ABD | $1,773.63 | $2,228.92 | $4,002.55 | 40.49% | $942.04 | 152 | 1,364 | 486 |
| ABE | $1,575.50 | $1,849.66 | $3,425.16 | 43.02% | $1,003.22 | 327 | 1,539 | 487 |
| ACD | $1,786.78 | $2,308.85 | $4,095.64 | 38.49% | $883.85 | 91 | 1,303 | 483 |
| ACE | $1,585.71 | $1,948.66 | $3,534.38 | 41.06% | $913.57 | 268 | 1,480 | 485 |
| ADE | $1,464.47 | $1,961.24 | $3,425.70 | 40.75% | $907.17 | 259 | 1,471 | 485 |
| BCD | $1,925.93 | $2,402.61 | $4,328.54 | 39.75% | $787.95 | 129 | 1,341 | 486 |
| BCE | $1,655.08 | $2,069.16 | $3,724.23 | 42.33% | $901.22 | 306 | 1,518 | 487 |
| BDE | $1,618.85 | $2,091.36 | $3,710.21 | 42.06% | $903.44 | 298 | 1,510 | 487 |
| CDE | $1,448.35 | $2,089.90 | $3,538.25 | 38.91% | $1,017.67 | 201 | 1,413 | 484 |
| ABCD | $1,780.53 | $2,223.93 | $4,004.47 | 40.82% | $967.42 | 162 | 1,374 | 486 |
| ABCE | $1,582.40 | $1,856.79 | $3,439.18 | 43.33% | $1,028.61 | 336 | 1,548 | 487 |
| ABDE | $1,550.95 | $1,878.99 | $3,429.94 | 43.15% | $1,026.06 | 329 | 1,541 | 487 |
| ACDE | $1,560.93 | $1,978.00 | $3,538.93 | 41.18% | $922.19 | 270 | 1,482 | 485 |
| BCDE | $1,630.29 | $2,098.49 | $3,728.79 | 42.45% | $924.06 | 308 | 1,520 | 487 |
| ABCDE | $1,557.84 | $1,886.12 | $3,443.96 | 43.45% | $1,051.45 | 338 | 1,550 | 487 |

## Stress tests and selection

The table shows gains relative to the reference under the **same** execution assumptions. Quoted data for new trades included 703,606 entry updates and 520,022 exit updates. All new filled positions had bid-based exits in every scenario. The strict test requires double displayed size for 500 ms and a cent of price improvement through the purchase limit.

| Scenario | B | BC | BCD | All five |
|---|---:|---:|---:|---:|
| Standard | +$245.32 | +$251.78 | +$276.46 | −$608.11 |
| Double costs | +$108.85 | +$101.91 | +$121.67 | −$1,009.59 |
| Five-second latency | +$243.88 | +$246.17 | +$269.74 | −$566.34 |
| Stricter depth | +$265.17 | +$268.65 | +$293.32 | −$625.47 |
| Ten seconds later | +$394.48 | +$383.59 | +$406.75 | −$416.06 |
| Consolidated weekly asks | +$288.15 | +$302.29 | +$302.94 | −$495.32 |

BCD improved both annual net results at ordinary costs, yet its 2026 advantage became −$52.16 at double costs and −$35.67 without the strongest incremental week. Its pooled 95% resampled gain interval was −$39.75 to +$612.70, with a one-sided lower bound of −$377.82 after adjusting for all 31 variants. This uses 5,000 circular four-week block draws. Switching the weekly eligibility feed produced a $1,718.60 drawdown for BCD despite its relative gain. The pooled winner was identified after comparing both years. Both periods have been explored repeatedly.

BC led qualifying 2025 runs with $1,927.12 net, then earned $2,376.74 in 2026 against $2,383.54 for the reference. Across both years, adding BC to the earlier 022 selective and 023 simple hybrid portfolios earned an extra $276.72 and $254.71 respectively. The same dates and stocks recur across these comparisons. Agreement across three portfolios does not provide three independent tests.

**Next decision.** Evaluate peers separately for known upcoming earnings dates and other days using an archived announcement calendar as it existed before each order. Compare with sector-matched controls. Require fresh forward observations before any activation. Leave the overnight gap strategy out and retain index removals as a small exploratory sample.

## How to read the five rules

All rules add positions to the [023 hybrid and dynamic discount portfolio](COORDINATION_023.md). Each combination shares one $10,000 account. The comparisons use identical starting capital and dates. The portfolio reserves $1,000 plus $300 for manual use and retains $900 for the existing shared strategies and $300 for Friday trades. New event holdings and weekly positions together cannot exceed $7,500. Returns are after 8 basis points plus $0.01 each way per allocation. Fractional sizing is assumed.

| Addition | Observable trigger | Interpretation |
|---|---|---|
| A · Earnings continuation | Overnight [SEC 8-K](https://www.sec.gov/files/readan8k.pdf) reporting results under item 2.02. On the first full trading day the stock beats SPY by at least 3 percentage points, closes above its open and trades at least 1.5 times the prior 20-day median dollar volume. Enter the next session. | The price and volume reaction proxies for unexpected results and buying pressure. We have no analyst consensus or buyer identities. |
| B · Sector response | For every qualifying A reaction, find the same-sector peer with the highest correlation of daily returns relative to SPY over the preceding 60 sessions, above 0.30. Its reaction must fall between −2 and +1 points versus SPY. Exclude same issuer and simultaneous earnings filers. | Looks for a delayed response in a related stock. |
| C · Insider cluster | Form 4 direct purchases of $100,000 or more by at least two distinct officers or directors within 30 calendar days. Enter only after the filing date and observe a 20-session cooldown per ticker. | Archived 008 purchases exclude flagged plans. Officers and directors can share information and incentives. Records end in September 2026. |
| D · Removal recovery | On an effective S&P 500 removal date, consider a stock that lagged SPY in the preceding five sessions. | [Index changes](https://www.researchaffiliates.com/documents/2019-webinars/webinar-multi-factor-design-keep-a-handle-on-trading-costs.pdf) and prior weakness proxy for fund selling. No direct observation of forced flows. |
| E · Overnight disclosure | Overnight 8-K items 1.01, 2.01, 7.01 or 8.01 without a simultaneous earnings filing, followed by a positive opening gap 0.75 to 6 points above SPY. | Corporate disclosures cover a subset of overnight information. Sampled Alpaca news queries returned no headlines on earlier dates. |

SEC acceptance must fall between the preceding close and 15 minutes before the open. Signals use annual sector snapshots and dated membership, with at least 62 sessions of membership for continuing names and at least $20 million in median daily turnover. The last session before entry is excluded from that turnover baseline. Rank A by relative return, B by that return times correlation, C by disclosed dollars, D by relative weakness and E by relative gap. Keep at most two names per day per rule. Where signals compete, first ranks precede second ranks, then A through E. No duplicate event holdings or purchases of a name already held, sold earlier that morning or pending in the insider queue.

## Quote replay

At 09:46 New York time, require an uncrossed, positive consolidated quote less than five seconds old, a spread at most 20 basis points and an ask within 1% of the opening price. Reserve up to four $750 positions in different sectors with $2,500 total sector exposure checked at event entry. No pending cash can be reused. A purchase limit sits up to five basis points above the ask, rounded down to cents. After at least one second the full order must be available at or below limit for 100 ms before 09:47. A resting order pays its limit.

Exit at the displayed bid 15 minutes before the close on the third session or the last session of that week, whichever comes first. E exits the same day. Require full displayed share depth on the bid and use the lowest bid over the confirmation interval. The fallback charges 50 additional basis points below the close for missing exit liquidity. Raw consolidated openings map executions to the adjusted daily valuation scale. Weekly entries retain historical quote checks. Existing weekly exits and legacy holdings retain their earlier price models. Historical displayed liquidity does not guarantee broker fills.

Run these from the project root using the local research snapshots. The first and third commands use read-only data endpoints for missing files. Raw quotes, account data and public filings stay outside Git.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/filings_024.py
.\.venv\Scripts\python.exe -B scripts/experiments/events_024.py
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_024.py
.\.venv\Scripts\python.exe -B scripts/experiments/portfolio_024.py
.\.venv\Scripts\python.exe -B scripts/experiments/attribution_024.py
```

The [replay](../../scripts/experiments/portfolio_024.py) writes an interactive report, daily balances, trades, event orders, stress results, selection checks, comparisons on two earlier weekly portfolios and a fingerprint manifest to `var/experiments/ql-cycle-024/`. See the [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) for the frozen selection criteria. Revisions to upstream data can prevent exact reproduction without the local cache.
