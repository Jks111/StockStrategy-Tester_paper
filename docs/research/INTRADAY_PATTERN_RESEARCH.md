# What won, what lost, and what the bars can tell us

**QuantLab paper research · November 25, 2026**

The original percentage trail had **19 winning trades and 31 losing trades**. The Markdown report showed only their combined result. The simulator recorded every winner. A narrower, volatility-scaled trail cut the size of the losing trades on the original dates, but its apparent profit changed sign under a different ordering of the same candles. Neither result establishes a recurring income stream.

## Following the money

I replayed the three pinned AAPL, AMZN and SPY IEX snapshots on their 29 common complete sessions, October 9–November 18. Each strategy started with a separate $7,500. The base model charged four basis points per side for half-spread plus slippage, and $0.01 per fill. The stress case charged eight basis points per side with the same commission. The audit counts a win only when the completed trade earned money after costs. Win and loss totals already include costs.

For the percentage trail, the 19 wins earned **$225.82** and the 31 losses lost **$364.84**. The average win was $11.89 and the average loss was $11.77. The strategy won 38% of trades. Before costs it had already lost $78.74. Modeled execution costs accounted for the other $60.28. AAPL contributed −$120.60 across 18 trades, AMZN −$4.87 across 17 and SPY −$13.55 across 15. The closed ledger reconciled to the ending equity.

Two trades illustrate the accounting. Times are New York time. The prices shown are raw five-minute bar prices, before the simulator applies the adverse execution adjustment to each fill.

| Date and stock | Bought at the 09:35 open | Raw 15:55 exit | Shares | Net after costs |
| --- | ---: | ---: | ---: | ---: |
| Oct 12 · AAPL | $341.70 | $340.395 | 4.388060 | −$6.94 |
| Oct 19 · AMZN | $256.00 | $262.75 | 5.760860 | +$37.67 |

I checked the entry against the next bar's open on all 50 trades, recalculated net P/L from both fill prices and share quantity, and checked all 41 scheduled exits against the bar closing five minutes before the bell. The other nine exited on a stop. **Zero reached the 5% target.** Among the 41 held to the deadline, the median best observed bar high was only 0.50% above the entry fill and the largest was 2.97%. A strategy can earn a session-close win without touching the profit target. The original opening EMA, on the same dates, won just 17 of 50 and still earned $34.48 because its net losses totaled only $137.25. The [full strategy table](../plans/DAY_TRADING_WORKER_PLAN.md) includes all winners and losers.

## Making risk dynamic

The previous rule already multiplied the actual average fill by 2% for the trailing distance and by 5% for the target. A $240 fill meant $4.80 of room, a $235.20 initial stop and a $252 target. Its limitation was using the same percentages across stocks and sessions.

The new option keeps the same entry and sets the trailing distance to **twice the average true range of the latest 14 completed five-minute bars**. True range includes a gap from the prior close. The initial stop is one distance below the actual fill, and the target is 2.5 distances above it. Once filled, the highest observed bid can raise the stop. The entry distance and raised stop survive a restart. The worker checks fresh bids while running, so gaps and missed observations can change the execution price.

Share count carries the account-size adjustment. With $10 of allowed risk and $0.80 of room per share, the risk limit allows 12.5 shares. Doubling the budget allows 25 shares at the same stop. Doubling the room to $1.60 at the original budget reduces the limit to 6.25 shares. Cash and allocation caps can make the actual order smaller. This describes intended price risk before costs and gaps.

### Same entries, different exits

The volatility multiple was fixed before evaluating the new variant. The target-to-risk ratio matched the old variant to isolate the change in distance. On the 50 original entries the new distance ranged from 0.067% to 1.420% of the fill, with a median of 0.427%. Five trades reached their target. The replay still counted 19 wins, but the losing trades totaled $131.94 and the winners $167.64.

| Scored sessions | Trades per variant | Percentage trail, base net | Volatility trail, base net | Volatility trail, doubled costs | Existing EMA, base net |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sept 10–30 · 15 earlier sessions | 21 | +$1.07 | −$38.02 | −$64.16 | −$37.21 |
| Oct 9–Nov 18 · 29 original sessions | 50 | −$139.02 | +$35.69 | −$27.15 | +$34.48 |
| Nov 19–23 · 3 later sessions | 6 | −$65.08 | −$30.69 | −$37.24 | −$24.67 |

The later run used November 3 onward for warmup and scored only November 19, 20 and 23. September is a separate retrospective comparison. All periods use complete sessions and a selected three-symbol universe. Three later sessions cannot establish repeatability.

