# Recurring intraday pullback simulation

## May results

**The original rule stayed in cash. The revised rule found trades every session and lost money at every position size.** The same 86 signals filled at each size. Stop and target prices were recalculated separately for each fill.

| Amount per entry | Trades | Net wins / losses | Total modeled costs | P/L after costs | Net with double slippage |
| --- | ---: | ---: | ---: | ---: | ---: |
| $500 | 86 | 18 / 68 | $21.38 | −$17.28 | −$34.48 |
| $1,500 | 86 | 19 / 67 | $60.73 | −$51.70 | −$103.29 |
| $5,000 | 86 | 19 / 67 | $198.42 | −$168.33 | −$340.30 |

At $1,500 the simulation earned **$9.03 gross**, measured between entry and exit quote midpoints. Crossing the spread cost **$7.42**, modeled adverse slippage cost **$51.59**, and fixed fees cost **$1.72**. The average gross gain was about $0.10 per trade against $0.71 of costs. Removing the assumed slippage from these same fills still leaves about an $0.11 loss. Changing the slippage used for entries, sizing or stop triggers would require a separate replay.

**Trade frequency.** Of 89 May setups, 86 filled and three expired outside the spread limit. All 20 trading days had activity. The average was 4.3 trades per day across all three symbols, with a range of 1–7. New York entry times ranged from 10:00:20 to 15:25:40. There were 32 entries before noon, 28 between noon and 14:00, and 26 from 14:00 onward. The median holding time was five minutes.

**What happened after entry.** All 19 winners exited at the five-minute deadline and averaged +$0.96 net. Ten losers hit the trailing stop and 57 lost money at the deadline. Losing trades averaged −$1.04. Of the 67 losers, 33 had a favorable midpoint move too small to pay for execution. No trade reached the profit target. The spread filter screened for cheaper entries, but the subsequent price moves provided too little gross profit for the amount of trading.

**Effect of size.** Round-trip costs per $1,000 traded fell from about $0.50 at the $500 size to $0.46 at $5,000. The modeled fixed fee spread over a larger position saves little against spread and slippage on every share. The dollar loss grew nearly tenfold, and return on the simulated sleeve was negative at every size. These replays assume the same displayed quote can accommodate all three sizes. [May daily results](../../var/experiments/intraday-reclaim-2026-05-01_2026-05-31/sip/revised/daily.csv) · [May trade ledger](../../var/experiments/intraday-reclaim-2026-05-01_2026-05-31/sip/revised/ledger.csv)

## June validation on dates unused for the revised rule

The revised rule produced 75 signals in June. With $1,500 per entry, 61 filled and 14 expired outside the one-basis-point spread limit. The rule traded on 20 of 21 sessions, averaging 2.90 trades per scheduled day, with a range of 0–7. Nineteen entries occurred before noon, 22 between noon and 14:00, and 20 from 14:00 onward, New York time. The median holding time was five minutes.

| Amount per entry | Wins / losses | Total modeled costs | P/L after costs | Net with double slippage |
| --- | ---: | ---: | ---: | ---: |
| $500 | 15 / 46 | $15.00 | −$13.17 | −$25.37 |
| $1,500 | 16 / 45 | $42.55 | −$37.07 | −$73.67 |
| $5,000 | 16 / 45 | $138.97 | −$124.02 | −$245.99 |

At $1,500 the trades earned $5.47 gross. Their spread cost was $4.73, modeled slippage $36.59 and fees $1.22. Figures are rounded independently. Forty-eight trades exited at the deadline and 13 at the trailing stop. No trade reached the target. Fifteen losing trades had a favorable midpoint move too small to cover costs. The post-cost loss persisted on new dates. Both monthly ledgers reproduced byte-for-byte offline and every net fill reconciled to its recorded bid, ask, quantity, slippage and fee. [June trade ledger](../../var/experiments/intraday-reclaim-2026-06-01_2026-06-30/sip/revised/ledger.csv)

## What separated the previous winners and losers

The February–April 2026 consolidated-quote ledger covers AAPL, AMZN and SPY. Each row below describes the completed round trips of one rule with about $1,500 per entry. Gross P/L uses the change in the quote midpoint. Costs are the difference between that midpoint P/L and the simulated net result. A basis point is 0.01%.

