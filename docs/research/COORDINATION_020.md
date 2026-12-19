# 020 · Coordinating weekly and Quiet orders

December 19, 2026 · Simulation only · USD · January 2, 2025 through December 11, 2026

**Start a future observation trial with the selective weekly entries from [019](RETRIES_019.md). Keep the existing worker in charge of all orders.** Among the six new variants, only intraday recovery improved pooled utilization as well as profit versus current. Its extra purchases lost money. No candidate satisfied the annual and pooled criteria. For Quiet, changing to IEX entry data reversed the apparent contribution. New evidence is needed before enabling orders.

## Main replay

Each path includes the rest of the portfolio on the same $10,000 account. Net includes modeled costs. Drawdown uses daily closing equity. Use is the mean cost of positions after morning trades as a percentage of starting capital. Active days include holdings and purchases out of 488 sessions. The two 019 comparisons include redistributed opening budgets and Quiet.

| Portfolio | 2025 | 2026 | Net | Drawdown | Use | Overnight | Buys | Active days |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Current | $736.15 | $1,447.89 | $2,184.03 | $1,379.05 | 40.34% | 33.17% | 1,594 | 487 |
| 019 selective parent | $1,056.47 | $2,379.25 | $3,435.72 | $1,281.52 | 39.42% | 30.97% | 1,400 | 484 |
| 019 patient | $1,016.65 | $2,378.78 | $3,395.43 | $1,093.36 | 34.52% | 27.01% | 1,255 | 482 |
| A · Confidence | $1,046.97 | $2,391.08 | $3,438.06 | $1,301.15 | 39.51% | 31.04% | 1,401 | 484 |
| B · Dynamic sizing | $1,144.51 | $2,096.94 | $3,241.45 | $1,145.15 | 40.01% | 31.40% | 1,395 | 484 |
| C · Competition | $1,013.08 | $2,009.93 | $3,023.01 | $1,240.93 | 38.33% | 30.24% | 1,399 | 484 |
| D · Intraday recovery | $996.62 | $2,349.02 | $3,345.64 | $1,335.87 | 40.71% | 32.00% | 1,427 | 484 |
| E · Environment switch | $970.28 | $2,059.06 | $3,029.34 | $1,157.13 | 37.17% | 29.16% | 1,332 | 482 |
| F · Combined | $1,129.10 | $1,576.36 | $2,705.46 | $1,093.58 | 37.79% | 29.77% | 1,361 | 484 |

- **A** added $2.33 relative to the selective parent, with $19.63 more drawdown. It lost $9.50 relative to that parent in 2025. Totals and differences are calculated before rounding.
- **B** cut drawdown by $136.37 versus the parent but gave up $194.27 net. It invested less than current in both years.
- **C** favored weekly positions in 45 weeks, Quiet in 44 and neither in 11. It gave up $412.71 versus the parent.
- **D** invested about $37 more per session than current. In 2025 use fell from 42.24% to 41.98%. In 2026 it rose from 38.34% to 39.38%. There were 58 attempts and 27 fills across 25 dates. Those purchases lost $76.89 and $22.83 respectively. The portfolio trailed its parent by $90.08 after cash and position interactions. Keep the 09:35 cutoff.
- **E** chose selective in 57 weeks and patient in 43. It gave up $406.38 relative to the parent and finished below either fixed mode.
- **F** trailed its parent by $730.26. Removing confidence, dynamic sizing, competition, recovery or switching individually produced $2,659.76, $2,411.19, $2,870.71, $2,648.95 and $3,307.59. Removing the environment switch helped most. None of those five comparisons qualified.

No primary rule passed the 2025 selection, so the chronological decision retained the current $1,447.89 result in 2026. D's pooled lead over current was still $809.59 after dropping the best incremental week, yet the 95% resampled interval for the lead was −$219 to +$2,653. A's interval was −$99 to +$2,687. All intervals included zero before adjustment for multiple tests. No untouched period remains in these dates.