**Why the original +$35.69 is fragile.** A candle can rise enough to move the stop and also trade below that raised stop in the same five minutes. If the low happened first, the position can survive. If the high happened first, the position can exit. I replayed both paths while holding the actual simulated entries and quantities fixed. The original percentage trail gave the same −$139.02 both ways. The volatility trail changed exits on **11 of 50** trades, yielding **+$35.69 low-first and −$45.44 high-first**. At doubled costs these scenarios returned −$27.15 and −$109.43. Both paths fit the bars. More detailed executable quote data would distinguish them. A 20-second paper worker can also miss a high seen in a five-minute candle.

## What published patterns suggest testing

**Closing momentum has a specific clock.** Gao, Han, Li and Zhou found that SPY's return from the prior close to the end of the opening half-hour predicted its last half-hour return over 1993–2013. The effect was stronger on higher-volume or higher-volatility days. This is a hypothesis about an index ETF and two specific intervals. A five-minute EMA signal at 09:35 held until 15:55 changes both the instrument exposure when applied to stocks and the holding horizon. I tested a closer approximation below. [Gao and coauthors, *Market intraday momentum*](https://www.sciencedirect.com/science/article/abs/pii/S0304405X18301351)

**A reversal can be a spread artifact.** Heston, Korajczyk and Sadka found short-horizon reversals associated with temporary liquidity imbalances and bid–ask bounce. They also documented continuation in the same half-hour slot across different days. These results suggest two distinct tests. For a failed breakdown, require that a recovery can pay the round-trip spread. For recurring scheduled flow, compare each stock's return with its own prior returns at that clock time and with other stocks in the same interval. Our failed-breakdown rule produced −$2.82 gross on the original sample, then spent $54.71 in modeled costs. That distinction matters even before identifying a cause. [Heston, Korajczyk and Sadka, *Intraday Patterns in the Cross-section of Stock Returns*](https://www.bauer.uh.edu/departments/finance/documents/Heston_Korajczyk_Sadka_paper_UH.pdf)

