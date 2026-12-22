# 028 · What to do when an earnings entry is missed

**Keep the changes in simulation.** Separate budgets and defensive sizing produced the largest pooled profit. Adding late-start monitoring raised utilization above the original and reduced sensitivity to the start time. Immediate entry with a monitored fallback and defensive sizing improved all four median measures in each year. None of the 31 variants cleared every requirement. The 2025 selection failed its 2026 check.

## Main findings

- **C + D led on profit.** Median net was $1,777.87 against $1,393.49, with closing drawdown down $61.08. The combination won all 20 fixed starts and all ten daily random schedules across both years. It won 20 fixed starts in 2025 and 18 in 2026. Median paired profit remained higher under all three execution stresses in each year. The cost was about $73 less invested per morning. Timing SD fell 17%, short of the required 20%. The corrected lower bound was −$423.81.
- **B + C + D earned the most among combinations improving pooled profit, use, timing dispersion and drawdown.** Net increased $339.76, use rose just 0.13 percentage points and timing sensitivity fell 24%. The worst of its 20 starts earned $1,469.08 versus $901.68 for the original's worst. It beat the original by at least $60.32 on each matching pooled start. It also led on all ten pooled random schedules. But most of the benefit came from 2025. In 2026 it won 13 fixed starts and four random schedules, with timing SD rising from $193.87 to $202.60. Its median paired gain became a loss of about $41 under five-second latency in 2026.
- **A + C was the stronger choice for consistent utilization.** Median profit, use, timing stability and drawdown all improved separately in both years. On pooled paths, about $115 more was invested per morning, timing sensitivity fell 54%, closing drawdown fell $121 and profit rose $164. The pair won nine random schedules. It led by only $15.06 in 2025 on a median basis, won 11 of 20 starts that year and lagged under all three 2025 execution stresses. It also lost to the older-events-only benchmark on 13 of 20 pooled starts.
- **A + C + D nearly matched B + C + D in total profit.** It raised morning use to 43.03% and reduced timing SD by 56%. The $1,730.59 median included a $7.96 shortfall against the original's 2026 median. Selecting solely on the two-year total would hide that difference.
- **All five together** earned $1,638.66, but the small increase in use came with $17.69 more drawdown and substantially lower 2026 profit. The filter E was the weakest standalone rule. It lowered use in every matched comparison and never improved pooled drawdown.

## Why the conclusions differ by year

The 2025 screen admitted 15 variants and chose B + D + E at $678.74. In 2026 it earned $939.58, below the original's $1,174.90, and beat it on only three fixed starts. Only AC, BC and ABC met the 2026 screen. None was a 2025 qualifier. The best adjusted lower bound of any variant was still negative at −$247.07. Historical advantages here do not establish a repeatable edge.

The table separates trade profits by entry year and first nomination. These are averages across 20 fixed starts after trading costs, excluding fixed account charges and other strategies. They explain where the differences came from. They do not add to the account medians.

| Portfolio | 2025 older events | 2025 scheduled | 2026 older events | 2026 scheduled |
|---|---:|---:|---:|---:|
| Original | $200.30 | −$323.77 | $75.18 | $105.27 |
| D | $244.76 | −$164.90 | $111.66 | $126.29 |
| CD | $249.19 | −$157.97 | $111.66 | $213.94 |
| BCD | $349.04 | −$193.29 | $27.09 | $223.13 |
| AC | $316.61 | −$429.77 | −$54.22 | $417.16 |
| ABCDE | $384.76 | −$94.00 | −$46.42 | $25.01 |

Splitting budgets reduced 2025 scheduled losses and increased the older group's contribution in both years. D changes both group caps and position sizes, so this test cannot distinguish their separate effects. Monitoring had a different role. A raised use and lowered timing dispersion in every matched comparison, yet raised fixed-start median profit in only eight. The additional fallback positions under A alone had median trade P&L of −$74.33 across fixed starts. Changes in which positions were displaced also affected the total.

Individual events still matter. Averaging the change in trade P&L across starts, BCD gained $81.14 on BF-B on June 4, 2025 and $73.13 on NKE on March 31, 2026, but gave up $91.13 on NKE on June 26, 2025. Removing the strongest relative week on each path left a median $224.33 paired advantage for BCD. That check does not eliminate selection risk.

