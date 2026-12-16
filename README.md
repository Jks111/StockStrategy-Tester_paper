# QuantLab — local stock strategy research

[Project map](docs/PROJECT_STRUCTURE.md) · [Experiment log](docs/QUANTLAB_EXPERIMENT_LOG.md) · [Paper worker guide](docs/PAPER_WORKER_GUIDE.md) · [Archive](archive/README.md)

A Python research application with a black chart dashboard and top tabs. It runs locally, stores datasets and experiment history, and compares strategy variants with explicit execution assumptions. It starts with labelled **synthetic data**, so it can be used without keys or money.

The Worker tab offers an explicit **Start automatic paper trading** control for an Alpaca paper account. The [paper portfolio](docs/PAPER_WORKER_GUIDE.md) caps capital at $10,000 with a default $1,000 cash reserve. Four weekly baskets share $7,500. Mean reversion, Insider Pullback and Distress Recovery share $900. Friday overnight has $300. The final $300 covers manual holdings and staged buy and hold. Unused allocations stay in cash. Existing Overnight, $5 Profit Target and Range Leaders positions keep their exit rules with new purchases disabled. Weekly and insider entries use day limit orders during the first 15 minutes. See the [worker guide](docs/PAPER_WORKER_GUIDE.md) for entry conditions and exits. Stop monitoring leaves positions and outstanding orders in the account. Keep one server awake while trading. After restart, start the worker again to reconcile orders and resume monitoring. Confirmed external sales are imported at the broker fill price. An unexplained position mismatch holds that ticker for reconciliation. Review paper account activity before restarting after an error. The CLI observation loop remains signals-only. No live-trading endpoint is available.

## Start on this computer

Double-click **Start QuantLab.cmd**, or run:

```powershell
.\.venv\Scripts\python.exe run.py serve --open
```

Open <http://127.0.0.1:8765>. QuantLab allows one local server per workspace. Launching again while a dashboard tab is open reuses that server. Keep the terminal running while you use the dashboard.

**Closing the last QuantLab tab stops both workers and the server** after a four-second grace period for refreshes. A separate Live Worker tab counts as an open tab. Use **Quit QuantLab** in the header to shut down across all tabs immediately. In-progress work can take longer to finish. Shutting down leaves existing paper positions and submitted orders at Alpaca.

For intentional background operation, start a fresh server with `run.py serve --open --keep-running`. In this mode, use **Quit QuantLab** or Ctrl+C in the terminal to stop it.

The sample data runs without API keys.

## Install on another computer

