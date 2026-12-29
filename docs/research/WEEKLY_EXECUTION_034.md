# 034 · Missed weekly entries

## Protocol frozen before scoring

Simulation only. Use the same frozen inputs as 033, including the 018 consolidated quote tape and opening bars (SHA-256 `dcdcea803960a1f2549423450a8b7bae124cd8e2e78acc4db668ee651f867834`). Reproduce all five distinct BC start phases. Score January 2, 2025 through December 11, 2026 on a continuous $10,000 account with the 014 sizing, other strategies, reserves and exits. These dates have been used for research before. December 28 is a separate incident and cannot select a variant.

Hypothesis: filling genuine gaps selectively may outperform changing every quote, and the two sides of the entry band need not contribute equally. Test every combination of these alternatives, with IEX / 1–1 / cap as the reference.

- **Data** — IEX only, consolidated opening bar only when IEX lacks it, consolidated quote only when IEX has none valid, both fallbacks, or consolidated throughout. Accept the first regular minute only. IEX quotes expire after 60s, consolidated signal quotes after 5s. No fallback just because the ask fails the band. Consolidated inputs assume real-time entitlements, with access fees excluded.
- **Band** — percent below and above the reference open, respectively: 1–1, 0.75–0.75, 1.5–1.5, 2–2, 2–1 and 1–2. The upper edge also sets the normal limit, rounded down to cents.
- **Execution** — immediate normal cap, immediate cap plus 25 bp of the open, normal cap with a single retry up to that higher limit, or a bid 15 bp below the qualifying ask with one retry up to the normal cap. The two higher ceilings deliberately allow fills above the signal band. Assume cancel requested at 30s and confirmed at 35s. The original order remains live until confirmation. Require a new valid in-band decision at or after confirmation for any retry. Never overlap orders or release those funds to other slots. No retry near cutoff if there is no time for replacement.
- **Timing** — poll every five seconds from 09:31 New York plus offsets 0–4s until strictly before 09:35. Hold each reservation separately. Aggregate same-symbol depth. The 018 fill test requires 100ms of sufficient consolidated offers, 1s routing. Repeat all policies and phases with doubled costs (base 8 bp plus one cent per side), stricter liquidity (twice the size, 500ms, one cent improvement), 16s routing, and a delayed start (15s late with 6s routing). Five phases measure sensitivity and are not independent samples.
- **Decision** — require more median filled slots, higher mean utilization and net profit across phases, and median maximum closing drawdown within 110% of the reference in 2025, 2026 and pooled. Use phase medians of all metrics. Rank passing 2025 candidates by 2025 net before checking 2026. Require positive pooled median paired profit gains under each stress and after removing the strongest incremental week. Show four-week paired bootstrap uncertainty for the primary comparison. A pass supports further observation only. Do not change any worker.
- **Limitations** — [Alpaca market data](https://docs.alpaca.markets/us/docs/about-market-data-api) distinguishes IEX and full market access. The [paper simulator](https://docs.alpaca.markets/us/docs/paper-trading) does not enforce displayed depth and may partially fill. The quote model is a proxy. A [limit](https://docs.alpaca.markets/us/docs/orders-at-alpaca) controls price but does not guarantee execution. This replay cannot recover routing state, quote delivery times, cancellations or historical broker decisions.

## Findings

**Keep the control.** Three variants cleared the 2025 screen, 24 cleared 2026 and 11 cleared the combined period. None cleared all three. No change to trading is warranted by this grid. The 2025 screen winner, IEX −2%/+1% with an extra 25 bp, earned $1,034.09 in 2025 but $1,601.30 in 2026 against $1,992.34 for the control. Its 2026 drawdown rose to $1,192.14 from $922.86.

All values below are medians across the five starting offsets, with no subscription cost. Account net includes other strategies and estimated trading costs. Drawdown uses daily closes. Annual medians need not sum to the combined median.

| Rules (IEX, ±1% and normal limit unless shown) | Filled / 2,392 | Average use | Net 2025 | Net 2026 through Dec 11 | Net combined | Drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Control | 1,295 | 42.46% | $942.17 | $1,992.34 | $2,789.18 | $1,341.74 |
| −1%/+2% | 1,420 | 46.20% | $771.28 | $2,711.04 | $3,299.70 | $1,431.91 |
| ±1.5% | 1,390 | 45.42% | $928.22 | $2,251.30 | $3,084.24 | $1,429.27 |
| ±2% | 1,445 | 46.96% | $857.86 | $2,420.68 | $3,123.18 | $1,441.23 |
| Full consolidated | 2,124 | 66.99% | −$825.56 | $2,565.55 | $1,555.36 | $2,363.17 |
| Full consolidated, ±2%, extra 25 bp | 2,210 | 69.86% | −$866.19 | $2,983.19 | $2,117.00 | $2,512.94 |

### Where the slots went

At the two-second offset the control missed 1,097 slots. There were 415 missing opens, 19 missing historical adjustments, 203 without a valid quote, 457 outside the band, one budget exclusion and two expired orders. Adjustments are an archive limitation. The archive assumes fractional eligibility for planned names. It cannot reproduce verification at every poll as required by the newer forward comparison. The grid measures the rules conditional on those assumptions.

- **Data.** All 96 alternatives to IEX increased median fills and reduced combined median net against IEX at the same band and order settings. At ±1% and the normal limit, opening fallback returned $1,947.85 on 1,465 fills, quote fallback $2,081.17 on 1,620 and both fallbacks $685.04 on 1,906. A subscription would lower results further if an upgrade were required.
- **Band.** The top combined net came from −1%/+2%. The gain was positive in every offset, ranging from $428.22 to $785.10. The median same-offset gain was $523.08, compared with $510.52 from subtracting the two separate medians. Average use rose 3.74 percentage points. Drawdown grew 6.7%. Median paired gains were −$145.92 in 2025 and +$669.00 in 2026. The wider upper band also raises the limit, so these results include both effects.
- **Orders.** A retry produced 1,295 fills and $2,789.00. Adding 25 bp immediately produced 1,297 fills and $2,736.51, with 76 purchases above the usual cap. The lower initial bid with one retry produced 1,209 fills and $2,418.68. These tests cannot establish the probability of a broker leaving a marketable order unfilled.

### Reliability and next step

For −1%/+2%, median paired gains remained positive with doubled costs ($461.53), the stricter liquidity test ($602.46), 16s routing ($397.79), a late start ($256.13) and removal of the strongest incremental week per offset ($274.47). Resampling 102 calendar weeks in four-week circular blocks, paired across all offsets, yielded a 95% interval of −$399 to +$1,558 from 5,000 draws with seed 3401. The interval includes zero and has no adjustment for selecting the best of 120 policies. Both years have already been studied. Track −1%/+2% alongside the control on new weeks with verified eligibility, timestamps for each order stage and quote age. Keep any comparison in simulation.

### Reproduction and checks

Use a development checkout with the private 001–019 inputs used by 033 (IEX SHA-256 prefix `5c942c1f805c`, SIP `9b875e8ec7c5`, 033 control paths `feb20bd6616c`). Run `.\.venv\Scripts\python.exe -B scripts/experiments/weekly_execution_034.py`. Append `--report` to rebuild only the offline viewer from completed tables. Local files live under `var/experiments/ql-cycle-034/`. The 488 daily closes span 100 active weekly openings. Each of 3,000 paths has two yearly rows and one combined row.

An initial validation stopped before scoring because the order policy name collided with an inherited field. The corrected run matched all 60 comparable 033 BC rows across four scenarios, five offsets and three periods on net, drawdown, use, fills, expirations and budget exclusions. Outcomes sum to planned slots for every row. Annual net and costs sum to each full path within rounding. The viewer was added after scoring. Output SHA-256 values follow.

- `paths.csv` — `798d0a0b03362e1bc77223eb4d7be1506accad24d8291d3a535ac167cfa11725`
- `summary.csv` — `f4fcc4f583f8fe38bfc04aa4095743939b5e086a008183bd68adc8a7edd97643`
- `screen.csv` — `f4ec142aa20c864308dd85e838b5492d0d228f8b2e0f511af756afee3520b4eb`
