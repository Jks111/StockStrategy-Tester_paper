# 035 · Another chance for missed weekly purchases

## Protocol before scoring

Compare only simulated changes to the first-session five-second control in 034. Study 014 mixed retries with larger allocations, 031 added to winners and 034 tested data and order changes within the original window. This grid keeps the dollar limits fixed. The research inventory has 3,694 completed and 1,406 failed runs. All dates overlap prior research.

Use the 100 weekly plans in the frozen 001–018 inputs from January 2, 2025 through December 11, 2026. Warm up on 2024. There are 488 sessions, 482 in scored weeks, 2,392 weekly slots, 92 Monday starts and eight Tuesday starts. No missing Monday is imputed. Compare eight retry choices with all six combinations of an optional first-session fallback and three later replacement schedules, for 48 policies including the control.

- **No retry.** The worker only tries original picks on the first trading day.
- **Tuesday.** Retry only when the original attempt was Monday and the next day is Tuesday. Apply the usual band around Tuesday's own IEX open.
- **Tuesday below Monday close.** Require the Tuesday ask and actual modeled purchase price strictly below the prior close, with the limit rounded down to enforce that condition. This is the primary extra test.
- **Tuesday below Monday open.** Use the same rule against Monday's open.
- **Tuesday after a red Monday.** Retry only stocks whose Monday close was below their Monday open. This test does not constrain Tuesday relative to Monday.
- **Next session.** Try the following session even after a Monday holiday.
- **Week.** Try every remaining session, including the last morning with a same-day scheduled close, while the original weekly mandate remains in force. Respect any prior-close coordinated exit signal.
- **Requalify.** As above, but require the original name to retain a place in its basket on every intervening morning using only previous closes. Drop it permanently on loss of rank. Keep the adaptive book choice fixed.

### Replacements

First-session substitutes are either off or available starting at the first check at or after 09:34 New York. Later substitutes are off, Tuesday only or every remaining morning. Where original attempts are enabled, give them priority at each check and a three-minute head start. Otherwise begin checking replacements at 09:31. A fallback can displace an original that would first qualify later that morning. Never infer a miss from future prices. Pending orders keep their slots and cash through cutoff. Any fill consumes its slot for that week. In combinations the price test applies to the retry of the original stock. A substitute is a separate rule.

Use only the original pre-week rankings. Take the next eligible name from up to one more basket of ranked candidates. Preserve leader or follower roles in mixed and paired baskets. Continue the same correlation and peer screens for additional pairs and the same two-score vote for adaptive voting weeks. Coordinate exits for replacement pair members using their own groups. Skip a group once its exit is due. No duplicate ticker per strategy. Preserve existing cross-strategy overlap limits. A replacement takes the original allocation, with no top-ups or borrowing. Keep the original coordinated slot closed once its exit is due. Do not retry confirmed purchases or take over slots vacated by a sale.

### Execution and decision

Reuse the 034 IEX ±1% signal, cent-rounded cap, quote validity, consolidated depth, independent reservations and portfolio accounting. Use the same 09:31–09:35 New York window on each eligible day. Group simultaneous requests for the same ticker. Require regular first-minute opens and a displayed offer lasting 100ms after one second of routing. Use prior-close or open values on the adjusted daily scale for cross-day comparisons. No future close can affect selection. Opening SIP bars translate raw prices to the daily valuation scale. Simulate $10,000 including reserves and the other 014 strategies with 8 bp plus one cent per side. Compare offsets 0–4 seconds and repeat with double costs, stricter liquidity, 16-second routing and a 15-second late start with six-second routing. These are sensitivity tests, not independent samples.

Higher median net, fills and average deployment, with maximum closing drawdown at most 110% of control, are required in each year and pooled. Require positive pooled paired median net under all stresses and after removing each offset's strongest incremental week. Rank 2025 screen winners before examining 2026. Report a paired four-week block bootstrap with 5,000 draws and no multiple-testing adjustment. Any pass is exploratory. The model assumes fractional eligibility, end-of-window cancellation and observed market data. It cannot verify broker acceptance, routing, partial fills, historical account restrictions or live execution. This study does not change any worker.

## Findings

**Keep the control.** All 47 alternatives increased median purchases and average capital use, but also widened closing drawdown. Nine improved combined median profit. None beat the control on 2025 median profit. There was no 2025 qualifier to advance. Only two met the annual screen in 2026, the Tuesday rules using a red Monday or a discount to Monday's open. No policy passed the pooled or full screen.

The table reports separate medians across the five starting offsets. Net is for the shared account after trading costs. Annual medians need not sum to the combined figure. Use is the average morning cost of holdings divided by starting capital. A slot is one stock in one strategy, so a ticker can appear several times.

