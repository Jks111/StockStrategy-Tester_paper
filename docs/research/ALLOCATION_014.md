# 014 · Can missed weekly orders fund profitable trades?

19 December 2026 · Simulation · USD · $10,000 starting cash · 488 NYSE sessions from January 2, 2025 through December 11, 2026.

**Keep the fixed budgets.** Every alternative invested more and earned less over the full sample. All five increased maximum daily closing drawdown by more than the predeclared 10% tolerance. None qualifies for paper deployment. The five-minute weekly cutoff is a separate user decision.

## Results after costs

| Policy | 2025 net | 2026 net | Total net | Worst drawdown | Day use | Overnight use |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A · Fixed | $1,078.98 | $3,085.30 | $4,164.28 | $1,339.81 | 56.2% | 45.8% |
| B · Equal | $115.98 | $3,433.69 | $3,549.67 | $2,013.51 | 64.3% | 51.8% |
| C · Confidence | $111.91 | $3,282.23 | $3,394.14 | $2,024.23 | 64.4% | 51.9% |
| D · Second chance | $186.29 | $3,576.33 | $3,762.62 | $1,913.44 | 64.4% | 51.8% |
| E · Sector rotation | $311.15 | $3,310.45 | $3,621.60 | $1,806.01 | 65.3% | 51.6% |
| F · Combined | $366.13 | $3,346.11 | $3,712.24 | $1,641.95 | 62.9% | 50.1% |
| SPY · Passive | $1,475.54 | $422.54 | $1,898.08 | $1,695.52 | 87.0% | 86.8% |

Drawdown is the largest fall from a portfolio high at daily closes. Annual windows start with the prior period's closing equity. Use is the mean cost basis as a percentage of the original $10,000, measured after morning entries and separately after close trades. These are snapshots. A position sold intraday can count toward morning use. The passive comparison buys $8,699.99 of SPY once at the first open and sells at the last close. It keeps $1,300 cash and has higher exposure than the strategies.

| Policy | 2025 DD | 2026 DD | 2025 use | 2026 use | Jan–Sep 2025 net | Jan–Sep 2026 net | Oct–Dec 11, 2026 net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | $1,339.81 | $1,023.10 | 56.0% | 56.4% | $977.96 | $3,085.91 | −$0.61 |
| B | $2,013.51 | $1,182.01 | 64.5% | 64.0% | $128.23 | $3,406.12 | $27.57 |
| C | $2,024.23 | $1,195.88 | 64.5% | 64.2% | $130.14 | $3,351.78 | −$69.55 |
| D | $1,913.44 | $1,134.64 | 64.5% | 64.4% | $126.61 | $3,549.81 | $26.52 |
| E | $1,806.01 | $1,224.50 | 64.8% | 65.8% | $308.05 | $3,279.85 | $30.61 |
| F | $1,641.95 | $1,209.56 | 62.8% | 63.1% | $345.27 | $3,385.45 | −$39.34 |
| SPY | $1,695.52 | $1,342.65 | 87.0% | 87.0% | $1,211.65 | $1,293.35 | −$870.81 |

The last archived insider signal was September 9, 2026. October onward checks weekly allocation without fresh insider plans. The differing results already appear in the matched January–September periods. The split is exploratory. These dates and much of the weekly selection logic were studied before this test.

## What happened to the money?

| Policy | Entries | Buy days | Active days | Days under 30% | Dollars bought | Costs | Extra trades net | Matched SPY net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2142 | 247 | 487 | 11 | $605,726.26 | $1,015.37 | $0.00 | $0.00 |
| B | 2322 | 306 | 487 | 11 | $707,507.86 | $1,181.33 | −$578.29 | −$496.87 |
| C | 2323 | 306 | 487 | 11 | $708,526.37 | $1,182.86 | −$733.85 | −$511.46 |
| D | 2362 | 319 | 487 | 7 | $712,605.95 | $1,190.46 | −$369.47 | −$314.94 |
| E | 2643 | 352 | 487 | 9 | $768,122.90 | $1,284.80 | −$501.30 | −$196.62 |
| F | 2530 | 340 | 487 | 11 | $724,973.04 | $1,213.57 | −$415.96 | −$311.20 |