## What would transfer to the worker?

**The signal feed changed the answer.** With consolidated entry bars and quotes, the 019 selective parent's Quiet trades earned $424.55 on 168 buys. With IEX entry bars and quotes they lost $26.19 on 118 buys, losing $15.62 in 2025 and $10.57 in 2026. There were 158 missing Quiet opening references or mappings under IEX. The account totals also reflect changed capacity for other positions. Historical access to consolidated data does not establish access to a real-time feed.

| Two-year net | Current | Parent | A | B | C | D | E | F |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Double costs | $1,454 | $2,604 | $2,608 | $2,369 | $2,222 | $2,497 | $2,236 | $1,890 |
| Five-second latency | $1,842 | $2,648 | $2,613 | $2,390 | $2,104 | $2,561 | $2,473 | $2,173 |
| Strict depth and price | $2,126 | $3,041 | $3,160 | $2,995 | $2,843 | $2,869 | $2,547 | $2,556 |
| Ten seconds later | $2,177 | $3,043 | $3,049 | $3,280 | $2,779 | $3,010 | $3,119 | $2,781 |
| Consolidated weekly signal | $2,547 | $2,450 | $2,505 | $2,197 | $2,071 | $2,453 | $1,616 | $1,073 |
| IEX entry data | $2,184 | $2,981 | $2,990 | $2,861 | $2,981 | $2,903 | $2,605 | $2,458 |
| IEX and weekly basket caps | $2,184 | $2,981 | $2,990 | $2,885 | $2,996 | $2,898 | $2,605 | $2,539 |

The base replay exceeded at least one current basket's total on seven entry dates for B, five for C, two for D and six for F. All respected the aggregate research caps. The last row enforces the worker's $3,000 Adaptive, $1,800 Mix, $1,500 Followers and $1,200 Joint limits on pending and filled allocations. Flexible slots and independent reservations are still simulated. None of the six increased pooled utilization versus current under this scenario. Quiet itself lost money in all six.

**Best first implementation candidate.** The archived [019](RETRIES_019.md) selective weekly variant with opening-budget redistribution and no Quiet earned $1,128.47 and $1,881.86, $3,010.33 pooled, with $1,136.09 drawdown and 34.46% use. This includes other existing strategies. It bought 1,233 positions on 245 dates, had exposure on 482 sessions and averaged 28.49% overnight. Its weekly purchases stayed within the four basket totals. It kept $479.39 of incremental profit after removing its strongest week. Its $1,978.82 result under consolidated weekly quote eligibility trailed the comparable $2,546.68 baseline. It is an observation candidate with lower utilization and feed sensitivity. Adding IEX Quiet reduced comparable portfolio net by $28.97 to $2,981.36, increased use to 37.94% and raised drawdown to $1,227.79. The combined designs have too little supporting evidence for paper activation.

## Test definitions

The 019 selective parent redistributes missing opening allocations pro rata within each basket. It buys at a 101% opening cap when the first completed minute closes above the open and the current ask confirms that close. Otherwise it starts bidding 0.20% below the previous completed minute close at 09:31:20. The patient control always uses the latter entry. Both allow different symbols to proceed independently, and bid 0.15% below the previous minute close for Quiet Continuation on later days of the week.

Each individual test changes only the parent. The combined design uses all five changes. The five further comparisons each remove one feature from the combined design. They diagnose interactions and are excluded from selection.