Python 3.11 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py serve --open
```

Only Windows IANA timezone data is an external runtime dependency. Optional development formatters are pinned in requirements-dev.txt. The server, strategies, analytics, database and frontend have no CDN or framework dependencies. `pip install -e .` is optional if you want the `quantlab` command.

## Use the application

1. **Charts:** choose a dataset, change the date range, hover for prices, select a ticker to enlarge. SPY is a tradable S&P 500 ETF reference, not the actual S&P 500 index series. Sample prices are fabricated.
2. **Strategies:** select a module, symbols, dates and parameters. Set capital, allocation and execution costs. Each new run defaults to **$10,000 of independent virtual capital**; stocks within a run share that portfolio, while sweep variants each receive a fresh balance. Existing experiments and replay sessions retain their original capital. The browser migrates its old default once; subsequent changes remain editable in Settings. Run one test, a JSON parameter sweep (up to **500 variants per batch**, unlimited batches), or three fixed-parameter walk-forward evaluation windows.
3. **Experiments:** queued and completed runs, failures, parameters, dates, metrics and batch identifiers persist in SQLite. Sort by return, Sharpe or drawdown. All variants remain recorded, including unsuccessful ones. The interface shows the most recent 500; the database retains all.
4. **Results:** equity and SPY price reference curves, drawdown, yearly results, trade history, holding time, recovery observations, costs, CAPM beta/realized alpha and assumptions. Export the full JSON manifest or trades CSV.
5. **Insiders:** inspect imported SEC transactions, CSV events or legacy snapshots. Synthetic events use a separate source filter and cannot leak into real-data tests.
6. **Data:** download Alpaca historical bars or import your own CSV. Dataset hashes include bars and provenance. Real prices are never replaced with fabricated fallbacks if a provider fails.
7. **Replay:** start from the selected strategy. Advance one stored session at a time; open positions remain open. It recomputes the revealed prefix deterministically. Read-only account/quote connectors are available below it.
8. **Settings:** browser-local execution defaults and connection status. The browser receives configured/not-configured flags, not secrets.

## Highest Volume Day and strategy review

In **Stock backtest → Strategies**, select **Highest Volume Day · Small-cap breakout**, enter a US stock ticker and choose **SIP**. Each stock batch saves the strict breakout and a comparison without the consolidation filter. In **Strategies**, select its saved dataset to change the profit target or trading costs. Qualifying volume days require dated market-cap data. [Setup, real-data results and the review of all 18 strategies](docs/research/STRATEGY_AUDIT.md)

### 23/5 SIP stock backtests

The **Trading session** selector defaults to **Regular US session**. Select **23/5 SIP · Nasdaq** or **23/5 SIP · NYSE Arca**, then choose Buy and hold or one of the two experimental overnight strategies. Start with one ticker and a short window because venue-specific bars require downloading individual SIP trades.

The replay starts with the December 7, 2026 exchange trade date, which opens Sunday at 9 p.m. New York time. Evening prints beginning at 9 p.m. belong to the following trade date. Nasdaq pauses at 3:55 a.m. until premarket opens at 4 a.m. NYSE Arca trades through 4 a.m. Saved trades include exchange trade dates in the result and CSV. [Nasdaq schedule](https://www.nasdaqtrader.com/TraderNews.aspx?id=ETA2026-72) · [NYSE Arca hours and trade dates](https://www.nyse.com/publicdocs/nyse/markets/nyse-arca/rule-interpretations/2026/Extended_Hours_Trading_%28Arca_Equities%29_%2811.10.2026%29.pdf#page=3)

Five-minute bars use raw prices and eligible prints from the selected exchange. The SIP cutoff is 16 minutes before the request time. Empty intervals remain empty. Entries and exits use a next-bar opening print within 50 basis points of the signal close after modeled costs. Orders expire when the next bar is missing or belongs to a different session segment. The replay does not estimate queue position or available liquidity. [Alpaca overnight SIP coverage](https://docs.alpaca.markets/us/docs/nms-exchanges-235-overnight-dec-6-2026-faq#market-data)

- **Overnight momentum** tests whether a strong, sufficiently traded first half hour continues in the same direction.
- **Overnight reversal** tests whether an early selloff that has started to rebound recovers further.

## SPY open-to-close experiment

In **Stock backtest → Strategies**, check **SPY open-to-close · Linear regression** or **SPY open-to-close · Random forest**, select **SPY**, and run a standard or deep test. These entries use the models frozen through 2023 on the selected feed and completed daily sessions. The **SPY open-to-close comparison** panel shows the original historical study and its daily-buy baseline.

Run the paired simulation with the cached dataset on this machine. The command prints a comparison and the path to a JSON report with dated predictions, fills, model training windows and cost checks.

```powershell
.\.venv\Scripts\python.exe run.py spy-open-close --dataset 94052216058e6fce
```

On a fresh checkout, use `--download` in place of `--dataset 94052216058e6fce` to fetch split-adjusted Alpaca SIP daily bars for 2017–2025 using the configured market data credentials. The experiment checks the full exchange calendar, including early closes. Daily open and close prices approximate execution. Finalized prior-session volume is available before the next open.

Ordinary least squares and a shallow random forest forecast the next session's open-to-close return from five price and volume features. The first fit uses 2017–2019. Training expands annually through the 2023 evaluation, then both models are fitted through 2023 and frozen for 2024–2025. Each arm starts with $10,000, sizes entries at 20% of equity, and exits at the same session's close. Each side pays an assumed 2 basis points of half-spread, 2 of slippage and a $0.01 fee allowance. A model trades when its forecast exceeds break-even. The primary benchmark buys every open. The report also includes flat cash, a 20% initial buy-and-hold allocation (price return), and random dates matched to each model's yearly trade count. All three cost scenarios replay the primary signals. Drawdown uses end-of-session equity.

## One-shot paper signal worker

The worker observes the opening EMA strategy on completed five-minute US regular-session bars. It uses the strategy registry defaults and evaluates every bar with a flat position. A signal records what the strategy returned. It carries no allocation or fill.

To configure an observation, choose a symbol, feed and first session. For example:

```powershell
.\.venv\Scripts\python.exe run.py paper-worker --configure AAPL JPM XOM --feed iex --start 2026-11-19
.\.venv\Scripts\python.exe run.py paper-worker --once
```

Configuration is local and works offline. Each manual `--once` invocation uses the latest configuration, reads Alpaca with the existing local credentials, and exits after catching up. IEX uses the invocation time as the cutoff. SIP uses a 16-minute delay. The first fetch includes 14 calendar days before the chosen start for warmup. On restart the worker revisits its latest recorded session and fetches earlier bars for the EMA. It can pick up newly returned bars in that overlap session. Previously recorded decisions stay as observed, including if the provider later revises a bar.

The command prints the configuration version, number of new decisions and latest recorded bar close in UTC. The default database is `var/research.sqlite`. Pass `--state-dir PATH` to both commands for an isolated database. Changed settings create a new observation version with its own start and history. To inspect the decisions:

```sql
SELECT c.version, c.strategy, c.symbol, c.feed, c.timeframe, d.bar_end, d.outcome, d.signal
FROM paper_signal_decisions AS d
JOIN paper_signal_configs AS c ON c.version = d.config_version
ORDER BY c.version DESC, d.bar_end DESC;
```

## Strategy library

| Module | Idea | Data |
|---|---|---|
| `buy_hold.py` | Initial next-open allocation with idle cash and portfolio limits | Daily / intraday |
| `opening_ema.py` | First 09:30–09:35 New York candle vs EMA12; ATR trail / EMA loss exit | 5 minute |
| `opening_range.py` | Screenshot's 15-minute opening range, ATR stop, 2-range target, one trade per session | 5 minute |
| `regression_trend.py` | Positive rolling log-price slope and minimum R²; trail / slope-loss exit | Daily |
| `mean_reversion.py` | Price z-score entry, recovery/time/ATR exit | Daily |
| `residual_reversion.py` | Rolling stock-market return regression and cumulative residual deviation | Daily + SPY |
| `overnight.py` | Scheduled close-to-next-open exposure; weekday filter | Daily |
| `overnight_weekend.py` | Friday close to next trading-session open | Daily |
| `insider_purchase.py` | Public code P purchase, threshold and holding window | Daily + public filings |
| `insider_cluster.py` | Multiple distinct buyers in a public-event window | Daily + public filings |
| `insider_overnight.py` | Public purchase + overnight schedule | Daily + public filings |
| `insider_trend.py` | Public purchase + regression trend | Daily + public filings |
| `insider_pullback.py` | Public purchase + mean-reversion entry | Daily + public filings |
| `insider_opening.py` | Public purchase gates opening EMA, long only | 5 minute + public filings |
| `profit_target.py` | Net USD cash target after modelled order costs, loss/time limits | Daily |

These are explicit research prototypes, not verified reproductions of paper results. The regression residual module is not a claim to replicate a statistical-arbitrage paper. A sweep creates parameter variations, not hundreds of independent strategy families.

The opening EMA uses completed regular-session bars, with previous sessions providing warmup. Its EMA is initialized over a finite trailing window (at least 200 bars or five EMA lengths). Intraday strategies close by five minutes before the exchange session end; early close sessions use the imported calendar. The screenshot's 1% risk is a configurable sizing input, not a guaranteed loss limit. Shorting is opt-in for the two opening strategies; shorts reserve full collateral and assume availability at a fixed borrow rate.

The screenshot's broker-time NASDAQ daily-long strategy and USDJPY range strategy remain in the research plan: the instrument, broker clock, financing and FX data requirements are not specified well enough to present them as runnable stock strategies. Routine/opportunistic insider classification requires a longer filing history. No historical claimed win rate or profit factor from those screenshots is treated as evidence.

## Real market data and insider filings

Create a local `.env` file and enter keys locally. Do not put secrets into the frontend or version control.

```dotenv
ALPACA_API_KEY=your_paper_key
ALPACA_API_SECRET=your_paper_secret
SEC_USER_AGENT=Your Name your-real-contact-email
TRADING212_DEMO_API_KEY=your_demo_key
TRADING212_DEMO_API_SECRET=your_demo_secret
```

Use paper/demo credentials. The Trading 212 connector's hostname is fixed to `demo.trading212.com`; its only operations are account summary and positions. The Alpaca account read is fixed to `paper-api.alpaca.markets`. Alpaca market data uses its separate data API. Account responses are shown locally in the Replay tab.

Historical Alpaca downloads paginate bars, request split adjustment, and use the exchange calendar for holidays and early closes. SIP requests end at least 16 minutes ago to accommodate delayed historical access; actual access depends on account entitlement. Latest IEX quote reads are incomplete exchange coverage, not consolidated real-time market data. The dashboard refreshes research and job status automatically. Selecting **Start automatic paper trading** starts the server-side Alpaca paper worker. By default, closing the last QuantLab tab stops the worker and server after four seconds. To keep the worker running with the browser closed, launch the server with `run.py serve --open --keep-running`. Provider calls have timeouts and bounded retries; jobs run serially to limit API pressure.

SEC fetches read recent submission metadata and non-derivative Form 4 transactions. The acceptance timestamp is the earliest assumed public availability; it does not model your scraper's delivery delay. Amendments are excluded rather than silently revising earlier decisions. The adapter does not yet archive every raw SEC response or fetch the complete historical submissions archive. For archival research, retain raw filings and model actual delivery timestamps.

The existing `InsiderData` project is untouched. Its database import opens SQLite in **read-only mode**. Snapshot rows lack a trustworthy historical public timestamp and transaction code, so they display with unknown availability and cannot generate historical signals. This avoids using insider purchase prices as executable entry prices.

## CSV formats

Bars:

```csv
symbol,time,open,high,low,close,volume,session,session_end
SPY,2026-10-05T13:30:00+00:00,570,575,568,574,12345678,2026-10-05,2026-10-05T20:00:00+00:00
```

`time` is the bar's start. A daily bar starts at session open and becomes available at `session_end`. Intraday bars become available after their stated interval. Only import regular-session bars with correct exchange session dates and close times. Offset-free timestamps, duplicate symbol/start pairs, nonfinite values and invalid OHLC are rejected. CSV currency is USD in this release. The importer cannot independently prove your calendar, source, corporate-action treatment or universe completeness.

Insiders:

```csv
symbol,insider,transaction_date,shares,price,code,available_at,source
AAPL,Example Buyer,2026-10-01,1000,200,P,2026-10-02T18:05:00+00:00,verified filing export
```

Optional: `event_id,observed_at,role,accession,ownership,amended`. A missing transaction code is **UNKNOWN**, never assumed to be a purchase. Missing `available_at` excludes the row from signals. Purchase price is only a purchase-value feature, never the strategy's execution price. Verify your supplied public timestamp: the importer trusts explicit CSV provenance.

## Backtest model and its limits

- Completed-bar signals fill at the next available bar open. Close-to-open eligibility is calendar/public-event based; insider eligibility stops five minutes before the scheduled close. Official-close fills are idealized auction proxies, clearly labelled in results.
- Protective stops and targets use OHLC. A gap through a stop fills at the worse open; a candle that touches both exits uses the stop first. Trailing stops updated from a completed candle apply to the following candle. No order-book queues, partial fills, auction eligibility, latency, actual quotes or volume-based fills are simulated.
- One shared cash portfolio covers all selected symbols. Fractional shares are approximated to six decimals. Allocation, maximum positions and stop-distance risk limit entry size. Simultaneous entries are processed in deterministic ticker order, not optimized for hindsight.
- Costs include full spread divided between entry/exit, slippage each side, fixed commission and time-based short borrow. Unpaid borrow is accrued in equity. Cash stock holding does not incur a generic CFD swap. There is no FX model, tax model or cash-interest return.
- The drawdown circuit breaker blocks new entries and does not force liquidation. Gaps and already open positions can exceed configured thresholds. Terminal positions are explicitly liquidated at their last test close, including losers; replay retains them.
- Daily equity includes idle cash and unrealized marks. Sharpe uses daily equity returns and a configurable annual risk-free input divided by 252. CAPM uses aligned SPY price returns and reports an historical regression intercept annualized arithmetically; it is not an expected-return forecast. Dividends and historical delisted membership are not automatically covered.
- MAE/MFE are full-bar bounds: bar extremes may happen after the assumed exit. Recovery time is measured from completed-bar observations while held and is not precise intrabar recovery. Recovery fraction refers to closed trades that were observed negative and ended net positive.

No free bar dataset makes these execution estimates exact. Validate promising results with consolidated quotes/trades, corporate actions, a historical universe, realistic auction/borrow assumptions, and independent future paper observations before considering live work.

## Holdouts and experiment hygiene

The last 20% of dataset sessions is reserved by the research service. Ordinary tests cannot execute into it. The explicit final-evaluation action consumes one frozen candidate per dataset, even if it fails. A new identical dataset import has the same identity when its provenance is unchanged. Changing provenance or using external code can bypass this tool boundary, so it is not a substitute for research discipline. Price charts remain available: the execution reservation does not prevent inspecting prices.

Walk-forward runs use fixed parameters in three nonoverlapping evaluation windows over the latter 60% of the exploratory period. Prior bars provide indicator warmup, but prior positions do not carry into a fold. It does not silently select or refit winners. For nested parameter selection, run train/validation batches explicitly and keep the final holdout untouched.

Counting variants and reserving a holdout helps, but formal multiple-testing correction, deflated Sharpe, purged cross-validation and confidence intervals are future work. A 100-trade threshold or a 20% parameter nudge cannot prove an edge. Compare nearby parameter settings, years, costs and market conditions, including failed ideas.

## File structure

The [project map](docs/PROJECT_STRUCTURE.md) lists the current paths, including replacements for commands in older chats.

| Directory | Contents |
| --- | --- |
| [src/quantlab](src/quantlab/) | Application, strategy registry, data providers, dashboard and paper worker |
| [scripts](scripts/) | Collectors and operational commands, with separate folders for [experiments](scripts/experiments/), [replays](scripts/replays/) and [evidence studies](scripts/evidence/) |
| [tests](tests/) | Core tests and suites for paper trading, strategies, experiments and evidence |
| [docs](docs/) | Worker guide, experiment log, research reports, engineering notes and plans |
| [archive](archive/README.md) | Completed studies, rejected variants and retired paper strategies |
| `var/` | Local database, datasets, experiment outputs and paper state. Ignored by Git |

### Add a strategy

Create `src/quantlab/strategies/my_strategy.py`:

```python
from ..domain import Signal