| Original retry | Ranked substitution | Filled | Use | 2025 net | 2026 net¹ | Combined net | Drawdown |
|---|---|---:|---:|---:|---:|---:|---:|
| None | None | 1,295 | 42.46% | $942 | $1,992 | $2,789 | $1,342 |
| Tuesday | None | 1,567 | 49.21% | $891 | $2,054 | $2,785 | $1,765 |
| Tuesday below Monday close | None | 1,440 | 45.95% | $695 | $1,950 | $2,578 | $1,696 |
| Tuesday below Monday open | None | 1,399 | 45.12% | $878 | $2,077 | $2,908 | $1,520 |
| Tuesday after red Monday | None | 1,398 | 45.11% | $898 | $2,216 | $3,114 | $1,519 |
| Next trading day | None | 1,591 | 49.68% | $853 | $2,077 | $2,775 | $1,805 |
| All later days | None | 1,870 | 53.92% | $431 | $1,930 | $2,212 | $2,043 |
| Retains rank | None | 1,368 | 44.20% | $874 | $2,045 | $2,739 | $1,473 |
| None | First morning | 1,807 | 57.74% | $935 | $2,059 | $2,882 | $1,541 |
| None | Tuesday | 1,919 | 58.72% | $622 | $1,348 | $1,961 | $1,951 |
| Tuesday | Tuesday | 1,919 | 58.75% | $535 | $1,753 | $2,247 | $2,125 |
| Tuesday after red Monday | First morning | 1,864 | 59.24% | $907 | $2,188 | $2,999 | $1,708 |
| All later days | Every morning | 2,250 | 67.10% | $333 | $1,997 | $2,166 | $2,072 |

¹ Through December 11. The frozen insider inputs are shorter than the weekly history. The same nonweekly inputs are used for each strategy.

### What drove the results

- **Tuesday below Monday's close.** This condition increased the median fill rate from 54.14% to 60.20%. The paired profit difference was negative for each start time, ranging from −$359 to −$122 with a median of −$211. The modeled trades lost ground even before costs. Median drawdown increased 26.4%. The paired 95% interval was −$1,179 to +$652.
- **Tuesday after a red Monday.** This was the highest combined median net, but it does not guarantee a discount on Tuesday. Profit rose in all five same-offset comparisons, by a median $150. Subtracting the two separate profit medians gives $325. Drawdown grew 13.2% and the 2025 median fell by $44. Paired gains remained positive under doubled fees ($93), stricter depth ($222), slow routing ($253) and a late start ($321). Removing the best incremental week in each offset changed the median gain to a $65 loss. The 95% interval of −$461 to +$637 includes zero.
- **Replacement timing.** Every one of the 32 combinations with later replacements earned less than its matched policy without them. First-morning replacements alone added 512 median fills. The $128 median paired profit improvement became a $151 loss at double costs. This policy also increased drawdown by 14.9%.
- **Full retries with replacements every morning.** This produced the highest use and filled 94.06% of slots. Incremental modeled trading costs were $502 at the paired median, accounting for most of the $537 paired decline in net profit. The median net and drawdown were both worse than the control.

The most informative further comparison would track Tuesday retries after red Mondays on fresh weeks with observed eligibility and broker confirmations. Keep the existing rules as the benchmark. No live or paper policy is promoted.

### Evidence and reproduction

Generate the weekly inventory with `scripts/experiments/retry_inputs_035.py` from the development checkout using the frozen 001–018 inputs. For missing market history the optional `collect(request)` adapter accepts an authenticated, read-only historical quote and bar reader. Keep authentication outside this folder. The original 018 quotes are reused for first-session primary names. The supplemental archive needs only IEX quotes where the first-minute open exists and consolidated quotes where an ask could be in band. On the combined tape, 9,980 of 13,148 symbol-days had an IEX opening print. Over 53 million IEX and consolidated updates were checked. No raw tapes or private records are published.

Run `.\.venv\Scripts\python.exe -B scripts/experiments/weekly_retries_035.py` with that local cache. Use `--report` to validate and rebuild the viewer from completed files. The ignored folder `var/experiments/ql-cycle-035/` contains the report, all paths, scenario medians, weekly comparisons, daily equity, coverage, screening results and 94,492 individual simulated fills for the aligned standard runs. All 75 control records matched 034 on net, drawdown, deployment, fills, costs, budget skips and expired orders. Every one of 488 standard control closes matched at all five start times.

The first run's pooled attribution suppressed negative retry and replacement results when combining annual counters. Fixed by retaining negative values and adding a regression test. A complete repeat matched all daily equity paths, fill logs, coverage, annual values and account measures. Only the two pooled attribution columns needed correction. The resampling test uses seed 3501, moving circular blocks and the same weeks across offsets.

- Weekly selection SHA-256 `263cacbedc29741afca0035b4802c139ed0ecddffbfc0f4a4e17cbc7b6aef4c1`
- Additional market data SHA-256 `5c29fb2ab8db11af3fa96243998ec395b03147cc3ffaa14101c7bba8880c9ed9`
- Original 034 paths SHA-256 `798d0a0b03362e1bc77223eb4d7be1506accad24d8291d3a535ac167cfa11725`
- Corrected 035 paths SHA-256 `4b881ade17b6077dbe4dd9046fd3594d143c7a981e1cbc8cb3df191f6bc85fb0`