| Rule | What the portfolio knows when it decides |
| --- | --- |
| A · Confidence weights | Preserve original allocations for names with an opening bar. Allocate only the missing budget in proportion to the original amount times a score. Start at one, add one for positive prior three-session strength relative to SPY and one for a positive completed first minute. |
| B · Dynamic sizing | Starting weekly sizes rise 25% when SPY conditions are favorable and that weekly strategy has positive recent net per dollar. Cut 25% when both are negative. Otherwise keep original sizes. |
| C · Competition | Compare net per dollar of completed weekly and Quiet positions. If Quiet wins, reduce weekly requests 20%, cap the weekly allocation at $6,000 and raise the Quiet order ceiling to $1,000. If weekly wins, increase weekly requests 20% and lower Quiet to $500 per order. A tie or missing history leaves Quiet at $750. |
| D · Intraday recovery | Between 09:46 and 09:50, reconsider only expired weekly bids with no position or conflicting sale. Require a fresh IEX ask inside the opening band confirming an above-open close in the last three completed minutes. Bid 0.10% below that close. Reserve up to three $500 positions, one per name, in existing plan order with original scheduled exits. |
| E · Environment switch | Use selective entries only when SPY closed above its 20-session average and its 10-session volatility is at most 1.25 times its 60-session volatility. Use patient entries otherwise. |
| F · Combined | Choose entry mode first, assign confidence weights, apply basket and competition sizing, then evaluate the separate recovery opportunity. |

B and C each require three exits per relevant group within the prior 20 sessions. Performance uses net realized dollars divided by purchase cost. No current-day exits participate. Update at each weekly entry and retain the choice for that week. In C, strategies trade at different times, so competition changes budget priority. It cannot revoke an already filled position. C and B can request more than the weekly budget. Reserve in eligible poll order with hard account, order and ticker limits. A skipped opening bar and a rejected bid are different events.

### Data and execution

One $10,000 account per simulation, preserving $1,300 cash, $900 for shared strategies and $300 for Friday trades in the [014 accounting model](ALLOCATION_014.md). Weekly and supplemental positions share a $7,500 cap. A single order is limited to $1,000 and aggregate cost per ticker to $2,000. Quiet uses up to four positions across distinct sectors with $3,000 total headroom. New weekly orders stop before 09:35 New York time. D is a separate signal after modeled expiry and settlement.

[Cycle 018](EXECUTION_018.md) supplies the quote and opening data for weekly and Quiet entries. New 09:46–09:50 IEX and consolidated quotes cover the recovery window. Additional IEX quotes and bars on Quiet dates allow a local-feed comparison. The main replay uses IEX for weekly and recovery signals and consolidated data for Quiet signals. Every tested buy requires a valid two-sided market and sufficient consolidated ask size at or below limit for 100 ms after a one-second delay. The strict replay requires 500 ms, double size and one cent of improvement. The offset replay shifts polling by ten seconds. Additional scenarios use five-second latency, doubled costs, consolidated weekly quote eligibility, or IEX entry data for Quiet.

