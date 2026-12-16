# Day trading in the QuantLab worker

## Implemented on dev, updated November 25, 2026

The Worker dashboard has six optional long-only strategies for AAPL, AMZN and SPY. The first three use seven consecutive regular-session five-minute bars. The last three reuse the opening EMA signal with different exits. The fast dollar variant uses timestamped quotes for testing. The November 25 audit covers individual wins and losses, volatility-based sizing, ambiguous price paths and published stock-pattern research. [Read the trade audit and research](../research/INTRADAY_PATTERN_RESEARCH.md)

| Strategy | Buy signal | Stop and target |
| --- | --- | --- |
| Failed breakdown | A green candle undercuts the low of the previous six bars and closes back above it, on at least 1.5× their median volume. This tests whether a brief burst of selling exhausts itself. | Stop at the undercut low and target the prior six-bar high. |
| Quiet pullback | Price rises into a six-bar-window peak, pulls back on below-median volume and then closes above the pullback bar's high on a green candle. This tests whether buying resumes after a quiet pause. | Stop at the lower of the pullback and rebound lows. Target 1.5 times the signal-close-to-stop distance above the signal close. |
| Compression breakout | The last three bars before the signal span at most 60% of the preceding three-bar range. A green candle closes above the tight range on at least 1.5× the previous six bars' median volume. | Stop at the tight range's low. Target one tight-range width above the signal close. |
| Opening EMA with trailing stop | The first completed five-minute candle closes above EMA(12), warmed with prior regular sessions. | Initial stop 2% below the actual average fill and fixed target 5% above it. Raise the stop from each new observed bid high by keeping the original dollar distance. |
| Opening EMA with volatility-scaled trail | Same opening EMA signal, with 14 completed true ranges available. | Set the distance to twice the five-minute average true range at signal time. Place the initial thresholds one distance below and 2.5 distances above the actual fill. Save the distance and ratchet on observed bids. |
| Opening EMA with fast dollar exits | Opening EMA signal, fresh post-signal quote, estimated round-trip costs at most half the loss allowance. | Each $1,000 filled sets a $2 estimated net target and a $1.50 initial loss allowance. Ratchet on gains and request an exit after five minutes. |

For a $100 fill, the worker starts at a $98 stop and a $105 target. A $102 bid raises the stop to $100. At $101 the stop stays at $100. Touching the stop or target triggers a market sell for the remaining owned shares. The worker saves the raised stop by entry order ID in SQLite, and resumes an already triggered partial sale after restart. Quotes between polls or while the worker is offline are unobserved. Execution can differ from a trigger price.

