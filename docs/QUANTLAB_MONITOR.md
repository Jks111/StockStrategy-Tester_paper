# QuantLab Monitor

The normal QuantLab launch does not start an exporter or a viewer. The private phone setup
uses an independent Windows task. It does not keep a dashboard session alive.

## Private phone setup with Tailscale static files

The **QuantLab Paper Monitor** task runs at Windows sign-in as the interactive user with
limited privileges and no wake timer. It runs the project's Python with
`-I -S -B scripts/paper_monitor.py --run`. It can wait for QuantLab to start. It never
starts or stops the trading worker. The existing laptop sleep schedule still applies.

Every 20 seconds the publisher reads only the existing loopback GET
`/api/paper-basket/activity` on port 8765. It matches the scoped worker cursor to a unique
local account, reads that account's fills and journal with SQLite read-only and query-only
mode, then rechecks the worker scope. The cursor is a consistency check, not authentication.
Only the validated projection is written. No broker API calls, account IDs, raw messages,
cash balances, credentials or order IDs are sent to the phone. The heartbeat comes from the
last observed successful worker check. The market schedule comes from the worker clock.
Weekly buys uses the latest saved observation for the selected account. It matches each
strategy and stock to its paper buy status or last recorded 09:31–09:35 New York decision.
An unfilled cancellation is separate from a skipped entry. A check describes one moment.
Open orders may prevent more checks. The phone receives only the date, window status,
strategy code, symbol and a fixed outcome code. If a valid plan is unavailable the card
is omitted. The laptop Worker page also lets you select earlier saved observations.

### Five-second entry simulation

The independent **QuantLab Five Second Simulation** sign-in task runs
`scripts/fast_shadow.py --run` with the project interpreter and `-I -S -B`.
It does not wake the machine or launch QuantLab. Pausing weekly observation
suspends it. The task only reads the scoped local activity, saved plans, weekly
observations and ledger, and requests quotes and bars from the market-data host.
Its files live under `var/bc-shadow`. The monitor displays the latest matched
summary. The laptop Worker page shows each slot after a normal server launch.
The dated HTML report can be opened locally without restarting a running session.

On the first exchange day of each week, it prepares at 09:30:40 New York
and targets 48 IEX observations from 09:31:00 through 09:34:55. A slow request
can skip a check. Only an unmodified pre-entry budget and matching plan can
produce a comparison. The simulator reserves pending purchases against the
shared balance, strategy, ticker and order limits. Another symbol can still
qualify. Original slot sizes and the opening price band remain in force.

Sampled fills are provisional. After the weekly observer saves the delayed
consolidated quote audit, the simulator compares fixed 20s and 5s clocks using
the same historical IEX data and consolidated depth. A separate observed-timing
row uses only the live samples actually captured. Backfills have no live samples.
Historical timestamps omit data-delivery latency. The simulated order model
cannot establish actual fills or fractional eligibility. Bid-marked net uses
common available marks, 8 bp per side and a cent per side. Missing marks leave
net unavailable. The comparison is for weekly entries and excludes other sleeves.
Do not treat differences from actual paper fills as effects of polling alone.

The optional **5s with delays** row uses that day's first eligible check, time
to submission and time to the first broker update recorded by QuantLab. That
last interval includes polling time. It keeps paper outcomes for matching
strategy, stock, amount and limit within five seconds of the original check.
Other outcomes use the quote model. This retrospective comparison depends
on the day's journal and cannot predict future fills.

Holdings and P&L reflect the paper worker ledger and its recorded bids. Reconciliation
can lag the broker. An unscoped worker shows unavailable holdings.

On first setup, `--stage` creates a new local directory at
`%LOCALAPPDATA%\QuantLabMonitor` with a self-contained paper-only page, icon, manifest
and empty snapshot. Run `--check` to validate two reads without publishing. Check that
only the local user, administrators and SYSTEM have access. Publish four individual files
through private Tailscale Serve on HTTPS 443. Map `/` to `index.html`, and `/icon.png`,
`/manifest.webmanifest` and `/snapshot.json` to the corresponding files. Never publish
a directory, dashboard, reverse proxy, additional ports or Funnel. Keep the device-specific
grant and check listeners and mappings after changes. Shared administrators can change
Tailscale policy outside the app.