**Next decision.** Prioritize CD and AC for a fresh forward comparison with the original and older-events-only controls. Separate the effect of smaller scheduled orders from the effect of reserving capacity for older events. Track fallback profits and displacement separately. The ten-second trigger and the quality filter need independent evidence before inclusion. Leave the paper worker unchanged.

## What changed

The reference is the [027 original](TIMING_027.md), the experimental Alpaca portfolio with study 024's older events and 025's scheduled earnings votes and insider confirmations. It includes the weekly, insider and Friday trades. It is separate from the paper worker. Letters refer only to changes in this experiment.

| Change | Entry decision |
|---|---|
| A · Immediate entry with fallback | Submit at the first check if eligible. After a failed check, search for a stable quote through second 55. Never retry a submitted order. |
| B · Delay-aware monitoring | On a start at least ten seconds late, require stable quotes even if the first check passes. Earlier starts use the original one-shot entry. With A, early starts get the fallback and late starts use B. |
| C · Defensive sizing | Halve scheduled order targets when the median completed reporting gap relative to SPY is negative. Use at least ten overnight Item 2.02 observations over 20 prior sessions, as in 027. No positive-environment increase. |
| D · Separate budgets | Within the $3,000 event limit, allocate $2,000 to older rules with up to $1,000 per name and $1,000 to scheduled trades with up to $500 per name. Count existing positions and pending orders. Neither group can borrow the other's capacity. C can halve $500 again. |
| E · Entry quality | Skip a quote with a negative predicted net return. Continue looking only if monitoring is enabled. Fit one expanding regression across the two event groups using data from completed trades only. |

The controls include the older event portfolio without scheduled additions, a deterministic calendar comparison replacing the scheduled rules, and a flat $1,000 event target. All pay the same data fee. The original targets $750 per event. First nomination determines the rule and exit on overlapping tickers. The account permits four concurrent event sectors and one open event per sector. It respects the $2,500 sector check at entry, the $7,500 weekly-plus-event cap and the $1,300 cash reserve. Existing weekly, insider and Friday rules are fixed across runs. Available cash and holdings may change.

## Historical inputs and execution

One continuous $10,000 account per path covers 488 US sessions from January 2, 2025 through December 11, 2026. All dates have been reviewed before. The ten-second split was suggested by 027 on these same dates. Treat it as exploratory even when comparing years separately.

