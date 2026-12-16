# Fast trades on Alpaca quotes

**The confirmed breakout lost money after costs on both feeds during the 62 held-out sessions.** Using consolidated quotes, it won 8 of 32 trades and lost $45.43 on a $7,500 sleeve. The opening EMA won 33 of 91 trades and lost $70.97. The breakout lost $1.42 per completed trade and the EMA lost $0.78. Neither produced a positive three-month total. The breakout is available in the research replay only.

## Consolidated-quote follow-up

The unusually wide IEX quotes described below prompted a second replay using historical consolidated quotes (SIP). The entry decisions used the original IEX bars for AAPL, AMZN and SPY. Every signal was evaluated again with the same rules and size limits, including the ones the IEX cost filter had skipped. The feeds cover the same dates and must be interpreted as two simulations of the same opportunity set.

| Holdout month | EMA wins / trades | EMA net | Breakout wins / trades | Breakout net |
| --- | ---: | ---: | ---: | ---: |
| February | 9 / 27 | −$33.13 | 5 / 11 | −$5.00 |
| March | 15 / 29 | +$8.31 | 1 / 10 | −$21.11 |
| April | 9 / 35 | −$46.15 | 2 / 11 | −$19.32 |
| **Total** | **33 / 91** | **−$70.97** | **8 / 32** | **−$45.43** |

| Consolidated-quote holdout metric | Opening EMA | Confirmed breakout |
| --- | ---: | ---: |
| Entry signals / skipped by cost filter | 94 / 3 | 32 / 0 |
| Target / trailing stop / time exit | 15 / 46 / 30 | 2 / 20 / 10 |
| Median holding time | 120 seconds | 150 seconds |
| Gross midpoint-to-midpoint P/L | +$6.37 | −$19.04 |
| Spread cost | $20.93 | $6.55 |
| Slippage at two basis points per side | $54.59 | $19.19 |
| Fixed fees | $1.82 | $0.64 |
| Net with four basis points per side on the same trades | −$125.55 | −$64.62 |
| Largest drawdown on session-closing equity | $70.97 | $45.43 |

The breakout finished $25.54 ahead of the EMA across the holdout. Its daily net was higher on 26 sessions, lower on 22 and tied on 14. All three instruments contributed losses to the breakout total. Its median holding time was two and a half minutes, and the average underlying price movement on those trades was already unfavorable before costs. On the April 14 AAPL breakout, the consolidated replay reached the profit target for a $3.00 win. The original IEX replay recorded an $84.55 loss on that signal.

## Results on the original IEX feed

Both rules lost money after costs in each of the three holdout months. The confirmed breakout took 39 fewer trades and lost $96.72 less in total. Its average trade lost $9.76, compared with $5.46 for the EMA. Across the 62 paired sessions the breakout finished ahead of the EMA on 25 days, behind on 20 and tied on 17. Cash earned $0 under the simulation.

| Month | EMA trades | EMA wins | EMA net | Breakout trades | Breakout wins | Breakout net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| January reference | 34 | 7 | −$94.74 | 9 | 2 | −$19.39 |
| February holdout | 16 | 5 | −$75.82 | 8 | 3 | −$43.62 |
| March holdout | 22 | 8 | −$54.79 | 9 | 1 | −$116.64 |
| April holdout | 28 | 8 | −$229.70 | 10 | 1 | −$103.33 |
| **February–April** | **66** | **21** | **−$360.31** | **27** | **5** | **−$263.59** |

| February–April, 186 ticker-sessions per rule | Opening EMA | Confirmed breakout |
| --- | ---: | ---: |
| No entry signal | 92 | 154 |
| Signals skipped by cost filter | 28 | 5 |
| Signals skipped for missing fresh entry quote | 0 | 0 |
| Winning / losing fills | 21 / 45 | 5 / 22 |
| Target / trailing stop / time exit | 10 / 39 / 17 | 0 / 20 / 7 |
| Median holding time | 100 seconds | 60 seconds |
| Gross midpoint-to-midpoint P/L | −$96.87 | −$101.94 |
| Spread cost | $222.59 | $144.97 |
| Additional slippage | $39.53 | $16.15 |
| Fixed fees | $1.32 | $0.54 |
| Net, two basis points per side | −$360.31 | −$263.59 |
| Net, four basis points per side on the same trades | −$399.84 | −$279.74 |
| Largest drawdown on session-closing equity | $360.31 | $263.59 |