**Volume is an ambiguous clue.** Llorente, Michaely, Saar and Wang modeled reversals after risk-sharing trades and continuation after information-driven trades, and examined daily equity data. Cont, Kukanov and Stoikov studied order-book events in 50 US stocks and found short-term price changes were more closely related to supply–demand imbalance at the best quotes than to raw trade volume. A large five-minute IEX volume bar can be consistent with either buying that continues or a temporary imbalance that reverses. Identifying an institution, manipulation, or an executable lead would require evidence beyond these bars. A discriminating future comparison would match breakouts by stock, time and volatility, then compare those with persistent bid-side replenishment against those without it using timestamped quote sizes. [Llorente and coauthors, *Dynamic Volume–Return Relation of Individual Stocks*](https://web.mit.edu/~wangj/www/pap/LlorenteMichaelySaarWang02.pdf) · [Cont, Kukanov and Stoikov, *The Price Impact of Order Book Events*](https://arxiv.org/abs/1011.6402)

**Normalize by the trading clock.** Andersen and Bollerslev documented systematic intraday variation in volatility. A six-bar comparison near the open can mix two different conditions simply because the clock moved. Our opening ATR mixes the opening bar with bars from the previous afternoon. It is available at decision time, but may understate the volatility of the next half-hour. A distinct research candidate would scale risk using the median range for that same clock interval over prior sessions, then compare it with ATR on identical entries. I left that candidate unscored to preserve a fresh hypothesis. [Andersen and Bollerslev, *Intraday periodicity and volatility persistence in financial markets*](https://public.econ.duke.edu/~boller/Published_Papers/joef_97.pdf)

**A detectable shape still needs an executable test.** Lo, Mamaysky and Wang applied automatic chart-pattern recognition to US stock data and found that some patterns provided incremental information about return distributions. Our compression breakout produced 16 target exits but only 13 net winners. A threshold can trigger on a move too small to cover costs. Sullivan, Timmermann and White show how testing a family of technical rules changes the inference one can draw from the best performer. These are reasons to keep the losers, the unconditional benchmark and the cost stress in the report. [Lo, Mamaysky and Wang, *Foundations of Technical Analysis*](https://www.nber.org/papers/w7613) · [Sullivan, Timmermann and White, *Data-Snooping, Technical Trading Rule Performance, and the Bootstrap*](https://onlinelibrary.wiley.com/doi/10.1111/0022-1082.00163)

## Testing morning-to-close SPY momentum

Using only complete sessions, I compared SPY's prior regular-session final bar close with the current 10:00 close. On a positive reading the experiment bought $1,500 of SPY at the open of the last half-hour and sold five minutes before the bell. That exit respects the worker's session policy and omits the closing auction. The comparison bought every eligible day at the same time and price. Both paid the same modeled costs, and the filtered portfolio stayed in cash on skipped days. This is a long-only adaptation using IEX prices. The original study used a longer history and a different closing interval.

| Period | Eligible days | Positive-morning trades | Wins / losses | Filtered gross | Filtered net | Every-day net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Earlier | 14 | 7 | 2 / 5 | +$3.42 | −$5.11 | −$16.53 |
| Original | 28 | 15 | 2 / 13 | −$11.46 | −$29.75 | −$30.08 |
| Later | 3 | 3 | 1 / 2 | −$8.83 | −$12.48 | −$12.48 |

In the original window the filtered rule earned −$1.06 per eligible day against −$1.07 buying every day. It lost almost as much money while trading only 15 of 28 days. Buying the 13 nonpositive mornings earned +$15.53 gross but −$0.33 after costs. The positive-morning rule stayed in the research script. Choosing the opposite sign after seeing these numbers would require a new test on untouched dates.

## Fast dollar exits on historical quotes · November 26 update

This experiment asks whether the opening EMA signal can earn a small dollar gain within five minutes. It uses the actual filled position value to set the dollar amounts. On a $1,500 fill the estimated net profit target is $3.00 and the initial loss allowance is $2.25. A $500 fill produces a $1.00 target and a $0.75 allowance. The stop rises with gains observed at the bid. The overlap with the earlier experiment is the entry signal, so differences in exits can be tested on the same stocks and dates.

I replayed the six eligible opening signals across AAPL, AMZN and SPY on November 19, 20 and 23. November 24 and 25 produced zero opening signals across the three stocks. I used free historical IEX and consolidated SIP quotes, one feed at a time, and sampled them at 20-second intervals. Both comparison arms waited for a fresh quote after the signal. The cost filter could skip a wide spread or enter later within the one-minute window. It required the estimated round-trip spread, slippage and fees to fit within half the initial loss allowance.

| Quote feed and rule | Trades / eligible signals | Net wins | Holding time | Net after modeled costs |
| --- | ---: | ---: | ---: | ---: |
| Fast exits · IEX · unfiltered | 6 / 6 | 0 | 20–120 s | −$21.70 |
| Fast exits · IEX · cost filter | 3 / 6 | 0 | 20–120 s | −$8.96 |
| Fast exits · SIP · unfiltered | 6 / 6 | 0 | 20–120 s | −$17.57 |
| Fast exits · SIP · cost filter | 6 / 6 | 0 | 20–120 s | −$19.12 |

The IEX filter skipped three trades. The SIP filter admitted all six eventually, and delayed entries changed some fills. Every executed fast trade hit its trailing stop. On the filtered IEX replay, the largest loss was $3.82 on a $2.25 initial allowance. The bid moved between checks and the simulated market sale incurred costs. The two runs cover the same six opportunities and should not be pooled as independent evidence. The sample supports the short holding time and shows no profit.

For the existing volatility-scaled trail, the separate 10%-of-trail spread filter cut IEX entries from six to four on the same dates. Net results moved from −$78.13 to −$51.80, with one winning trade in each arm. These totals sum cent-rounded trade P/L. Entry signals used IEX bars throughout. The SIP run isolates the effect of observing consolidated quotes. All fills use displayed prices with two basis points of additional adverse slippage per side and $0.02 round-trip fees. Actual market depth, routing and fills can differ.

The quote replay uses the existing Alpaca market-data key. Alpaca documents free live IEX and historical SIP queries with an end time at least 15 minutes in the past. We confirmed access to both historical feeds on the configured key. [Market-data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) · [Historical quotes API](https://docs.alpaca.markets/us/reference/stockquotesingle-1)

To reproduce the fast-exit table from cached quotes, run `scripts/replays/replay_day_quotes.py --strategy fast --source iex` and repeat with `--source sip`. Add `--download` to fill missing caches. See the [paper-worker guide](../PAPER_WORKER_GUIDE.md) for full commands.

## Reproduction

From the repository root, the following commands read pinned market files. The trade ledger includes timestamps, quantities, both fills, exit reason, gross P/L, costs and net P/L. The risk budget and strategy calculations use unrounded amounts.

```powershell
.\.venv\Scripts\python.exe scripts/replays/replay_day_patterns.py
.\.venv\Scripts\python.exe scripts/replays/replay_day_patterns.py --trades
.\.venv\Scripts\python.exe scripts/replays/replay_day_patterns.py --paths
.\.venv\Scripts\python.exe scripts/replays/replay_day_patterns.py --late-spy
```

Add `--period earlier` or `--period later` to any command for the disjoint comparison windows. None of these commands contacts Alpaca or starts the worker.