Serve can return the unchanged static file with HTTP 200 even for write verbs. There is
no application listener or path from a request to the publisher. The publisher runs as
the trusted laptop user. Startup flags and audit checks are safeguards against programming
mistakes, not an OS sandbox. Keep the checkout and this profile trusted.

The snapshot contains private financial data. Keep it outside Git and shared folders.
The page fetches it with no-store, without cookies, redirects or a service worker. Static
Serve does not set a no-store response header. The app clears displayed data on background,
flags snapshots over 90 seconds old and drops them after five minutes. Export errors replace
the snapshot with an empty object. A terminated task or write failure can leave the last file
readable via the private URL even after UI expiry. To withdraw access, first remove the
Serve mappings or block incoming Tailscale traffic, then stop the monitor task and clear
the snapshot. This is separate from the trading worker.

## Preview with fictional data

From the checkout on Windows, run the following command and open
[the loopback demo](http://127.0.0.1:18765/) on the same laptop. Ctrl+C ends the preview.

~~~powershell
.\.venv\Scripts\python.exe -I -S -B src\quantlab\monitor\viewer.py --demo
~~~

Demo mode rejects a snapshot directory, login and Serve hostname. The fixture clock advances
with each refresh. No API connection, Alpaca account, dashboard or running worker is needed.

## Alternative development viewer and in-process exporter

1. The dashboard launch option `--monitor-export` on `run.py serve` starts an independent
   publisher thread inside the trusted dashboard process. It cannot attach to a running instance.
   Enabling this later requires a planned start. Do not restart a working paper session for a test.
2. Every 20 seconds the publisher samples the automatic paper worker's state, then reads the
   current account's fills and journal in a read-only SQLite transaction. No broker requests.
   No account selected means unavailable holdings. Unscoped legacy events and quotes are excluded.
   The worker ledger can differ from broker holdings during reconciliation.
3. The only output is a validated, atomically replaced `var/monitor/snapshot.json`.
   It contains worker state, schedule, times, strategy lot quantities, prices, open P&L,
   and a bounded history of classified decisions and order events. Raw messages, account
   identifiers, cash, credentials and order IDs are excluded. Some reasons are generalized.
   The file contains private financial information. Keep it out of backups shared with others,
   Git, synced folders and diagnostics. Normal shutdown and export failures attempt removal.
   A crash or hibernation may leave a file behind.
4. The viewer is a separate standard-library process bound only to IPv4 loopback. It accepts
   GET and HEAD for six fixed assets and one fixed JSON document, validates and re-encodes
   that file, and rejects other paths, query strings, unexpected origins and request bodies.
   No directory browser, command routes, dashboard proxy, outbound client or trading package.
5. The HTTPS web app polls only while visible, on resume and on manual refresh. The service
   worker caches only static files for offline startup. Snapshot responses have `Cache-Control: private, no-store`.
   Last values may remain on the foreground page with an offline warning. Hiding the page clears
   the displayed holdings and cancels outstanding reads. Returning requires a fresh fetch.
   The viewer declines snapshots more than five minutes old or over ten seconds in the future.
   Storage eviction can remove the shell. Protect the unlocked device and app switcher.

## How to read the screen

- Dark mode is the default. The sun or moon switches colors on this device. Only that choice
  is saved in local storage. Tap the worker status for detailed check and snapshot times.
- The colored strip shows cost weights in descending order. The rows use matching colors.
  The overview lists the five largest positions. All holdings shows the complete list.
- Received is the phone's last successful fetch. Snapshot created is the publisher's clock.
  Last successful check is the worker heartbeat. A snapshot or heartbeat older than 90 seconds
  is marked stale or overdue. A worker can report retrying even while the viewer is online.
- An offline page cannot determine why the laptop is unavailable. The wake estimate uses
  the next scheduled NYSE opening minus 30 minutes. Times use the viewing device's timezone.
- Worker holdings are valued at recorded IEX bids before fees. Bid times over 60 seconds old
  are labeled saved. A missing valid bid after the fill makes the group and total P&L unavailable.
  The strategy view combines cost and P&L, and keeps share counts separate by ticker.
- Alerts are historical events, including rejections and unconfirmed orders. They can have
  been resolved by later events. Check the original local dashboard for definitive details.

## Requirements for a future HTTP proxy deployment

Keep the laptop's incoming block on throughout offline review. The staged TCP 443 grant is
a network permission for a port. It cannot enforce read-only behavior or restrict HTTP paths.

- Install only `viewer.py`, `guard.py`, `contract.py` and `web/` from `src/quantlab/monitor/` into a
  separate read-only deployment directory outside the trading checkout. The real viewer
  takes `-I -S -B` and requires `--folder` (absolute monitor directory), `--hostname`
  (exact private Serve hostname) and `--login` (approved Tailscale login). Never use demo mode
  as a proxy target. It accepts no private snapshot.
- Run the viewer under the dedicated local Windows account `QuantLabMonitor` with no admin
  privileges, no trading credentials,
  no access to the project, database or secrets and read-only access to the snapshot directory.
  Protect replacement files through inheritable folder permissions. Block outbound connections
  including the local dashboard for this identity using an enforced isolation boundary.
  Test those denials under the actual identity. Python isolation flags only control startup imports
  and bytecode. The application cannot confer OS isolation on itself.
- A synthetic, schema-valid snapshot must exist before testing the production launch.
  The launch checks effective Windows access using OPEN_EXISTING handles without modifying
  files. It requires the viewer to be unable to list the checkout and var directories, and
  unable to change those directories, the viewer installation or its snapshot. The credential
  environment check looks for APCA_ and ALPACA_ variable names. A username and a non-elevated
  token do not prove group membership. Verify the account and all inherited permissions.
- Verify with invented data first. Use a dedicated private HTTPS origin and only proxy to
  the viewer through [Tailscale Serve](https://tailscale.com/docs/features/tailscale-serve).
  Confirm the actual Host and Serve identity headers, which local programs can imitate.
  Only trusted programs should run on the laptop. Never publish port 8765, the database,
  a directory, or a public Funnel. Verify the iPhone-specific policy and absence of other
  HTTPS listeners, forwarding and LAN exposure. Shared administrators can edit Tailscale policy.
- Opening inbound traffic is a separate decision after review. Test the proxy with a fictional
  snapshot first. Check installation in Safari, missing identity, offline launch, expiration and
  rejection of all write requests. Recheck restrictions after sleep and wake. Leave the incoming
  block on if any check is inconclusive. The phone must never keep the dashboard session alive.

## Phase 4 review of the development HTTP listener (historical)

**Release decision — keep incoming access blocked.** Local application checks passed against
invented holdings. No protected files, broker APIs or real dashboard actions were used.

| Boundary | Evidence | Still required before release |
|---|---|---|
| Network | One device-specific TCP 443 grant, incoming block enabled, no Serve mapping, dashboard on loopback | Verify the private HTTPS proxy with fictional data, app identity and independent LAN restrictions |
| Viewer | The ordinary laptop login was refused. The Windows permission probe detected a writable test file. The isolated handler opened only the fixture for reading. | Check a dedicated account with the actual deployment ACLs, including every replaced snapshot, denied project and credential access, and independent outbound restrictions |
| Request handling | Fixed paths, GET/HEAD, origin and identity checks, no trading imports, no forwarding. Rejected writes, invalid snapshots and links return empty responses. | Review production HTTP termination and proxy headers. Local programs can imitate the Serve identity headers. |
| Client | Dark/light and mobile layouts checked in a desktop browser at phone width. Tests check cached paths, background clearing and local-only theme selection. | Verify real Safari and Home Screen behavior, loss of access, and wake/reconnect |

The [Python audit hook](https://docs.python.org/3/library/sys.html#sys.addaudithook) catches
accidental operations in the standalone process. A compromised interpreter could bypass it.
Python [warns against production use of http.server](https://docs.python.org/3/library/http.server.html).
Before publication, replace the development HTTP listener with a production server and
repeat the request and isolation checks. Never expose the development listener directly.
The UI has no control routes. The shared Tailscale owner can still edit VPN settings outside
the app. A successful synthetic review does not certify the live Windows or iOS environment.

## Local checks

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests\paper -p test_monitor.py
node --test tests\paper\monitor.test.cjs
~~~