Individual components are rounded independently. AAPL accounted for $197.68 of the breakout loss, AMZN for $60.83 and SPY for $5.08. The breakout's five winners averaged $1.21 and its 22 losers averaged $12.26. No breakout reached its net profit target. A trailing stop or a time exit can still realize a gain.

### Why the largest simulated loss exceeded the stop allowance

On April 14 the breakout bought AAPL using an IEX ask of $260.83 at 09:40:20 New York time. Sixty seconds later IEX showed a $246.23 bid and a $260.95 ask. The worker-style simulation sold against that bid and recorded an $84.55 loss on a position with a $2.25 initial loss allowance. At the same instant the consolidated market showed $260.91 bid and $260.95 ask. The EMA also stopped on a $246.23 IEX bid that morning while the consolidated bid was $260.70. A worker polling one venue can therefore see a stop trigger and execution price very different from the wider market. These are simulated transactions. [Timestamped quote comparison](../../var/experiments/fast-entry-2026-jan-apr/apr14-venue-check.json)

## Protocol fixed before retrieving the study data

- Universe: AAPL, AMZN and SPY. Use every scheduled XNYS session in January–April 2026. January is a reference period. February–April is the primary historical holdout. The original design used September–November 2026. These earlier dates provide unseen historical observations, not a prospective live test.
- Baseline: existing fast strategy, first five-minute close above the 12-period EMA at 09:35 New York time. Use preceding regular-session bars for warmup.
- Candidate: first bar closes above its open. The second bar's low is at least halfway between the first bar's high and low, and its close is strictly above the first high. Decide at 09:40. No EMA requirement. This tests whether buyers sustain the first move for another five minutes. One candidate and no parameter search.
- Use Alpaca Basic IEX raw five-minute regular-session bars and timestamped IEX best bids and asks. Replay the existing 20-second polling cadence from decision time, with its one-minute entry window and fresh-quote checks. Each trade has a $1,500 maximum notional, $75 risk cap, 0.20% net target, 0.15% trailing loss allowance and five-minute deadline. Entry friction may use up to half the loss allowance. Model fills at ask plus two basis points and bid less two basis points, plus $0.01 per fill. Each strategy has its own $7,500 sleeve, with no compounding and at most three simultaneous positions.
- Score every ticker-session, including skipped entries and no-signal days. Report net dollars and wins after costs, skipped orders, drawdown on session-closing equity, monthly returns in dollars, and differences paired by trading day. Stress the same fills with two extra basis points of slippage per side. Compare with cash at $0. Positive holdout P/L and higher P/L than the baseline are distinct claims. Run as a historical simulation and publish the result either way.

## Reproduce the replay

Run from the project root. The first command fills the local cache using the configured Alpaca Basic market-data credentials and read-only calendar. The second command regenerates the ledger and summaries entirely from disk.

```powershell
.\.venv\Scripts\python.exe -B scripts/replays/fast_entry_holdout.py --download
.\.venv\Scripts\python.exe -B scripts/replays/fast_entry_holdout.py
```

For the follow-up comparison, add `--quote-feed sip` to both commands. It scores February–April only, reuses the same IEX signal bars and writes to the separate `sip-holdout` subdirectory. All entry filters, fill timing, stops and time exits are reevaluated against the consolidated quotes. This check was added after observing the April 14 IEX quotes. It measures sensitivity to the execution feed on the same holdout dates.

The ledger contains one row for each rule, symbol and session, including opportunities skipped before entry. Each filled row records its entry and exit times in UTC, bid and ask, quantity, holding seconds and costs. The daily file pairs the rules on the same dates and credits cash with zero. All calculations use unrounded P/L until display. Outputs are in [the experiment directory](../../var/experiments/fast-entry-2026-jan-apr/).

For each poll the replay requested the most recent IEX quote timestamped at or before that poll, within the preceding minute. A quote preceding the entry signal cannot fill a buy. A separate chronological download of the full quote stream matched the sampled bid and ask at all 18 January 2 AAPL observations. IEX covers a single venue, and the fill model assumes enough liquidity at each simulated fill. [Alpaca market data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) · [Alpaca historical quotes](https://docs.alpaca.markets/us/reference/stockquotesingle-1)
