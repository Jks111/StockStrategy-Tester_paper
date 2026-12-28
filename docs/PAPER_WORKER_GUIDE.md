# Run the QuantLab worker on Windows

See [QuantLab Monitor](QUANTLAB_MONITOR.md) for the optional read-only viewer and its isolated demo.

## Branches and releases

| Checkout | Branch | Upstream | Purpose |
|---|---|---|---|
| Desktop development | `dev` | `origin/dev` | Develop, test and push verified changes. Keep both workers stopped. |
| Laptop development | `dev` | `origin/dev` | Develop, test and push from a separate clone. Keep both workers stopped. |
| Laptop paper trading | `main` | `origin/main` | Run the released app and paper worker. Update only from `origin/main`. |

**Merge `dev` into `main` only when the user explicitly requests that release.** This rule covers fast-forwards and direct pushes to `main`. It is normal for `dev` to be ahead. A request to update the laptop uses the existing release on `main`. Publishing a release does not authorize a laptop update or restart.

In the **laptop paper checkout**, check `git status -sb` for `main...origin/main`. If that installation still uses `dev`, preserve local changes and switch it to `main` during an approved maintenance window. Leave the separate development clone on `dev`. Never switch branches under a running worker. Test the fetched `origin/main` commit separately, back up the stopped laptop's ledger and plans, then fast-forward local `main` to that tested commit. Stop and review any divergence. Verify paper permission, positions and open orders before an authorized restart.

## Development on both PCs

On the laptop, leave the existing paper installation in place. Create a separate clone in a sibling folder. Run these setup commands once from the parent folder, with a new destination name. Stop on any error.

```powershell
if (Test-Path -LiteralPath .\QuantLab-dev) { throw 'Choose a new development folder' }
git clone --branch dev https://github.com/Jks111/StockStrategy-Tester_paper.git QuantLab-dev
if ($LASTEXITCODE -ne 0) { throw 'Development clone failed' }
Set-Location -LiteralPath .\QuantLab-dev -ErrorAction Stop
git config --local quantlab.machineRole development
Set-Content -LiteralPath .quantlab-mode -Value development -Encoding ascii
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements-dev.txt
```

Verify `git status -sb` shows `dev...origin/dev` and the local Git role is `development`. Never copy the paper checkout's `.env`, `.quantlab-mode`, `.venv` or `var/` into the development folder. Both laptop clones have the same hostname, so copying the paper permission would enable trading in the wrong folder. Use a separate port for the development dashboard, for example `.\.venv\Scripts\python.exe run.py serve --port 8766 --open` if free. Verify the development banner and keep both workers stopped there.

On either development PC, follow the [shared development workflow](DEVELOPMENT.md). Start each task on its own branch from `origin/dev`. Register the task and reserve its files before editing. The coordination tool publishes verified work to `dev` and never targets `main`. Keep local datasets, plans and SQLite records separate.

## One computer per paper account

Run the automatic worker only in the laptop's paper checkout on `main`. Its ledger records strategy ownership. Use mock brokers for development on both PCs.

The dashboard lock covers one local workspace. Two computers can both connect to the same Alpaca paper account. Each calculates its remaining budget from its own ledger. Matching client order IDs help track identical requests, but distinct orders can spend overlapping budgets. An unexplained position mismatch can block a ticker and delay its exit.

If two paper workers run accidentally, stop monitoring in the unintended checkout immediately. Stopping leaves submitted orders and positions in place. Check Alpaca's open orders and recent fills against both journals and the paper checkout's strategy quantities. If ownership or pending orders are unclear, pause automation while reconciling and monitor open exposure directly. Preserve both ledgers. Do not copy one database over the other or retry orders blindly. Resume only in the laptop's paper checkout after reconciliation.

## Enable the dedicated laptop

**Upgrade note.** On the dedicated laptop, create the local permission before the first restart with this version. An already running older worker continues under its existing code. Updating a checkout does not migrate open positions or start a worker. Keep the laptop's current ledger and dated plans.

