# 021 · Should weekly strategies buy more when they agree?

**Decision.** Compare a graduated allocation on fresh weeks in simulation. Keep paper sizes unchanged. Strong agreement helped in the historical replay. Two votes alone provided little evidence of a better stock. The larger sizes increased the biggest weekly stock position from $1,250 to $1,835.93.

## The stock comparison

We reconstructed 100 weekly selections from January 2, 2025 through December 11, 2026. Each stock counts once in each week even when several baskets buy it. We counted selections before checking any quote. The 2,392 planned strategy purchases represented 1,356 distinct stock and week combinations. The current model filled 1,215 purchases on 99 entry dates, covering 686 of those combinations. Returns below are the arithmetic mean of each filled stock's combined net profit divided by its combined purchase amount for that week. Each strategy retains its own exit. A win means positive combined profit after costs.

| Selecting baskets | Planned | Filled | 2025 mean | 2026 mean | Combined mean | Median | Winners | Combined net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| One | 646 | 339 | −0.61% | −0.88% | −0.75% | −0.71% | 43.7% | −$792.95 |
| Two | 452 | 207 | −0.35% | +0.48% | +0.04% | −0.38% | 47.8% | +$95.22 |
| Three | 190 | 98 | +1.39% | +1.97% | +1.65% | +1.50% | 63.3% | +$1,582.16 |
| Four | 68 | 42 | +1.20% | +2.44% | +1.73% | +1.29% | 61.9% | +$909.56 |

Shared picks averaged +0.35% in 2025 and +1.11% in 2026, or +0.70% together. The 140 filled picks with three or four votes averaged +1.68% with 62.9% winners. Existing allocation already favors agreement. The average filled stock received $316 for a single selection and $788 for multiple selections.

### How reliable was that difference?

- Holding every filled name to the same week-end close at an equal $300 comparison size gave +0.76% for shared picks and −0.70% for single picks. For all planned names, an idealized open-to-close calculation gave +0.76% and −0.31%. The latter is a signal check without executable entry filters.
- Comparing the two groups only when both filled in the same week and weighting each week equally weakens the result. Shared picks led in 53 of 91 weeks. Their average lead was 1.08 percentage points, with a four-week block 95% interval from −0.27 to +2.54 points. It was −0.52 points in 2025 and +2.65 in 2026. Weeks with more fills receive more weight in the stock table above.
- Adaptive and Coordinated picked identical lists of stocks in 66 weeks. Independent also draws from the same leader and follower rankings. Counting identical baskets only once leaves +0.85% for shared picks and −0.57% for single picks. The same-week gap falls to +0.62 points with an interval of −0.69 to +1.97. Only two filled names had four distinct basket votes. Do not treat agreement as independent confirmation.

## Reallocating the existing $7,500 weekly budget

In each basket, multiply the base target by a relative weight, then divide the unchanged basket budget in proportion to these weights before observing prices. The graduated weights for one through four selections are 1, 1.25, 1.50 and 1.75. With two shared stocks in an otherwise single-pick basket, the two get larger allocations and the rest get smaller ones. If all names have the same weight nothing changes. Keep the $1,000 order limit and $2,000 combined ticker limit. Unfilled allocations stay in cash.

| Portfolio | 2025 net | 2026 net | Total net | Max closing drawdown | Average use | Net change |
|---|---:|---:|---:|---:|---:|---:|
| Current | $736.15 | $1,447.89 | $2,184.03 | $1,379.05 | 40.34% | — |
| Shared ×1.25 | $739.30 | $1,552.35 | $2,291.65 | $1,381.47 | 40.22% | +$107.62 |
| Shared ×1.50 | $743.67 | $1,634.47 | $2,378.14 | $1,381.94 | 40.13% | +$194.10 |
| Graduated | $834.64 | $1,611.28 | $2,445.92 | $1,381.43 | 40.45% | +$261.88 |
| Single ×1.25 | $735.16 | $1,339.79 | $2,074.95 | $1,374.94 | 40.46% | −$109.08 |

Each path starts with $10,000 and includes the same other automated strategies. The $1,000 reserve and $300 manual allocation stay in cash. Net changes use unrounded results. All five base paths had 1,594 entries on 247 buy days and 487 active days out of 488. Average use measures cost after morning trading. Overnight exposure went from 33.17% to 33.25% under graduated sizing. Its 2025 and 2026 drawdowns were $1,381.43 and $935.28, versus $1,379.05 and $895.58. Modeled costs totaled $733.46 versus $731.35.

**Selection and stresses.** Only graduated sizing passed the frozen 2025 overweight screen. Removing the best incremental week in 2025 wiped out both flat shared-weight gains. Graduated sizing then added $163.39 in 2026. It led the control in 60 weeks and trailed in 39. In the pooled sample it added $225.57 after dropping its best incremental week, $260.41 with doubled costs, $281.60 at five seconds of latency, $261.19 under stricter depth, $258.45 after shifting the polling clock and $237.57 using SIP ask eligibility. Each stress compares with the matching stressed control.

**Uncertainty.** The one-sided 95% lower bound adjusted across the four changes was +$23.51, meeting the predeclared rule. The two-sided 95% interval for the graduated gain was −$15.70 to +$537.13. These use different tails and the latter includes a loss. Both use 5,000 circular four-week block samples of paired weekly profit changes. The adjustment covers this study's four alternatives only. The same dates informed earlier studies. No untouched period remains.

**Attribution after scoring.** Reducing single picks saved $67.93. Two-vote stocks contributed −$80.23 to the change, three votes +$133.74 and four votes +$140.44. The largest three ticker contributions, MU, PLTR and HPE, totaled $171.24 of the $261.88. Removing those contributions leaves about $91 without reallocating their cash. This concentration and the mixed same-week evidence argue for observing fresh weeks before changing paper orders.

## Reproduction and limits

Run `.\.venv\Scripts\python.exe -B scripts/experiments/agreement_021.py` from the root with the archived 018–020 study inputs and their dependencies present. [The program](../../scripts/experiments/agreement_021.py) uses the [019](RETRIES_019.md) current execution model. Weekly selections use completed prior closes, dated membership and the adaptive choice from four completed weeks. Opening eligibility uses raw IEX minute bars and asks, a ±1% opening band and 20-second polls before 09:35 New York time. The consolidated historical offer must support the combined ticker size for 100 ms after one second of latency. Costs are eight basis points plus $0.01 each way. Exits use modeled opens or closes. Quotes cannot establish queue priority or exact broker fills. Archived insider signals end in September 2026.

The script checks the previous control order ledger and six sets of control metrics. Local evidence under `var/experiments/ql-cycle-021/` includes the planned selections, execution and equity ledgers, annual and pooled summaries, stress tests, attribution, block-length sensitivity and hashes. The study leaves the application, observations and paper account untouched.