Each filled strategy order counts separately, including overlapping tickers. Active days include carried positions. The matched control invests the extra orders' dollars in SPY at the same entry minutes and exit dates with identical trading costs. It measures the choice of stocks. Extra net can differ from the change in total profit because realized losses can reduce cash available for later base orders.

- D reduced days below $3,000 invested from 11 to seven. Its 37 retries lost $220.16 combined. Adding to winners accounted for $409.80 of D's $491.03 improvement in 2026. April and May together contributed about $655 of excess portfolio profit. Removing those two months reverses the 2026 advantage. This is a post-test diagnostic.
- E put about $909 more to work on an average day. Its 328 rotation trades lost about $534 after costs. Matched SPY earned about $26 on those rotations. Extra activity hurt even before charging all of the modeled fees and spreads.
- In F, the market filter reduced the drawdown increase to about 23%. Rotation still lost money in each year. Across all five variants, the matched SPY orders also lost money in aggregate over their respective holding periods. Both timing and stock selection deserve scrutiny.

## Cutoff versus starting late

| Policy | Five minutes | 15 minutes | 15 min use | 15 min DD | 15 min start at 09:38 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | $4,164.28 | $4,412.30 | 59.1% | $1,352.45 | $1,987.32 |
| B | $3,549.67 | $3,989.36 | 66.3% | $1,858.94 | $1,382.45 |
| C | $3,394.14 | $3,847.53 | 66.4% | $1,873.19 | $1,473.13 |
| D | $3,762.62 | $4,144.82 | 66.4% | $1,814.07 | $1,481.72 |
| E | $3,621.60 | $4,117.53 | 67.1% | $1,719.55 | $1,639.73 |
| F | $3,712.24 | $4,080.64 | 65.2% | $1,521.44 | $1,682.77 |

The last column delays first-day weekly attempts to 09:38 with the 09:45 cutoff. All other columns start after the opening minute, subject to eligibility. With fixed budgets, five minutes filled 1,763 of 2,392 weekly slots. There were 415 missing 09:30 bars and 214 other no-fills. Fifteen minutes filled 1,858. These are orders across books, not unique stocks. The extra time increased net in both 2025 ($1,129.70 vs $1,078.98) and 2026 ($3,282.59 vs $3,085.30). Delaying the start cut 2026 net to $497.42. Results describe the historical fill model. Real submission and cancellation times vary.

## Stress tests with the five-minute cutoff

| Policy | Double costs | Miss every fourth | Partial / reject | Slower fill | Start at 09:38 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | $2,911.04 | $3,409.87 | $3,766.78 | $2,847.43 | $390.04 |
| B | $2,264.89 | $3,237.03 | $3,239.61 | $2,503.17 | $390.04 |
| C | $2,135.66 | $3,194.36 | $3,134.18 | $2,519.78 | $390.04 |
| D | $2,511.22 | $3,180.02 | $3,514.83 | $2,780.60 | −$157.58 |
| E | $2,118.98 | $3,002.21 | $3,086.10 | $2,463.45 | −$504.60 |
| F | $2,276.01 | $3,223.18 | $3,201.55 | $2,555.08 | −$128.87 |

Each cell is total portfolio net. Double costs means 16 basis points and $0.02 per side. Every fourth missed week skips its primary entries. Partial execution rejects one fifth and halves another fifth of planned primary sizes on a deterministic rotating schedule. Slower fill requires an additional minute for opening limits. A 09:38 start misses all primary entries under a 09:35 cutoff. Supplemental orders can still qualify on later sessions. Legacy entry and exit paths remain frozen under stress.

| Policy | Excess vs A | Months ahead | Without best month | Double costs vs A | 95% block interval | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| B | −$614.61 | 8/24 | −$911.20 | −$646.14 | −$1,999.25 to $840.42 | False |
| C | −$770.14 | 8/24 | −$1,066.73 | −$775.38 | −$2,109.17 to $675.21 | False |
| D | −$401.65 | 9/24 | −$760.23 | −$399.82 | −$1,885.18 to $1,175.50 | False |
| E | −$542.67 | 6/24 | −$785.58 | −$792.05 | −$1,591.15 to $644.46 | False |
| F | −$452.04 | 7/24 | −$789.09 | −$635.02 | −$1,533.12 to $847.20 | False |