The application reads `.quantlab-mode` beside `run.py`. A missing, unreadable, malformed or mismatched file defaults to development mode. Both development clones use `development`. Never transfer this file with a backup. Git ignores it. The Git role in `AGENTS.md` is a reminder for Codex, separate from the application check.

Only in the **laptop paper checkout on `main`**, verify the project path and run this once from the project root. It creates a new file without overwriting an existing setting.

```powershell
.\.venv\Scripts\python.exe -c "import socket; from pathlib import Path; Path('.quantlab-mode').open('x', encoding='utf-8').write('paper:' + socket.gethostname())"
```

The file must contain `paper:<this computer's hostname>`. This prevents accidental activation on a computer with a different name. It is a local safeguard, not an account-wide lock. Keep credentials private. A renamed laptop needs its permission reviewed. Never change modes during an active session. Removing the permission prevents further orders, including protective exits and cancellations. It leaves existing positions and pending orders at Alpaca.

Before starting, check that only the laptop paper checkout has permission and reconcile holdings and pending orders. If the development banner appears, keep the worker stopped and verify the checkout, host and file. The permission only unlocks the controls. Starting a worker still requires an explicit action.

Development mode permits backtests, simulated replays, market downloads, watchlist configuration and read-only broker requests. It blocks both dashboard workers, `paper-worker --once`, `paper-share --submit`, and all QuantLab broker submissions and cancellations. Development dashboards show local history and cannot report the paper checkout's current monitoring status.

## Automatic paper portfolio

1. Start QuantLab from `main` on the dedicated laptop. Open Worker and find **Automated Alpaca paper portfolio**.
2. Review the four weekly baskets and the AAPL, AMZN and SPY signals for mean reversion and Friday overnight. The automatic portfolio uses up to $10,000 across all strategies. The default 10% reserve leaves $9,000 for holdings at cost. The account panel also shows the full Alpaca paper balance separately.
3. Click **Start automatic paper trading** to enable simulated broker orders. No market orders are submitted outside regular trading hours. Keep the PC awake and at least one QuantLab tab open. Closing the last tab stops both workers and the server after a four-second refresh window. **Quit QuantLab** requests shutdown across all tabs immediately. To keep monitoring after closing the browser, launch a fresh server with `run.py serve --open --keep-running`.
4. Check recent order statuses and fills in Worker and the Alpaca paper dashboard. Prices are observed periodically. Stops and session boundaries cannot guarantee a fill at the observed price. Ordinary Overnight, $5 Profit Target and Range Leaders manage existing positions only. If old holdings exceed the budget, buys wait until confirmed exits free room. Delayed exits can cause the weekly entry window to be missed.
5. **Stop monitoring** stops future checks. It does not flatten positions or cancel previously submitted orders. After a server restart, review positions, set your desired reserve, and start again. If you sell on the Alpaca paper site, the worker waits for open orders to settle and checks confirmed sales against the change in shares. It records the broker fill price, assigning shared shares to the oldest open strategy entry first. A matched external sale blocks new entries in that ticker for the rest of its New York execution date. Remaining shares still follow their exit rules. An unexplained difference puts the affected ticker on hold and is retried. Preserve the SQLite database because it records strategy ownership.

## Holdings and reports

**Current holdings** groups the Worker's remaining shares by ticker across strategies.
Open profit or loss compares the latest recorded IEX bid with the average cost of
the remaining shares, before fees. Expand the table for each strategy and its fill time.
The paper account funds panel can include cash or positions outside the Worker.

**Since the strategy update** starts on December 14, 2026, the first day of the
weekly baskets and the revised $10,000 ceiling. The percentage uses that ceiling.
Selecting an older report date keeps this total anchored to the current version.
Update `PAPER_VERSION_START` in `capital.py` when intentionally beginning a new period.

**Worker vs. holding SPY** plots cumulative gains and losses at each Helsinki day
end and the latest available result for today. Hover, tap or use the arrow keys to
compare a date. The Worker line includes estimated fees. The benchmark holds a fixed
fractional share count equal to $10,000 divided by the last recorded SPY bid before
the update. It tracks price changes only, excluding fees and dividends. Bids can
carry forward across days without new quotes. Check the displayed dates, especially
the opening bid. Without a starting bid the SPY comparison stays unavailable.