Model 8 bp plus $0.01 per side in addition to the quoted purchase price. Carry over earlier modeled exits, insider, mean reversion and Friday activity. The archive stops new insider signals after September 9, 2026. A displayed quote is evidence of potential execution, with partial fills, routing, cancellation and queue uncertainty remaining. [Alpaca documents limitations of paper fills and IEX access](https://docs.alpaca.markets/us/docs/paper-trading). The IEX replay checks entry bars and quotes. It still uses historical universe, sector and end-of-day inputs for candidate ranking.

### Decision rule

Require higher profit and average daytime capital use than current in each year and pooled, closing drawdown within 10% of current in each year and pooled, and positive pooled advantage after doubling implementation costs and after dropping the strongest incremental week separately. Use the same checks within 2025 to select the highest-net primary candidate for the chronological 2026 comparison. The controls and feature removal tests cannot win selection. Both years have been analyzed in prior cycles. Four-week paired circular resampling (5,000 draws, seed 19019) gives exploratory intervals and a family-adjusted one-sided lower bound across comparisons.

## Worker readiness and implementation order

This is a proposal for a future paper change. No process, order, configuration, migration or deployment is part of 020.

1. **Start with a separate observer.** Record the existing plan ID and version, prior session cutoffs, quote feed, exchange and arrival timestamps, bid and ask sizes, completed-minute availability, decisions, reasons for skips, prices, cash and hypothetical fills. Keep its credentials and interfaces limited to data reads. It must never reserve real paper funds, submit orders or reuse the worker's order ledger. Compare the current rule and the frozen research candidates on exactly the same observations. The worker's existing `research_only` switch changes strategy enrollment. It should not be used as a substitute for an observer.
2. **Resolve order ownership before independent buys.** [The paper basket](../../src/quantlab/paper_basket.py) currently waits for pending buys, tracks positions per strategy and sizes weekly entries with fixed strategy and slot limits. Preserve the global pause for unknown orders, unexplained balances and unconfirmed submissions. Only identified, reconciled orders can have a narrower hold. Atomically reserve maximum cost and fees per basket, symbol and account before submission. Assign shared fills deterministically across slots and retain the parent exit schedule. Release only confirmed canceled or rejected amounts and reconcile partial fills first. [Alpaca order states](https://docs.alpaca.markets/us/docs/orders-at-alpaca) distinguish a cancellation request from a confirmed cancel.
3. **Test weekly pricing first.** [Weekly opening logic](../../src/quantlab/worker_weekly.py) currently accepts only the completed first IEX minute and retries missing bars. A temporarily late bar can arrive after redistribution. Freeze a dated allocation snapshot with explicit missing-data reasons, so a returning name cannot spend its allocation twice. Retain the five-minute cutoff, one-percent band, fractional eligibility and existing exits. Verify duplicate polling, delayed data, sell holds, late fills after cancel, restart recovery, manual orders and cash reconciliation. Keep earlier holdings on their original exits during rollback.
4. **Validate Quiet separately.** It needs a point-in-time universe, sector membership, matched daily ranking data and 09:46 inputs. Reproduce the actual intended feed and latency in shadow. Verify candidate coverage, same-name conflicts with insiders, sector limits, next-session exits, early closes and days with stale or no data. Model the weekly and Quiet allocation from one cash ledger before enabling either new sizing or separate late recovery.
5. **Require new evidence before activation.** A proposed observation minimum is 12 fresh weekly decisions and 30 distinct Quiet entry dates, continuing longer if uncertainty remains. Compare weekly net, capital use, drawdown, fill rate and missing data against the simultaneous current control. Require no unexplained reservations, duplicate buys, cap breaches or out-of-window submissions. This minimum checks operations and does not establish profitability. Obtain explicit authorization before changing paper behavior, budgets or services.

## Reproduction

The local 018 and 019 inputs must already be present. The first two commands use the configured Alpaca historical data credentials only for missing files. The replay runs offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/quotes_020.py --fetch
.\.venv\Scripts\python.exe -B scripts/experiments/iex_020.py --fetch
.\.venv\Scripts\python.exe -B scripts/experiments/coordination_020.py
```

Open `var/experiments/ql-cycle-020/report.html` for the six experiments, five feature removal checks and three controls. The 112 paths cover eight scenarios over six reporting periods. Nearby CSVs include the base trade and order ledgers, late attempts, weekly policies, daily equity, coverage, all-period summary, selection and resampling results. The local manifest contains input and output fingerprints.

The study reused 10,978,331 historical quote updates from 018 and fetched another 10,885,666 in 461 files, plus 261 IEX opening-bar files. The additional IEX tape covered 1,391 of 1,512 Quiet stock-dates and 1,225 of 1,408 weekly stock-dates. Consolidated recovery quotes covered 1,397 of 1,408. New quote and bar SHA-256 `bbf8231ba2a0fbb564eaee1fb364916fa2676a817ff83cd2ea2a8a106514c20c`. The [experiment log](../QUANTLAB_EXPERIMENT_LOG.md) records the remaining fingerprints. Repeat runs reproduced the first seven scenarios and base ledgers exactly. All 14 base portfolios reconciled position P&L with equity. The three historical controls matched 019 for every overlapping scenario and period.