def evaluate(ctx):
    # ctx.history contains only bars completed through this decision.
    # ctx.public_events() respects the public timestamp cutoff.
    if ctx.position:
        return None  # Or Signal(0, "exit reason") for next-open exit.
    if len(ctx.history) >= 20 and ctx.bar.close > ctx.history[-20].close:
        return Signal(1, "20-bar momentum", stop_distance=ctx.bar.close * .03,
                      exit_mode="trail", max_bars=30)
    return None
```

Add one definition in `strategies/__init__.py` with ID, name, family, timeframe, default parameters and description. New numeric parameters are exposed automatically in the UI and grid; add parameter-specific bounds in `engine.validate` where needed. Do not read providers, future bars or broker APIs from the strategy. Restart the server after Python changes. Defaults do not allow shorting unless explicitly supported by the engine's capability checks.

The V2 modules demonstrate composition: reuse a trend/reversion signal and gate its entry with an insider condition, while continuing to evaluate exit rules even if the insider window has expired.

## Tests and verification

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe scripts/verify_sample.py
```

Tests use isolated temporary databases and synthetic fixtures. HTTP tests need permission to bind/connect to a temporary local socket. The integration script writes labelled verification experiments to the main research database and checks sample-compatible strategies plus 200 sweep variants. Stop running other queued experiments before launching that script: startup recovery marks unfinished runs interrupted.

Preserve `var/` to retain your dataset and experiment history. Stop the server before taking a simple file-copy backup of it; SQLite uses WAL sidecars while running. API keys are kept separately in `.env`.

## Implementation boundaries

This is a runnable research release. Consolidated streaming quote replay, archival SEC ingestion, formal multiple-testing statistics, historical universe/corporate-action reconciliation, live manual-approval execution and deployment are not included. They require data/account access and separate validation. The larger research plan remains a roadmap, not a claim that those later components are implemented.