| Prior signal and result | Trades | Mean gross | Mean cost | Mean net | Median entry spread | Median hold |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Opening EMA winners | 33 | +$2.94 | $0.82 | +$2.12 | 1.46 bp | 300 s |
| Opening EMA losers | 58 | −$1.57 | $0.86 | −$2.43 | 1.81 bp | 60 s |
| Breakout winners | 8 | +$2.57 | $0.76 | +$1.82 | 0.22 bp | 300 s |
| Breakout losers | 24 | −$1.65 | $0.85 | −$2.50 | 1.61 bp | 70 s |

Twenty of the 24 breakout losers hit the trailing stop. Six of the eight winners exited at the five-minute deadline, and two hit the target. Only one breakout loser and five EMA losers had a positive midpoint move that costs erased. Most losses began with an adverse move. The breakout signal candle had already risen a median 16.91 basis points for losing trades and 10.82 for winners. Size of the preceding move and the displayed spread were observable at entry. The eventual holding time and exit reason were knowable only afterward. Eight breakout winners provide limited evidence about predictive power. [Previous study](FAST_ENTRY_HOLDOUT.md)

## Rules and costs

The simulation scans every completed five-minute regular-session bar on all three instruments. It looks for three rising closes, a red pullback closing below the third close, then a green recovery of at most 0.15%. The recovery must hold the pullback low and close above the midpoint of the pullback's candle body. All five bars must be consecutive in one session. Entries stop 30 minutes before the scheduled close, including on early closes. A later qualifying bar can produce another trade in the same ticker after the prior position exits.

The original rule also required the third candle's high to stand at least 0.25% above the recovery close. May had 4,680 five-minute bars and 4,020 eligible five-bar checks. Of those, 89 passed all other bar conditions and zero had the required headroom. All three sizes therefore had zero trades, zero costs and $0 net. The headroom condition also eliminated all 300 otherwise qualifying setups in the January–April design period. The revised rule removes that one condition. Its May results are exploratory. June was reserved before the first revised quote replay.

Signals use historical raw IEX bars. The revised execution replay uses historical consolidated bids and asks, sampled every 20 seconds. It checks for a fresh post-signal quote for up to one minute, accepts a spread of at most one basis point of midpoint, and applies the existing entry-cost filter. It buys at ask plus two basis points, sells at bid less two basis points, and models one cent per fill. The net target and trailing loss allowance are 0.20% and 0.15% of the actual filled notional. Five minutes after entry, the simulation exits at the next eligible observation. These thresholds trigger a sale and cannot guarantee its price.

Each sizing experiment has its own entry and exit calculations and uses 20% of a simulated sleeve per order. Thus $500, $1,500 and $5,000 correspond to $2,500, $7,500 and $25,000 sleeves. The three-symbol limit permits at most 60% of a sleeve to be invested at once. The sizes are alternative simulations of the same market, with sufficient liquidity assumed for each fill. Spread and percentage slippage scale with size. The modeled two-cent round-trip fee stays fixed. The extra-slippage scenario adds another two basis points per side to the same fills. The simulation uses its own cost assumptions. Actual paper fill accounting and live regulatory charges follow different rules. [Alpaca paper trading](https://docs.alpaca.markets/us/docs/paper-trading) · [Alpaca regulatory fees](https://alpaca.markets/support/regulatory-fees)

## Reproducing the study

```powershell
.\.venv\Scripts\python.exe -B scripts/replays/replay_intraday_reclaim.py --original --month 2026-05
.\.venv\Scripts\python.exe -B scripts/replays/replay_intraday_reclaim.py --month 2026-05 2026-06
```

The commands use local caches. Add `--download` to fetch missing read-only historical data. The output contains a ledger of all signals at each size, including skipped entries, a daily file including zero-trade days, and totals by size.

The same simulator supports `--session YYYY-MM-DD` for a completed session and `--follow-from YYYY-MM-DD` for recurring observation. Follow mode checks once a minute and updates the ledger through the latest completed five-minute interval available after a 16-minute market-data delay. While the process runs it advances across sessions, skips exchange holidays and honors early closes. With the same start date on restart it catches up from a local checkpoint and reuses cached quotes to rebuild open simulated positions. Its files live under `var/experiments/intraday-reclaim-shadow`. This research path has no order-submission step.