**Daily report** shows purchases, sales and reasons by stock. Its expandable sections
retain individual fills and the saved decision history. **Weekly report** covers the
selected Monday through Sunday, ending today for a week in progress. Select a day to
open it. Both use Helsinki dates. Multiple partial fills can belong to one order.

Each period adds realized profit after estimated fees to the change in open profit.
This removes gains and losses already present before that period. Opening and ending
values use the last valid bids recorded by the Worker at each cutoff. The report
shows their dates because gaps can span several days. Missing required prices or costs
leave the total unavailable. Refresh reports to update a saved day after a late fill.

## Live Worker

Open **Live Worker** beside **Worker** to follow the current or most recent check.
Select a step to see the Python code where it began. Skipped steps did not run.
Search the recent activity by ticker or strategy, then select an event to inspect
the recorded reason, quotes, rule inputs and order results. A signal, a submitted
order and a confirmed fill are separate events. The System filter includes repeated checks.

Selecting a row pins its details. **Follow latest** returns to automatic selection.
**Pause updates** freezes only this display. Use **Worker** to control monitoring.
The step timings reset on a new session. Saved events remain available after restart,
but source excerpts only appear when the saved location matches the loaded code.
Download the activity CSV for a full Helsinki day of journal records.

## Weekly paper baskets

The December 12 and 13, 2026 paper configuration adds four weekly strategies to the existing automatic portfolio. They first become eligible on December 14. They are excluded from research-only starts. The Worker page shows the current selection and separate results for each strategy.

| Strategy | Buys | Exits |
|---|---|---|
| Weekly · Followers alone | Highest-ranked catch-up candidates | Last five minutes of the final US session of the week |
| Weekly · Independent combination | Half leaders, half distinct followers | Same scheduled exit |
| Weekly · Coordinated selection and exits | Two or three leader and follower pairs from different groups | Both legs at the next available regular-session check after the leader and at least five of its eight peers trail SPY from the signal close, or the scheduled exit |
| Weekly · Four-week adaptive | Whichever of scheduled pairs or peer and leader voting earned more after simulated costs over the last four completed eligible weeks | Last five minutes of the final US session of the week, even when pairs win |

The original three follow [experiment 002](QUANTLAB_EXPERIMENT_LOG.md). The adaptive book follows 004 and skips weeks that have exchange sessions in two calendar years. Each strategy can buy up to six stocks. The worker divides each weekly allocation across the selected stocks, rounding down to cents. A skipped purchase leaves its share in cash. Several strategies may hold the same ticker and their combined holdings count toward the ticker cap.

### Weekly entry rules from December 14, 2026

