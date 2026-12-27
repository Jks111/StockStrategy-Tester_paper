# QuantLab Monitor

The monitor is an optional paper portfolio viewer. The normal QuantLab launch does not start
an exporter or a viewer. The changes do not reconfigure Tailscale, the firewall or power management.

## Preview with fictional data

From the checkout on Windows, run the following command and open
[the loopback demo](http://127.0.0.1:18765/) on the same laptop. Ctrl+C ends the preview.

~~~powershell
.\.venv\Scripts\python.exe -I -S -B src\quantlab\monitor\viewer.py --demo
~~~

Demo mode rejects a snapshot directory, login and Serve hostname. The fixture clock advances
with each refresh. No API connection, Alpaca account, dashboard or running worker is needed.

## Data flow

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
   Last values may remain in the open page's memory with an offline warning. Storage eviction
   can remove the shell. Protect the unlocked device and app switcher like other financial apps.

## How to read the screen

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

## Before any phone access

Keep the laptop's incoming block on throughout offline review. The staged TCP 443 grant is
a network permission for a port. It cannot enforce read-only behavior or restrict HTTP paths.

- Install only `viewer.py`, `contract.py` and `web/` from `src/quantlab/monitor/` into a
  separate read-only deployment directory outside the trading checkout. The real viewer
  takes `-I -S -B` and requires `--folder` (absolute monitor directory), `--hostname`
  (exact private Serve hostname) and `--login` (approved Tailscale login). Never use demo mode
  as a proxy target. It accepts no private snapshot.
- Run the viewer under a dedicated non-administrator identity with no trading credentials,
  no access to the project, database or secrets and read-only access to the snapshot directory.
  Protect replacement files through inheritable folder permissions. Block outbound connections
  including the local dashboard for this identity using an enforced isolation boundary.
  Test those denials under the actual identity. Python isolation flags only control startup imports
  and bytecode. The application cannot confer OS isolation on itself.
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

## Local checks

~~~powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests\paper -p test_monitor.py
node --test tests\paper\monitor.test.cjs
~~~
