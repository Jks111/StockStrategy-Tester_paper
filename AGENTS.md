# QuantLab workspace

## Branch and release policy

- **Development on both PCs** — The desktop and laptop each use `dev` tracking `origin/dev`. Both can develop, test, commit and push. On the laptop use a [separate development clone](docs/PAPER_WORKER_GUIDE.md#development-on-both-pcs). Never develop in the running worker's checkout.
- **Coordinate concurrent work** — Check the branch, upstream and local changes, then fetch `origin/dev` before editing and again before publishing. Fast-forward a clean, behind-only branch. If the other PC pushed meanwhile, preserve both sets of changes, integrate them locally and rerun affected checks. Never discard changes or force-push.
- After each stable development update, run the relevant checks, review the staged diff, commit the verified changes and push to `origin/dev`. Confirm the remote commit and report it. If checks or publishing fail, report what remains unpushed. Keep unrelated work, credentials, local data and account exports out of commits.
- **Laptop paper checkout** — Run the released app and paper worker from `main` tracking `origin/main`. Update this checkout only from `origin/main`. Follow the [laptop update guidance](docs/PAPER_WORKER_GUIDE.md#branches-and-releases).
- **Merge `dev` into `main` only when the user explicitly requests that release.** This includes fast-forwards and direct pushes of development commits to `main`. Approval applies to one release. Passing tests, publishing to `dev` or updating the laptop never authorizes a merge. A merge alone does not authorize deployment or a worker restart.

## Where the worker runs

Only the laptop's paper checkout on `main` is authorized to run the Alpaca paper worker. Its local ledger is the source of truth for strategy ownership. Both development checkouts are simulation-only.

- Check `git config --local --get quantlab.machineRole` before worker tasks. On a `development` checkout, never start or restart either worker, run a trading cycle against Alpaca, or submit, change or cancel orders. Use simulations, mock brokers and isolated test databases. Local credentials and old plans do not imply permission to trade.
- An unset role is normal on a fresh clone. Default to development-only unless the user has identified this specific checkout as the laptop's paper installation. Verify the path, branch and role. A request to test or restart the app does not authorize starting a worker.
- Preserve development mode in both `dev` clones. Never copy or enable paper permission there, even on the laptop. For paper upgrades, read [the host setup](docs/PAPER_WORKER_GUIDE.md#enable-the-dedicated-laptop) before restarting.
- Give each checkout its own `.venv`, `var/`, local configuration and dashboard port. Never share or replace the paper ledger or plans with a development copy. See [the worker guide](docs/PAPER_WORKER_GUIDE.md#one-computer-per-paper-account) for recovery after an accidental overlap.

## Project conventions

The layout changed on 2026-12-15. If an earlier chat uses a flat script, test or document path, consult [the project map](docs/PROJECT_STRUCTURE.md) before recreating a file. Run commands from the repository root.

- Application code lives in `src/quantlab/`. Registered strategies belong in `src/quantlab/strategies/`.
- Use `scripts/experiments/` for numbered studies, `scripts/replays/` for historical replays and `scripts/evidence/` for forward studies and profile backtests. Keep the matching HTML templates beside the study.
- The worker and dashboard call files directly under `scripts/`. The insider planner and weekly seed also import numbered studies. Check callers before moving or editing those dependencies.
- Check [archive/experiments](archive/experiments/README.md) and [archive/strategies](archive/strategies/README.md) before revisiting retired ideas. Follow the [archive guide](archive/README.md) when recording a retirement. Exit-only and retired intraday modules still support reconciliation and replays.
- For a research cycle, read [the experiment log](docs/QUANTLAB_EXPERIMENT_LOG.md) and review saved trials first. Follow its current mandate and append evidence, rejected variants and next decisions. Keep research in simulation unless the user authorizes a paper change.
- For worker tasks, start with [the worker guide](docs/PAPER_WORKER_GUIDE.md). Preserve running services, orders, capital settings and deployments unless the user asks to change them. Keep local credentials in `.env` and preserve `var/`, including the database and dated plans.
- Run `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` for the full suite. Use `.\.venv\Scripts\ruff.exe check scripts tests` for script and test lint. The sample sweep writes to the configured database.