The [pre-score plan](../QUANTLAB_EXPERIMENT_LOG.md) requires higher net and use in both years, at most 10% more drawdown in both years and overall, and a positive pooled advantage after doubling costs and after removing the strongest incremental month. No variant passed at either cutoff. Intervals use 5,000 paired resamples of eight circular three-month blocks, seed 1400. All span zero. With only 24 months including a partial December, they are descriptive and unadjusted for multiple comparisons.

## Rules and limits

A runs the four weekly baskets with $7,500, shared mean reversion and insider strategies with $900 and Friday overnight with $300. The $1,000 reserve and unspent $300 manual allocation stay in cash. Replays use one continuous cash ledger per run. Maximum cost is $1,000 per order and $2,000 per ticker. The simulation ring-fences the smaller strategies. It can reuse confirmed weekly room up to $4,500. Each add-on needs at least $150 and must keep the sector at or below $2,500 at entry. It closes by the last session of that week.

- B adds equally to up to six weekly names above their entry price after the first close, ranked by trailing three-session excess return over SPY.
- C ranks and sizes by a score using completed trades in similar market conditions (25%), recent price strength (20%), distinct signal agreement (20%), recent completed outcomes (15%), remaining sector room (10%) and liquidity (10%). Weekly overlap counts once. The historical component shrinks toward neutral with fewer observations.
- D adds a second group to B. On sessions two and three, a missed name must have closed between 97% and 101% of the original open and at least matched SPY that day. A fresh limit also caps the price at 101% of the original open.
- E adds two-session trades to B. It selects liquid laggards in sectors beating SPY over ten sessions with positive returns and a one-day rebound relative to their sector. It excludes original picks. At most two names per sector enter the shortlist.
- F combines all three groups with C's scoring. The limit for extra holdings is $0, $2,250 or $4,500 depending on how many conditions pass. SPY must be above its 20-day mean and ten-day volatility no higher than 1.25 times trailing 60-day volatility. Existing positions stay open when the limit falls. Groups split available room equally, then allocate within group.

Use only completed prior closes for ranking and the four preceding completed weeks for the adaptive choice. Opening limits require the raw 09:30 IEX bar. A completed minute close plus 8 basis points proxies the ask inside the 1% band. The next eligible minute open plus 8 basis points must satisfy the limit before the cutoff. The price ratio to the IEX open is applied to the adjusted daily opening price. Sales deduct 8 basis points and all fills incur $0.01 per side. Weekly group exits can occur at the next open after a break. Insider limits have 15 minutes. A replacement uses a close sale and waits for the next session. Orders from the same shared pool are processed by simulated fill minute with plan priority on ties. Supplemental sizing protects planned shared names regardless of future fills.

These are simplified fills. IEX prints cannot establish the bid, ask, queue, actual fractional execution or whether orders would be pending. Cash is modeled at cost with fixed nominal caps. The replay uses historical membership, archived sector snapshots, historical trades from 006 for legacy paths and close proxies for scheduled exits. It cannot reproduce live polling, settlement holds, the worker's frozen constituent list, all partial fills or broker asset checks. No untouched sample remains. A future test should classify actual misses by cause, replay only actionable cases and freeze the rules before collecting new dates.

## Reproduction

Run from the root with cycle 001 daily prices, membership and dependencies, 003 and 004 weekly records, 006 SIP tapes and orders, 009 sector files and 011 dated filings in their local research folders. The input loaders verify the historical file hashes. The local IEX cache has 374 dates and 5,733 symbol sessions. The optional `--fetch` command fills missing files from Alpaca historical market data only. The default score run is offline.

```powershell
.\.venv\Scripts\python.exe -B scripts/experiments/allocation_014.py --fetch
.\.venv\Scripts\python.exe -B scripts/experiments/allocation_014.py
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p test_allocation_014.py
```

Local evidence in `var/experiments/ql-cycle-014/` includes daily balances, trades, summary and screen CSVs and a SHA-256 manifest. The opening-history digest is `5c942c1f805c606dc676e7c9c02d56b48495e31644aa81c82380317c174a0823`. The summary digest is `ffb38d69e99daf47612e4b6525ca6a9d5d9be1cd610219974b85aa99ae17e338`. Historical data, account information and credentials stay local.