- [Study 025](PORTFOLIO_025.md) supplies point-in-time [archived earnings schedules](https://github.com/wchen9/OhEarningsCal/tree/0d6ba365743f873c4c228997bb08a73863849120) available by 09:15 New York time and matching insider and peer information. Coverage includes 386 mornings with a following session in the same week. A calendar snapshot does not prove a release occurred as scheduled. The insider sample ends September 2026 and uses only prior filing dates.
- The [026 execution model](BROKERS_026.md) supplies the quote and fee assumptions. The 024 and 025 event windows include 2,281,210 recorded consolidated quote updates across the two caches, including overlaps. The model uses the earlier cache first. SPY remains a signal only. Weekly and insider clocks stay fixed. Only supplementary event starts move.
- Use the latest valid bid and ask less than five seconds old. Require a spread no greater than 0.2% of ask and an ask within 1% of the opening price. Stable entry requires three consecutive one-second checks with at least $1,000 displayed and no more than 0.1% variation across asks. The same still-valid quote may count more than once. The limit is the lower of 0.05% above the ask and 1% above the open, rounded down to cents. Same-second requests retain their original ordering.
- Orders arrive after one second and expire by 09:47. Require sufficient displayed size for 100 ms. Use available bid depth for exits. Fractional order eligibility, broker acceptance, queue position, hidden liquidity and partial fills are uncertain. The simulation includes $2,376 in data subscriptions, $80 in funding and withdrawal charges, date-specific regulatory fees and a further 0.08% execution allowance on each side. Returns are in dollars before personal tax.
- Morning use is mean open purchase cost after morning trading divided by $10,000. Overnight use samples cost at the close. Drawdown uses daily closing equity including the starting balance. Intraday losses could be larger. Buys count filled allocations. Active sessions include carried positions. Medians may be fractional and annual medians need not sum to pooled results.

## Quality model audit

[Gould and Bonart](https://arxiv.org/abs/1512.03492) study queue imbalance at a one-tick horizon. Using it to predict a longer holding period here is an unverified extension. [Patton and Verardo](https://doi.org/10.1093/rfs/hhs073) motivate separating exposure around earnings releases. They do not establish an optimal budget split.

Fit E on hypothetical $750 orders at seconds 0, 10, 20, 30, 40 and 50 that could fill on the quoted baseline path and liquidate at the required exit. Include opportunities regardless of portfolio capacity to avoid learning only from the model's own selections. Use baseline direct trading costs and the 026 corporate-action proxy. Exclude fixed account charges from individual training labels. Cap responses at ±10%. Give each stock and entry date a total weight of one. Use the same resulting forecasts under all stress conditions.

The inputs are spread divided by 0.2%, bid minus ask size divided by their sum, ask relative to the open in percentage points, three-second midpoint change scaled by 1,000 and clipped to ±1, a scheduled-event indicator and elapsed seconds divided by 55. Missing prior midpoints give zero change. Use a ridge penalty of 20 except on the intercept. Fit every morning using only exits before that day. The first active forecast was February 18, 2025 after reaching the minimum of 40 completed opportunities. The default beforehand was to accept. Two builds matched on all 2,069 examples from 468 stock-date pairs. Independently refitting from the weighted observation matrix reproduced all 488 daily coefficient vectors to within 0.000000001.

For diagnosis only, take the earliest fillable ten-second sample per stock and date after model activation. These are clipped training responses evaluated against the forecast made at the time, before portfolio constraints.

| Group | Year | Accepted examples | Mean net return | Rejected examples | Mean net return |
|---|---|---:|---:|---:|---:|
| Older events | 2025 | 74 | +0.74% | 9 | −0.04% |
| Scheduled | 2025 | 87 | −0.96% | 41 | −1.15% |
| Older events | 2026 | 72 | +0.07% | 19 | −0.79% |
| Scheduled | 2026 | 49 | −0.79% | 70 | +0.67% |

The filter separated the older examples in the intended direction in both years. Its scheduled decisions reversed in 2026. These observations overlap the portfolio study and are too limited to validate a new subgroup rule.

## Evaluation

Apply the [frozen plan](../QUANTLAB_EXPERIMENT_LOG.md) to all 31 subsets. Test 20 starts at 09:46:00–09:46:19 ET, each fixed across all sessions. In each year and pooled, require higher median net profit and morning use, at least 20% lower standard deviation of profit over starts, median closing drawdown no more than 10% higher and 15 or more paired profit wins. Choose the qualifying 2025 leader for the 2026 check or retain the original. The second year has already informed prior research.

Also require positive median paired improvements in the three execution stresses, after removing the strongest relative week per path and across ten matched daily random schedules with at least seven wins. Require a positive lower bound at the 0.05/31 quantile from 5,000 circular four-week resamples of the offset-averaged paired weekly changes. The correction covers this cycle's candidates only. Timing paths are dependent and do not supply independent market histories.

## Fixed starts across all portfolios

All figures are medians across the 20 timing paths except SD, which measures variation of net profit across the starts. Wins compare each run against the original at the same start. The letters refer to this study only.

| Change | 2025 net | 2026 net | Pooled net | Use | Drawdown | SD | 2025 wins | 2026 wins | Pooled wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $218.49 | $1,174.90 | $1,393.49 | 42.15% | $1,098.37 | $264.08 | - | - | - |
| legacy | $602.22 | $1,054.81 | $1,667.95 | 38.89% | $1,148.88 | $122.76 | 20 | 4 | 18 |
| calendar | $39.61 | $996.07 | $938.21 | 43.05% | $1,341.76 | $316.69 | 1 | 6 | 0 |
| flat | $209.91 | $1,220.07 | $1,403.67 | 44.05% | $1,055.78 | $351.88 | 9 | 12 | 9 |
| A | $248.44 | $1,210.53 | $1,455.76 | 44.11% | $999.75 | $101.19 | 12 | 10 | 13 |
| B | $242.90 | $1,200.66 | $1,456.13 | 43.31% | $1,082.78 | $184.54 | 8 | 6 | 8 |
| C | $222.55 | $1,301.34 | $1,515.79 | 41.44% | $1,027.54 | $227.32 | 8 | 20 | 15 |
| D | $438.84 | $1,245.37 | $1,678.18 | 41.87% | $1,059.70 | $231.27 | 20 | 18 | 20 |
| E | $399.76 | $825.61 | $1,250.25 | 40.24% | $1,137.75 | $313.18 | 20 | 2 | 9 |
| AB | $248.66 | $1,171.96 | $1,408.58 | 44.09% | $1,033.46 | $132.94 | 13 | 7 | 11 |
| AC | $233.55 | $1,354.79 | $1,557.13 | 43.30% | $977.24 | $121.42 | 11 | 18 | 15 |
| AD | $474.65 | $1,073.69 | $1,581.18 | 43.57% | $985.31 | $101.36 | 19 | 4 | 15 |
| AE | $464.36 | $887.07 | $1,325.73 | 42.75% | $1,172.98 | $202.85 | 18 | 0 | 8 |
| BC | $255.81 | $1,315.52 | $1,527.85 | 42.53% | $1,054.56 | $153.33 | 12 | 20 | 15 |
| BD | $469.95 | $1,148.32 | $1,612.35 | 42.80% | $1,061.35 | $226.16 | 20 | 10 | 20 |
| BE | $475.65 | $790.00 | $1,338.00 | 41.78% | $1,178.72 | $262.10 | 20 | 0 | 11 |
| CD | $431.62 | $1,330.21 | $1,777.87 | 41.42% | $1,037.29 | $219.00 | 20 | 18 | 20 |
| CE | $377.13 | $916.40 | $1,297.22 | 39.72% | $1,131.06 | $237.97 | 18 | 2 | 8 |
| DE | $565.45 | $998.13 | $1,593.94 | 40.34% | $1,097.94 | $266.98 | 20 | 3 | 20 |
| ABC | $259.46 | $1,315.52 | $1,508.33 | 43.30% | $1,008.21 | $138.36 | 12 | 18 | 15 |
| ABD | $465.43 | $1,062.25 | $1,518.44 | 43.55% | $1,010.11 | $124.33 | 19 | 2 | 15 |
| ABE | $468.30 | $875.96 | $1,354.88 | 42.66% | $1,180.68 | $189.89 | 18 | 0 | 9 |
| ACD | $515.29 | $1,166.94 | $1,730.59 | 43.03% | $1,008.20 | $115.89 | 19 | 11 | 18 |
| ACE | $436.57 | $978.58 | $1,395.98 | 42.04% | $1,145.46 | $171.56 | 18 | 0 | 8 |
| ADE | $654.40 | $948.68 | $1,607.08 | 42.79% | $1,114.35 | $157.69 | 20 | 0 | 17 |
| BCD | $499.92 | $1,212.20 | $1,733.25 | 42.28% | $1,047.50 | $200.25 | 20 | 13 | 20 |
| BCE | $466.26 | $888.12 | $1,383.62 | 41.15% | $1,145.06 | $193.23 | 19 | 2 | 10 |
| BDE | $678.74 | $939.58 | $1,639.96 | 41.83% | $1,134.99 | $196.30 | 20 | 3 | 19 |
| CDE | $547.85 | $1,048.17 | $1,607.45 | 39.97% | $1,103.70 | $236.18 | 20 | 3 | 19 |
| ABCD | $521.49 | $1,136.94 | $1,623.90 | 43.02% | $1,033.01 | $131.02 | 19 | 7 | 18 |
| ABCE | $443.58 | $971.31 | $1,434.53 | 41.96% | $1,149.27 | $158.60 | 18 | 2 | 9 |
| ABDE | $667.83 | $939.03 | $1,622.88 | 42.69% | $1,135.00 | $143.72 | 20 | 2 | 16 |
| ACDE | $620.97 | $982.31 | $1,633.44 | 42.32% | $1,102.89 | $150.54 | 20 | 1 | 17 |
| BCDE | $632.69 | $1,005.68 | $1,648.03 | 41.40% | $1,122.15 | $171.09 | 20 | 4 | 18 |
| ABCDE | $640.29 | $978.11 | $1,638.66 | 42.22% | $1,116.07 | $134.50 | 20 | 3 | 16 |

## Daily timing variation and stress tests

The first four measures cover ten matched schedules with a random starting second from 0 to 19 each morning. The next five show dollar changes from the original. Each execution stress uses paired starts at seconds 0, 5, 10 and 15. Slow allows five seconds for arrival. Strict requires twice the depth for 500 ms and a cent of price improvement on limits. Double uses 0.16% per side. Omit best subtracts the strongest incremental week on each normal path before taking the median. Lower is the multiplicity-adjusted weekly bootstrap bound.

| Change | Random net | Random use | Random SD | Wins / 10 | Slow | Strict | Double | Omit best | Lower |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $1,592.35 | 42.19% | $246.38 | - | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| legacy | $1,648.86 | 38.86% | $92.21 | 8 | $53.34 | $116.88 | $268.16 | $72.18 | -$1,203.28 |
| calendar | $867.60 | 43.04% | $330.26 | 0 | -$253.53 | -$409.62 | -$368.12 | -$567.39 | -$1,652.17 |
| flat | $1,613.16 | 44.06% | $334.16 | 5 | $51.06 | $49.79 | -$40.68 | -$79.34 | -$481.67 |
| A | $1,557.87 | 44.09% | $178.94 | 4 | $0.51 | $66.05 | -$118.14 | -$30.55 | -$728.46 |
| B | $1,552.35 | 43.12% | $280.36 | 6 | $28.66 | $42.11 | -$27.78 | $0.00 | -$459.71 |
| C | $1,617.13 | 41.49% | $205.33 | 9 | $94.73 | $109.74 | $134.26 | $68.74 | -$429.76 |
| D | $1,748.99 | 41.84% | $165.78 | 10 | $225.47 | $261.24 | $323.28 | $193.45 | -$247.07 |
| E | $1,379.36 | 40.40% | $133.48 | 3 | -$21.72 | -$40.94 | $4.36 | -$164.16 | -$985.07 |
| AB | $1,507.02 | 44.09% | $178.53 | 4 | -$33.86 | -$19.49 | -$148.76 | -$88.89 | -$775.15 |
| AC | $1,673.05 | 43.28% | $155.58 | 9 | $87.80 | $184.04 | $20.54 | $145.23 | -$674.80 |
| AD | $1,594.66 | 43.55% | $139.73 | 6 | $39.72 | $130.92 | $36.87 | $41.64 | -$643.13 |
| AE | $1,419.03 | 42.72% | $182.38 | 3 | -$97.09 | -$99.47 | -$111.10 | -$229.48 | -$1,152.45 |
| BC | $1,614.75 | 42.38% | $224.46 | 7 | $76.84 | $167.09 | $71.16 | $105.20 | -$526.40 |
| BD | $1,635.97 | 42.67% | $214.87 | 7 | $150.60 | $235.50 | $153.18 | $115.56 | -$448.00 |
| BE | $1,373.55 | 41.41% | $263.90 | 4 | -$21.72 | -$40.94 | -$43.68 | -$134.08 | -$956.55 |
| CD | $1,815.26 | 41.38% | $137.38 | 10 | $273.60 | $334.72 | $405.55 | $295.42 | -$423.81 |
| CE | $1,350.38 | 39.88% | $111.32 | 2 | -$70.95 | -$48.97 | $47.64 | -$177.35 | -$999.60 |
| DE | $1,654.57 | 40.52% | $101.60 | 8 | $110.33 | $136.38 | $251.83 | $38.42 | -$692.52 |
| ABC | $1,602.18 | 43.27% | $140.99 | 5 | $50.14 | $135.08 | -$13.86 | $74.60 | -$738.92 |
| ABD | $1,541.03 | 43.53% | $119.48 | 5 | $26.39 | $119.14 | $12.21 | -$15.97 | -$711.08 |
| ABE | $1,513.96 | 42.65% | $202.58 | 4 | -$139.26 | -$121.00 | -$205.83 | -$209.26 | -$1,130.57 |
| ACD | $1,729.78 | 43.02% | $124.14 | 9 | $141.60 | $252.12 | $166.83 | $191.89 | -$696.07 |
| ACE | $1,407.55 | 42.01% | $158.03 | 3 | -$95.90 | -$35.83 | -$81.24 | -$181.32 | -$1,125.63 |
| ADE | $1,615.94 | 42.70% | $156.78 | 8 | $93.93 | $156.47 | $133.25 | $29.91 | -$1,000.73 |
| BCD | $1,726.01 | 42.17% | $187.32 | 10 | $218.71 | $345.54 | $287.76 | $224.33 | -$521.26 |
| BCE | $1,390.29 | 40.85% | $196.81 | 3 | -$80.79 | -$38.92 | -$27.02 | -$117.34 | -$946.00 |
| BDE | $1,640.75 | 41.50% | $196.42 | 7 | $151.50 | $178.99 | $194.68 | $70.93 | -$759.31 |
| CDE | $1,618.73 | 40.16% | $100.80 | 7 | $91.13 | $136.34 | $252.71 | $10.77 | -$825.29 |
| ABCD | $1,684.25 | 43.00% | $100.89 | 8 | $131.69 | $260.38 | $144.15 | $157.95 | -$756.92 |
| ABCE | $1,506.71 | 41.97% | $166.22 | 4 | -$143.86 | -$102.48 | -$182.23 | -$192.46 | -$1,122.59 |
| ABDE | $1,692.17 | 42.65% | $164.28 | 7 | $83.68 | $114.25 | $49.36 | $23.72 | -$1,015.82 |
| ACDE | $1,620.65 | 42.23% | $139.16 | 8 | $79.28 | $158.75 | $137.63 | $67.54 | -$1,046.25 |
| BCDE | $1,620.83 | 41.10% | $165.29 | 6 | $128.00 | $171.79 | $163.36 | $74.58 | -$884.62 |
| ABCDE | $1,688.92 | 42.18% | $144.11 | 7 | $66.26 | $109.02 | $48.64 | $61.44 | -$1,064.20 |

## Activity and timing range

Pooled medians. A half trade or half day is the midpoint between two paths. Minimum and maximum show the range of net profits over all 20 fixed starts.

| Change | At 09:46:00 | Minimum | Maximum | Buys | Buy days | Active days | Overnight | Costs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| control | $1,903.85 | $901.68 | $1,903.85 | 1329.5 | 337 | 487 | 32.40% | $3,342.65 |
| legacy | $1,610.67 | $1,394.38 | $1,770.60 | 1218.5 | 287 | 486 | 30.78% | $3,212.42 |
| calendar | $1,571.69 | $421.00 | $1,571.69 | 1362 | 356 | 487 | 32.85% | $3,378.82 |
| flat | $2,139.02 | $807.33 | $2,139.02 | 1322.5 | 335.5 | 487 | 33.38% | $3,414.92 |
| A | $1,635.18 | $1,318.05 | $1,670.40 | 1395 | 353 | 487 | 33.41% | $3,418.71 |
| B | $1,903.85 | $1,222.60 | $1,903.85 | 1368.5 | 344.5 | 487 | 32.99% | $3,388.30 |
| C | $1,833.09 | $1,089.65 | $1,833.09 | 1331.5 | 338 | 487 | 32.06% | $3,314.50 |
| D | $1,983.81 | $1,213.36 | $1,983.81 | 1321.5 | 335.5 | 487 | 32.28% | $3,329.71 |
| E | $1,787.92 | $738.91 | $1,920.23 | 1267 | 311 | 486.5 | 31.43% | $3,268.43 |
| AB | $1,635.18 | $1,222.60 | $1,670.40 | 1394.5 | 353 | 487 | 33.39% | $3,418.61 |
| AC | $1,623.41 | $1,379.15 | $1,785.93 | 1396 | 354 | 487 | 33.01% | $3,387.02 |
| AD | $1,660.47 | $1,384.60 | $1,731.59 | 1374 | 349.5 | 487 | 33.22% | $3,390.70 |
| AE | $1,605.49 | $932.04 | $1,798.41 | 1346 | 339.5 | 487 | 32.73% | $3,363.76 |
| BC | $1,833.09 | $1,377.25 | $1,833.09 | 1369.5 | 345.5 | 487 | 32.61% | $3,357.44 |
| BD | $1,983.81 | $1,328.36 | $1,983.81 | 1352.5 | 342.5 | 487 | 32.80% | $3,363.51 |
| BE | $1,787.92 | $1,032.36 | $1,920.23 | 1316.5 | 329.5 | 487 | 32.21% | $3,328.37 |
| CD | $1,964.17 | $1,323.39 | $2,042.18 | 1324 | 336.5 | 487 | 32.05% | $3,311.27 |
| CE | $1,716.45 | $842.93 | $1,716.45 | 1268.5 | 312.5 | 486.5 | 31.17% | $3,247.99 |
| DE | $1,933.05 | $998.05 | $1,978.35 | 1261.5 | 309.5 | 486.5 | 31.50% | $3,270.33 |
| ABC | $1,623.41 | $1,377.25 | $1,785.93 | 1395.5 | 354 | 487 | 32.99% | $3,386.84 |
| ABD | $1,660.47 | $1,328.36 | $1,731.59 | 1374 | 349 | 487 | 33.20% | $3,391.44 |
| ABE | $1,605.49 | $1,032.36 | $1,798.41 | 1344 | 338.5 | 487 | 32.68% | $3,361.10 |
| ACD | $1,745.10 | $1,505.30 | $1,855.26 | 1376 | 350.5 | 487 | 32.96% | $3,368.94 |
| ACE | $1,580.45 | $993.75 | $1,677.66 | 1346.5 | 340 | 487 | 32.38% | $3,335.86 |
| ADE | $1,707.56 | $1,208.41 | $1,840.11 | 1334 | 337 | 487 | 32.83% | $3,358.97 |
| BCD | $1,964.17 | $1,469.08 | $2,042.18 | 1354 | 343 | 487 | 32.55% | $3,342.52 |
| BCE | $1,716.45 | $1,091.15 | $1,716.45 | 1317.5 | 330.5 | 487 | 31.90% | $3,302.91 |
| BDE | $1,933.05 | $1,316.00 | $1,978.35 | 1308 | 328.5 | 487 | 32.30% | $3,325.62 |
| CDE | $1,867.20 | $1,040.91 | $1,918.28 | 1263 | 311 | 486.5 | 31.32% | $3,256.00 |
| ABCD | $1,745.10 | $1,469.08 | $1,855.26 | 1376 | 350 | 487 | 32.94% | $3,369.43 |
| ABCE | $1,580.45 | $1,091.15 | $1,677.66 | 1344.5 | 339 | 487 | 32.33% | $3,333.60 |
| ABDE | $1,707.56 | $1,316.00 | $1,840.11 | 1332 | 336 | 487 | 32.78% | $3,356.01 |
| ACDE | $1,681.54 | $1,242.97 | $1,783.37 | 1335 | 338 | 487 | 32.60% | $3,340.18 |
| BCDE | $1,867.20 | $1,338.54 | $1,918.28 | 1309 | 329.5 | 487 | 32.09% | $3,307.92 |
| ABCDE | $1,681.54 | $1,338.54 | $1,783.37 | 1332.5 | 337 | 487 | 32.55% | $3,336.91 |

## Marginal effect of each change

Compare every subset without a given rule with the otherwise identical subset including it. The counts show how often adding the rule improved each measure across 16 such pairs. These comparisons reuse the same data. The final two columns give median changes across pairs.

| Rule | Net up | Use up | Drawdown down | Timing SD down | Random net up | Net change | Use change |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 8 | 16 | 10 | 16 | 8 | $1.88 | +1.25 pp |
| B | 10 | 8 | 1 | 12 | 6 | $13.93 | +0.43 pp |
| C | 16 | 0 | 13 | 12 | 10 | $75.68 | -0.54 pp |
| D | 16 | 8 | 13 | 13 | 16 | $249.77 | 0.00 pp |
| E | 4 | 0 | 0 | 2 | 5 | -$91.19 | -1.35 pp |

## Reproduction and audit

Use the original snapshots through [027](TIMING_027.md). Both commands run offline from the project root.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/run_028.py
.\.venv\Scripts\python.exe -B scripts/experiments/score_028.py
```

Open `var/experiments/ql-cycle-028/report.html` to toggle rules, clocks, periods and benchmarks. The folder includes `summary.csv`, matched comparisons, individual paths, Friday week changes, random schedules, event contributions, first-second ledgers, training observations, daily coefficients, manifest and decision files. No local market data or trading configuration is included with the code.

The 35 portfolios span 20 fixed starts, 12 stress paths and ten random schedules each. Of 1,470 portfolio and schedule combinations, 384 have identical decision rules by construction. B is inactive on early fixed starts and overrides A on late starts. The simulator ran 1,086 distinct paths and repeated all 35 second-ten paths without the execution and decision caches. Each repeated metric matched exactly. The four controls matched study 027's saved paths on all 42 schedules. Random schedules use seed 27028. The bootstrap uses seed 27027. See the [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) for fingerprints and the pre-score decision rules.
