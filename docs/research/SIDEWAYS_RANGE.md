# Scanning for sideways stocks

### Intraday version with moving exits

**Intraday sideways range · Moving exits** uses regular-session five-minute bars. Before each signal, it measures the previous hour's high and low. Both half-hours must visit the upper and lower quarters of the same range. Its width must be 0.4–4% of support. A lower-quarter close can trigger a purchase at the following five-minute open if the modeled fill is still within that quarter. New entries are allowed after an exit, including on the same stock that day.

The initial stop sits 10% of the range width below support. The initial profit target sits 80% of the way from support to resistance. Above the entry fill, each new high in five-minute **closing prices** raises the stop by 75% of the incremental gain and the target by 50%. Both prices stay fixed on a pullback. A target moves more slowly than the stock, so a strong advance can still reach it. Updates first apply on the next bar. The simulator checks the existing orders first, handles a gap at the opening price and assumes the stop was hit first when a bar touches both levels after opening between them. Open positions have a scheduled exit five minutes before the regular close.

Clear **Raise stop and profit target on new closing highs** to test fixed exits under the same entry rules. For a shared-account comparison, run `scripts/replays/replay_sideways_month.py DATASET_ID YYYY-MM` using the project Python environment.

Use **Strategies → Sideways range · Buy near support** on the saved daily dataset **Sideways stock scan · 2026-12-03** for a shared portfolio. Stock backtest runs individual ticker simulations. The repeatable scanner accepts a different end date and an optional space-separated ticker list.

```powershell
.\.venv\Scripts\python.exe scripts/replays/scan_sideways.py --end 2026-12-03
```

### What identifies a tradable range?

The supplied Mobius scan divides total true range by the distance between the highest high and lowest low over ten sessions. A high ratio means the price traveled a long distance while covering little ground. The outer sum requires **every one** of ten overlapping readings to exceed 61.8 on the conventional 0–100 scale. Raising it to 70 makes qualification harder. A stock can pass while already near the top of its range. [CHOP formula](https://www.tradingview.com/support/solutions/43000501980-choppiness-index-chop/)

The broader scan asks a different question. Has the stock actually visited both price zones repeatedly, and is there enough room to trade between them? It freezes the high and low of the preceding 20 sessions, requires a 3–15% width relative to the low and at least $10 million average daily dollar volume. Each ten-session half must visit both the upper and lower quarters. Net movement between the first and last close must be at most one quarter of the total close-to-close path. These thresholds are design choices. Lo, Mamaysky and Wang found some systematic stock-chart patterns carried incremental information. Osler found evidence for published support and resistance levels in intraday foreign exchange. Neither study tested these stock entry rules. [Stock pattern research](https://www.nber.org/papers/w7613) · [Support and resistance study](https://www.newyorkfed.org/research/epr/00v06n2/0007osle.html)

After a lower-quarter close, the simulation enters only if the modeled next open fill still lies within that quarter. It targets 80% of the way up the original range and stops 10% of the range width below support. A time exit is queued after ten held bars. Gaps can produce larger losses. Each position can use up to 10% of a shared $10,000 account with ten simultaneous slots. Ties follow the engine's symbol order. Stocks qualify individually. The simulation held at least three positions at 847 of 984 session closes.

### What survived the test?

From January 3, 2023 through December 3, 2026, the broader rule returned 27.37% after modeled costs versus 20.66% for QuantLab's ordinary daily mean reversion. Adding the strict Mobius condition returned −0.95% on 29 trades. The broader rule won 33.5% of its 1,556 trades, averaged $1.76 net per trade and experienced a 12.93% closing-equity drawdown. Its modeled costs totaled $2,795. Doubling the eight-basis-point full spread, four-basis-point slippage per side and one-cent fill fee reduced its cumulative return to 1.05%. Actual fill prices can differ, particularly near the opening auction.

The 151-stock equal-weight buy-and-hold price comparison returned 82.53%, using the first session open, last available close per stock and the same per-fill costs. Its exposure is higher. The comparison excludes dividends and assumes proceeds can be recovered at the last quoted close when a listing ends. The selected watchlist lacks systematic historical membership. An untouched future period and dated universe including delisted names would give a better measure of repeatability.

Breadth distributes issuer-specific losses, but stocks in the same sector can lose support together. Nagel finds short-term reversal returns vary with market liquidity conditions. Dai and coauthors find volatility and turnover affect how quickly reversals develop. These findings motivate examining sector concentration, cost sensitivity and holding time. The studies do not establish an edge for trading a fixed stock range. [Nagel](https://www.nber.org/papers/w17653) · [Dai and coauthors](https://www.nber.org/papers/w30917)