- Only the first exchange session of the week is eligible. The window ends at 09:35 New York time, five minutes after the open. The first possible buy follows completion of the 09:30 one-minute IEX bar at 09:31. Missing opening bars are retried. A later bar or previous close cannot replace the opening price. Mean reversion keeps its five-minute window.
- The fresh ask must be within 1% in either direction of that bar's raw opening price. A stock can return to the band before the cutoff. The reference is specific to IEX and may differ from the primary exchange's opening auction.
- Weekly buys use separate [Alpaca fractional day limit orders](https://docs.alpaca.markets/us/docs/fractional-trading). The limit is 101% of the reference rounded down to a valid tick. The lower threshold filters submissions only. Partial fills and missing legs are possible. The running worker requests cancellation of outstanding weekly buys at its first check at or after the cutoff. A fill can race cancellation. If monitoring stops, submitted day orders can remain open at Alpaca.
- On the first exchange day of the week, the worker can preload fractional eligibility up to ten minutes before the open. Both positive and negative premarket answers expire at the open. When there are no outstanding orders or priority exits, fresh checks can begin during the first 30 seconds. Remaining names are checked on demand. A restricted stock can qualify on a later check. A rejected purchase invalidates the cached answer without resubmitting that order.
- From 09:29:30 through 09:35:10 the worker targets checks aligned to five-second boundaries. Other successful checks target 20 seconds between starts. Slow checks skip ticks and temporary provider errors that interrupt the cycle retain a full 20-second wait. Only read requests overlap. A single worker owns order decisions and submissions.
- Urgent exits go first. Confirmed sales, including partial fills, free room at the original cost of the shares sold. The unsold portion stays in the budget. A pending confirmed sale blocks its own ticker. During the weekly entry window, a current weekly limit buy with a matching intent and two consistent broker reads reserves its unfilled dollars against cash, strategy, ticker and portfolio limits. Other stocks can still receive weekly buys. Unconfirmed submissions, inconsistent records, incomplete order lists and other pending buys block new purchases. The cash reserve still applies.
- No new weekly entries after the window. Scheduled exits retry at the next available session after reconciliation. Restart the server and start a paper session to load changed Python rules.

The adaptive opt-in is the dated initial plan in `var/weekly-paper/adaptive/2026-12-14.json`. Its initial returns are from the verified 004 simulation. Subsequent plans store both hypothetical portfolios and the four results used to select one. Both are measured from the first open to last close at $108.20 per slot with 8 bp plus $0.01 per side. Ties favor pairs. Hypothetical returns include the unselected basket and remain separate from actual paper fills. Missing plans can be reconstructed from available trailing prices. Incomplete adaptive inputs can leave that basket idle while the original books continue. The early-switch experiments in 005 remain offline.

The local opt-in is the dated membership snapshot in `var/weekly-paper/members.json`. The first selection uses Friday's research snapshot. Later selections use completed Alpaca SIP daily bars and the frozen December universe, which will need refreshing when constituents change. The worker stores a dated selection in the same folder and never trades a prior week's plan as a new entry. Keep these files for restart recovery. Expected fills will differ from exact benchmark opens and closes. If peer data is unavailable, the early exit check retries, and the scheduled exit remains independent of peer data.

The PC needs to stay awake and online with QuantLab running. After a server restart, start the automatic paper session again. Browser refresh alone does not stop monitoring.

### Weekly entry comparison (simulation only)

After loading the updated server, **Worker → Weekly entry comparison** observes the next eligible weekly plan while the automatic paper worker runs. It is idle during research-only sessions. The existing paper worker still controls every order, cancellation and exit. The comparison cannot activate the proposed rules, change a budget or submit orders. Quiet Continuation and late recovery remain offline.

1. The observer copies the first eligible pre-entry plan and available weekly cash after reconciliation. It leaves space for the other strategy budgets and the account reserve. An existing observation resumes from disk after restart. If there are already weekly orders and no saved observation, it skips the week.
2. Both models receive the same independent IEX observations roughly every 20 seconds from 09:31 to before 09:35 New York time. The original model retries missing opens and waits for pending buys between polls. The selective model reserves each purchase separately against the account, basket and ticker limits. A partial fill keeps the unfilled balance reserved until simulated expiry.
3. The selective model uses the normal cap if the first minute closed above its open and the ask still reaches that close. Otherwise it waits until at least 09:31:20 and bids 0.20% below the last completed minute close. Both require the opening band. Only the selective model divides the budget of missing opening bars across the remaining names in the same basket. That allocation freezes on the first observation. A late bar cannot reclaim the money.
4. IEX fills are provisional. Starting at 09:51 the observer requests delayed consolidated quotes for the entry window. It replays the recorded decisions with one second of latency and requires sufficient displayed shares for the whole ticker for 100 milliseconds. A resting bid pays its limit. Missing depth can prevent a modeled fill. Exchange quotes cannot establish actual queue priority, a successful cancellation or execution after the cutoff.
5. Select a saved week to inspect paper purchases, both simulations, missed bids and cash reserved. Savings compare only the overlapping number of shares per stock and strategy. Marked net values all three sets of purchases at common IEX bids in the last five minutes of the session, with estimated costs of 0.08% plus $0.01 each way. Missing marks leave net blank. The comparison freezes Joint marks at the close when a group failure is observed. These are estimates, even for paper purchases. Use the paper ledger for realized results and actual exits.

**Pause observation** persists across restarts and discards in-flight observations. **Resume observation** keeps the saved history. Pausing has no effect on existing holdings or orders. The separate files live in `var/weekly-observations/` under an account fingerprint. The dated JSON stores the frozen inputs, timestamps, observations and comparison. The compressed quote file and its recorded checksum support a later audit. A paused or offline observer can miss polls, quote checks and closing marks. Use the displayed dates when reviewing an incomplete week.

The worker and observer can receive different quotes. The observer uses known asset restrictions from the worker cache and reports unverified fractional eligibility. Its starting cash and holds are frozen. Later account changes, broker rejections and actual fills can differ from either simulation. Collect at least 12 fresh weekly decisions and review missing observations, deployment, net results, drawdowns and order safety before considering a separately authorized paper change.

### Five-second comparisons

The five-second study and its paired control, captured and latency-adjusted replays require a positive eligibility observation at or before each simulated purchase. Missing checks exclude slots until verification. Sparse observations can therefore understate potential fills. Older reports without these safeguards stay on disk and are omitted from current views until regenerated. The phone and dashboard hide a saved comparison when its paper quantities, average prices or spend disagree with the current ledger. The weekly order summary remains available.

### A(2.5×) + C shadow comparison

Open **Worker → Weekly entry comparison → A(2.5×) + C**. The first regular automatic session starts observation when the weekly comparison is enabled. The same pause and resume controls apply. No shadow button enables orders. The existing worker retains all positions, pending orders and exit decisions, including positions held through a shutdown. Review broker holdings and open orders against Worker before resuming after an absence.

All times below are New York exchange time. Keep the PC awake and monitoring running.

* **Before 09:15** the observer saves [Earnings Whispers](https://www.earningswhispers.com/calendar) schedules for confirmed after-close releases and next-session premarket releases in the same week. It also looks ahead to the next eligible decision after today's cutoff. Snapshots include source dates, retrieval times and checksums. A late start can use a prior snapshot or a dated [025 archive](https://github.com/wchen9/OhEarningsCal) commit up to 96 hours old. A late live page cannot replace a missing snapshot. A valid empty schedule differs from unavailable data.
* **09:31–09:35** the regular weekly observer captures a clean plan. An absent plan or missing consolidated quote audit prevents a complete new shadow week. The shadow replays historical IEX asks at 20-second intervals and completed minute bars. It checks simulated limits against [delayed consolidated quotes](https://docs.alpaca.markets/reference/stockquotes-1) after one second with 100 ms of sufficient displayed depth across the entire symbol.
* **09:45** the observer reads confirmed paper costs from SQLite in read-only mode. Canceled partial fills count. Both simulations include the same other paper holdings in utilization. Only weekly and event positions are simulated independently. A missing snapshot disables the 09:46 event replay. In that case the panel shows costs at the later observation time.
* **After 10:04** the shadow computes the delayed comparison. With a valid local `SEC_USER_AGENT` containing a real contact email, it collects [EDGAR submissions](https://www.sec.gov/search-filings/edgar-application-programming-interfaces) at up to two requests per second and filters 8-K acceptance times from the previous close through 09:15. See [SEC fair access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data). Allow several minutes. A placeholder contact, missing calendar or inadequate sector coverage leaves a weekly-only comparison. Provider failures cannot block a paper decision.
* **After close plus 13 minutes**, or on a later active session, the shadow checks scheduled exits against historical bids. An unpriced exit is excluded from learning and prevents a complete net figure. Missed observations and late coordination checks during downtime cannot be recovered as live observations.

The comparison uses study 031 GC on a $10,000 reference balance. It boosts confirmed targets 2.5× and applies a 0.75×, 1× or 1.5× confidence factor using the last 12 completed unboosted trades for the same strategy and prior SPY trend. It needs six observations to depart from 1×. The combined weekly and event ceiling is $7,500, including at most $3,000 of events. Individual limits remain $1,000 per order and $2,000 per symbol. The shadow uses no 032 overlays. See [031](research/SCALING_031.md) for the study.

The panel compares cumulative weekly purchases by basket and symbol, shows savings on matched shares, and counts unmatched slots. Positive savings mean a lower simulated purchase price. Usage is a snapshot at cost. Closed net covers priced shadow exits after direct modeled costs, excluding subscriptions, funding, dividends and tax. Check splits, missing sessions, remaining positions, unverified fractional eligibility and incomplete sector or Form 4 history before interpreting results.

Local files under `var/ac-shadow/` include per-account state, capital snapshots and a common public calendar and market cache. The existing 009 sector file, 003 customer links, weekly membership, Form 4 ledger and issuer directory stay read-only. Missing sectors exclude those issuers. Network links and observed insider history can be incomplete. Index removals require a change in the dated membership snapshots. The local study seed can be built before first use with `.\.venv\Scripts\python.exe -B scripts/seed_ac_shadow.py` if the original research archives and dependencies are installed. Without it confidence starts neutral. Never replace a running book with a historical seed.

## Portfolio sizing

All automatic orders share the smaller of $10,000 and current paper account equity. The following limits apply to the $10,000 plan with the default reserve.

| Allocation | Maximum at cost | Per purchase with a full selection |
|---|---:|---:|
| Four-week adaptive | $3,000 | $500 |
| Independent combination | $1,800 | $300 |
| Followers alone | $1,500 | $250 |
| Coordinated selection and exits | $1,200 | $200 |
| Mean reversion, Insider Pullback and Distress Recovery combined | $900 | $300 or $450 for Recovery |
| Friday overnight | $300 | $100 |
| Existing manual holdings and staged buy and hold | $300 | Remaining allocation |
| Minimum cash reserve | $1,000 | |
| **Total** | **$10,000** | |

**Entry sizing** shows room for new buys in the shared budget. **Stock checks** shows the last observed allocation for each stock and strategy. Broker cash, existing positions, the 10% single-order ceiling, the 20% aggregate ticker limit and a 0.12% estimated stop-risk limit per buy can reduce or skip purchases. These percentages use the capped capital. The minimum order is $1. Staged entries share the same strategy limits. Unused allocations remain in cash. **Read Alpaca Paper balance** previews funds before startup. The $108.20 comparison size used to decide the adaptive selection has no role in sizing orders.

Buy and hold permits one filled entry per stock and paper account. A manual sale preserves that limit. Other strategies can enter once per stock per session and may enter again in a later session when flat. Strategies track separate positions, so two strategies can own shares in the same stock. Recovery can retry an order the Worker knows was never sent. An unconfirmed submission blocks another entry while the Worker checks the broker.

## One-share paper order

The explicit one-share command submits a **day limit buy** during the regular US session and records it as Buy and hold. It uses a fresh IEX ask rounded up to the next cent when needed. The price must fit the remaining $300 Buy and hold allocation, the shared capital budget, the cash reserve, and the per-order and ticker limits. A day limit can remain unfilled or expire.

The command uses the reserve saved when paper monitoring last started in this workspace, with a 10% default. All broker positions must match the ledger, the requested ticker must be flat, and all open or unresolved orders must settle first. If the command reserves cash during an automatic check, the worker refreshes the budget before its next buy. Existing positions and pending orders are never canceled to make room for a manual purchase.

```powershell
.\.venv\Scripts\python.exe run.py paper-share TICKER --request-id my-one-share-order --submit
.\.venv\Scripts\python.exe run.py paper-share TICKER --request-id my-one-share-order
```

Reuse the same request ID to check or recover the order after restarting the command. A repeated request ID looks up the original order, including when Alpaca has yet to confirm it.

## Connection and order status

- **Reconnecting to Alpaca** means a temporary network or provider error interrupted a check. The Worker retries after 20 seconds and reconciles outstanding orders before resuming entries. **Monitoring stopped** with a credential or account error requires correcting the cause before starting again.
- **Order rejected** records Alpaca's rejection in **Recent paper orders** and **Worker alerts**. A confirmed rejection clears that order from the pending queue.
- **Awaiting Alpaca confirmation** means the submission outcome is uncertain. Use the client order ID shown in **Recent paper orders** to look it up in Alpaca Paper. The Worker continues checking that ID and avoids submitting a duplicate. Stop monitoring leaves any submission already in flight subject to Alpaca's order handling.

### How the worker handles delays and retries

- When a batch read times out, the worker attempts individual order lookups. A response that loses confirmed shares requires a separate lookup. If the discrepancy persists, the worker retains the confirmed quantity and blocks purchases. Confirmed unrelated exits and expired order cancellations can still proceed. A provider outage can delay either action.

- A pending buy pauses purchases except for the verified weekly reservations described above. An uncertain order pauses purchases. The worker can still exit other tickers when broker and ledger quantities agree and no order is open for that ticker. If the open-order list reaches its limit or lacks ticker information, all submissions wait.
- After Alpaca confirms a canceled, expired or rejected sell, an eligible exit can retry with a new client order ID. Partial fills count toward shares already sold, including after a restart. An uncertain submission keeps its original ID until reconciled.
- Price-dependent decisions require valid bids and asks with a quote less than 60 seconds old. A bad quote skips that ticker. Scheduled weekly, month-end and tenth-session insider exits can proceed without quotes. Mean reversion checks the last 20 trading dates before entry and retries missing daily history during the opening window.
- The worker checks deadlines again after saving the order intent. These include the five-minute weekly and mean reversion windows, the 15-minute insider window, the final 30-second cutoff for overnight entries and the scheduled regular-session close, including early closes. Orders already sent may fill later.

## Command-line signal observation

On the dedicated laptop, the command-line worker observes a watchlist of up to 30 US tickers using the opening five-minute EMA strategy. It records signals in SQLite without placing orders or tracking fills.

1. Open PowerShell in the laptop's QuantLab project folder and check the branch and available commands.

   ```powershell
   git status -sb
   .\.venv\Scripts\python.exe run.py paper-worker --help
   ```

   Expect `main...origin/main` and the options `--configure` and `--once`. The dashboard and its launcher are optional.

2. Use the Alpaca paper credentials you already saved in the local `.env` file. Keep the key ID and secret out of screenshots, terminal output, chat and Git. If a secret is exposed, revoke it in Alpaca and replace it locally.

3. Configure a watchlist. For example, to observe AAPL beginning November 19, 2026:

   ```powershell
   .\.venv\Scripts\python.exe run.py paper-worker --configure AAPL JPM XOM --start 2026-11-19 --feed iex
   ```

   Substitute the first US session date you want recorded. An earlier date can backfill historical decisions. The command prints a configuration version. Each configure command replaces the active watchlist. Include every ticker you want to keep. Each ticker resumes its own observations. IEX covers one exchange. SIP uses a 16-minute delay in this worker.

4. Process available completed bars once:

   ```powershell
   .\.venv\Scripts\python.exe run.py paper-worker --once
   ```

   Check `last_bar_end` for the newest processed time and its UTC offset. `decisions_added` counts both signals and no-signal bars. Zero can be normal outside market hours or when all available bars have already been recorded.

5. For repeated observation, keep a PowerShell window running this loop. Use Ctrl+C to stop. This exits on a worker error so you can read it.

   ```powershell
   while ($true) {
       .\.venv\Scripts\python.exe run.py paper-worker --once
       if ($LASTEXITCODE -ne 0) { break }
       Start-Sleep -Seconds 300
   }
   ```

   Keep the PC awake and connected during observation. After a restart, run the same loop again. The saved configuration and recorded bars survive closing PowerShell. Do not reset the start date or delete SQLite to resume.

6. To inspect actual decisions, open `var/research.sqlite` with a read-only SQLite viewer and run:

   ```sql
   SELECT c.symbol, d.config_version, d.session, d.bar_end, d.outcome, d.signal
   FROM paper_signal_decisions d JOIN paper_signal_configs c ON c.version=d.config_version
   ORDER BY config_version DESC, bar_end DESC
   LIMIT 20;
   ```

   A signal recorded during catch-up was computed from historical bars. Do not treat it as a current entry or an Alpaca fill. For a backup, stop the worker and dashboard, then copy the entire var folder. Avoid editing the decision tables manually.

## Public insider purchases in the paper portfolio

**Worker → Insider recovery** shows the last successful full SEC scan in Helsinki time, the latest coverage and any collection errors. Older scans have a start timestamp only. The latest failed scan leaves the previous success visible. A successful scan still needs a valid dated plan before the opening bell. The SEC contact belongs in the local `.env` as `SEC_USER_AGENT=QuantLab your-contact-email`. Use a monitored address. The dashboard exposes only the configuration status.

The same panel checks saved eligible picks for the past two weeks. Once the 09:45 New York cutoff passes, it warns if no worker check was recorded for the account during the 09:31–09:45 window and no buy was submitted. It shows the first later check when available. This warning cannot prove the broker would have filled an order. It never schedules a catch-up trade. The check relies on the saved journal and plans, including historical selections made under earlier rules.

New paper plans and A(2.5×) + C shadow votes exclude direct purchases fully offset by same-day direct sales. The filter compares share quantities for the same issuer, reported owner name, security title and transaction date using disclosures seen by the cutoff. It combines split transactions and separate filings. Variations in reported names or titles can prevent a match. Partial offsets retain the original purchase-value threshold. Historical plans, executed trades and existing exit schedules remain unchanged.

The local opt-in is `var/portfolio-insiders/paper.enabled`. It applies to the regular Alpaca paper worker when the application loads. Existing insider holdings retain their scheduled exits and count toward the shared limits even if new insider entries are disabled. The research-only start skips insider purchases and still respects those limits when the opt-in is active or insider holdings remain. With the opt-in off and no insider holdings, the full $900 is available to mean reversion.

The worker prepares a dated plan in the background after the previous US session has been closed for 16 minutes. Allow time for the SEC scan before the opening bell. Leave the app and worker running for this, or start them early. A missing plan at the open means no new insider entries for that day. Check **Worker → Insider recovery** for the session, collection status, remaining places and current exclusions. Do not delete the dated files. They support restarts, confirmed switches and forward comparisons.

The scan checks the current saved weekly membership against SEC issuer IDs. It requires the configured SEC contact header and Alpaca market-data access. Original Form 4 direct common-stock purchases by a single director or officer must total at least $100,000 per filing, with swaps and flagged plans excluded. The first completed session after filing determines eligibility. The stock must trail SPY by at least three percentage points over 20 sessions. A 20-session cooldown and the research liquidity and membership checks apply. Recovery requires at least three deteriorations across four or more measured indicators and the research solvency screen. A recent bankruptcy or financial statement non-reliance notice blocks entry.

The three strategies share $900 at cost across at most three different names. The minimum new position is $150. Recovery has priority and can use up to $450. Mean reversion and Pullback each allow up to $300 per entry. Mean reversion retains its existing stops. Insider orders use the weekly opening bar, 1% band and fractional day limits from 09:31 until 09:45 New York time. The ordinary insider exit is in the last five minutes of session ten with retries after reconciliation.

Only a blocked Recovery request may displace a Pullback after five completed sessions and underperformance versus SPY over three sessions. A confirmed sale queues a single replacement for the following session. A pending, canceled or partial sale is insufficient. A confirmed canceled, expired or rejected switch sale allows another evaluation within the opening window. The worker rechecks the replacement and remaining shares before retrying. Neither weekly positions nor mean reversion can be sold for this purpose. The five alternatives and the selective reference run only in simulated $900 insider portfolios. These comparisons use daily prices and estimated costs without the other strategies, order windows or actual fills. Results restart as a separate segment after missing daily data.