The failed-breakdown hypothesis is inspired by research on clustered stop orders in currency markets. Testing a recovery in US equities is a separate experiment. [New York Fed research on stop-loss orders](https://www.newyorkfed.org/research/staff_reports/sr150.html)

**Execution.** Each selected strategy shares the deployable capital equally with the five existing strategies. Entries require a fresh quote inside the stop and target and a signal bar completed within the last minute. The last 30 minutes are reserved for exits and canceling pending day entries. Starting five minutes before the exchange close, a reconciled position can exit without waiting for market data. The worker recovers recorded levels and owned quantities after a restart, even when a strategy is deselected. An unresolved submission or conflicting order on the same ticker can delay an exit. Only confirmed fills reduce exposure.

**Replay.** Cached Alpaca IEX snapshots for AAPL (`dcc0b4592c72fd1b`), AMZN (`23ec097371ceeff3`) and SPY (`a0d34cd22bafd7ff`) contained 29 common complete sessions from October 9 through November 18, 2026. November 19 was incomplete. Each strategy ran independently with $7,500 starting capital, a 20% entry cap, 1% risk cap and $0.01 commission per fill. At base cost, the simulator applied half a four-basis-point spread plus two basis points of slippage per side. The stress case doubled spread and slippage. Simulated entries used the next bar's open. A stop took precedence when a candle touched both exit levels.

| Strategy | Net wins / losses at base cost | Sum of net wins | Sum of net losses | Base net | Net at double spread and slippage |
| --- | ---: | ---: | ---: | ---: | ---: |
| Failed breakdown | 13 / 32 | $32.71 | −$90.24 | −$57.53 | −$102.60 |
| Quiet pullback | 9 / 24 | $29.23 | −$122.14 | −$92.91 | −$127.35 |
| Compression breakout | 13 / 15 | $15.90 | −$57.19 | −$41.29 | −$56.37 |
| Opening EMA with percentage trail | 19 / 31 | $225.82 | −$364.84 | −$139.02 | −$196.52 |
| Opening EMA with volatility-scaled trail | 19 / 31 | $167.64 | −$131.94 | +$35.69 | −$27.15 |
| Existing opening EMA | 17 / 33 | $171.73 | −$137.25 | +$34.48 | −$33.75 |

All six replays finished flat. Totals use unrounded fills. The fixed $7,500 comparison size is shared by all replays. Actual worker sizing depends on the reserve and number of enabled strategies. An opening gap can trigger an immediate exit. The order in which a five-minute bar reached its extremes is unknown. With the high first in every bar, the volatility-scaled variant returned −$45.44 at base costs. Rerun with `.\.venv\Scripts\python.exe scripts/replays/replay_day_patterns.py` and add `--trades` for the ledger or `--paths` for the intrabar sensitivity check.

## Earlier opening-range proposal

The outline below records the initial inspection and an alternative opening-range design. The opening-range strategy remains a research option. The implemented worker experiments and their tested rules are described above.

## Existing behavior

| Component | Behavior relevant to day trading |
| --- | --- |
| `src/quantlab/paper_worker.py` | Observes completed five-minute bars for a versioned opening-EMA watchlist. It can backfill decisions after a restart. It has no execution ledger. |
| `src/quantlab/paper_basket.py` | Executes the opening EMA alongside four other strategies on AAPL, AMZN and SPY. It checks every 20 seconds, records intent before submission, reads confirmed fills by client order ID, and reconciles strategy-owned quantities with broker positions. |
| `src/quantlab/strategies/opening_ema.py` | The long signal requires the first five-minute close above EMA(12). The basket watches for EMA loss, applies an ATR-based trailing stop and starts a session exit five minutes before the scheduled close. |
| `src/quantlab/strategies/opening_range.py` | The research signal derives a high and low from the first three five-minute bars. A later close above the high yields a long signal with absolute stop and target prices. The research engine enforces one entry per symbol per session. |
| Worker dashboard and journal | Already show per-pair decisions, order evidence, confirmed fills and per-strategy performance. The budget preview, strategy list and check count assume five strategies and three tickers. |

## Rules proposed for the first simulation

- **Entry.** Start with the basket's three symbols. Require all three opening bars, then evaluate the latest completed five-minute bar in the current regular session. Enter on a close strictly above the opening high. The first possible decision is 09:50 New York time. Allow one entry attempt per strategy and symbol per session. Skip a stale signal, an invalid or stale quote, or an ask already at or beyond the target or at or below the stop.
- **Last entry.** Use the earlier of 15:00 New York time (the research rule) and one hour before the scheduled close. Evaluate the cutoff at submission as well as at bar close. The one-hour buffer on shortened sessions is a proposed rule.
- **Price exits.** Preserve the signal's absolute stop below the opening low by 0.25 ATR and target above the opening high by twice the opening range. Evaluate both against the fresh bid. Size risk from the intended entry ask to the actual stop. The signal's generic ATR distance omits the distance across the opening range.
- **Time exit.** Start closing the strategy's remaining shares five minutes before the scheduled XNYS close. That means 15:55 for a 16:00 close and 12:55 for a 13:00 close, in New York time. The deadline triggers an exit attempt. Only confirmed fills establish that the strategy is flat.
- **Allocation.** For the mock six-strategy scenario, split deployable capital equally across the six enabled strategies. Keep the existing equity cap, cash reserve, 20% per-entry sleeve cap and 1% sleeve risk cap. With the default 40% reserve on $100,000 equity, this gives $10,000 per strategy and at most $2,000 per entry. The five-strategy configuration gives $12,000 and $2,400 respectively. Confirm allocation before any paper activation.

## Integration in the basket

1. **Select strategies at start.** Add an off-by-default opening-range option. Use the enabled set for entries and budgets. Use the ledger for all owned shares and outstanding intents, including strategies subsequently disabled for new entries. Build the dashboard labels, budget preview, performance rows and pair count from those sets.
2. **Pass the complete signal through execution.** Select bars from the strategy definition and pass the completed bar's end as `Context.decision_time`. The current basket only treats opening EMA as intraday and consumes only the signal's reason and stop distance. Persist the decision bar, range, absolute stop and target, entry session, versioned rules and exit deadline alongside the existing entry intent, in one transaction. Existing ledger rows must retain their original exit behavior.
3. **Reserve close-window capacity for exits.** The current cycle returns early on any unsettled local or broker order. During the close window, reconcile pending orders and quantities before the exit pass. A pending order on another ticker should not suppress a reconciled exit. Keep new entries behind the existing cash and order checks. Defer an ambiguous same-symbol action, record the blocking order, and keep checking. Give exits priority over opposing near-close entries on that symbol.
4. **Handle partial fills and cancellation races.** At the deadline, cancel any outstanding entry owned by the day strategy. Re-read its final status and cumulative filled quantity, including a fill that races cancellation. Reuse a working exit. Once it is terminal, reconcile again and submit only the unsold strategy quantity if the session is open. Give each confirmed retry a distinct, durable client order ID. The current same-day sell ID can suppress retries after a canceled partial exit. Keep other strategies' and manually placed orders under their existing ownership.
5. **Recover from interruption.** On an explicitly started worker, look up each outstanding intent by its existing client order ID before allowing new entries. A timeout or inconclusive lookup needs a visible unresolved state and another check. Distinguish a verified unsent intent from an accepted order whose response was lost. Expire stale entry signals. Restore thresholds from the entry record, reconcile any external fills, and give an overdue exit priority in the next eligible regular session. If the session ends with exposure, show the remaining shares and reason until fills resolve it.
6. **Make decisions inspectable.** Use the existing journal, pair status and order details to show signal time, thresholds, close deadline, requested and filled shares, remaining exposure and any blocker. Report a submitted exit as pending until confirmed. Make scheduled liquidation independent of fresh strategy-history downloads, and surface any quote, calendar or broker condition that prevents submission.

## Mock acceptance cases

| Scenario | Observable result |
| --- | --- |
| Default basket or disabled strategy with prior holdings | Five-strategy sizing stays intact by default. An owned lot remains visible and its exit remains managed. |
| Missing opening bar, stale breakout, gap past target or repeated poll | No invalid or duplicate buy. Decision log explains the result. |
| Regular and shortened sessions | Exit starts five minutes before each fixture's actual close. No entry follows the cutoff or gets replayed the next day. |
| Unrelated open order and a shared ticker with overnight ownership | A reconciled day exit can proceed on an unaffected ticker. The sell quantity on a shared ticker respects the day strategy's ownership and shares available to sell. |
| Late buy fill during cancellation and canceled partial sell | Confirmed fill deltas determine the remaining exit. Repeated checks never sell the same shares twice. |
| Restart before submission, after acceptance but before acknowledgment, or after partial liquidation | Recover using persisted intent, stable order IDs and broker evidence. Keep ambiguous exposure visible. Suppress duplicate entry or exit submissions. |
| Market closes during an outage | Show the actual residual exposure. On the next authorized run in an open session, reconcile and prioritize the overdue exit. |

The rule choices to confirm first are the entry setup and universe, then the stop, target and session-exit timing. The proposed entry cutoff, attempt limit and allocation above are explicit simulation assumptions.
