# QuantLab workspace

The layout changed on 2026-12-15. If an earlier chat uses a flat script, test or document path, consult [the project map](docs/PROJECT_STRUCTURE.md) before recreating a file. Run commands from the repository root.

- Application code lives in `src/quantlab/`. Registered strategies belong in `src/quantlab/strategies/`.
- Use `scripts/experiments/` for numbered studies, `scripts/replays/` for historical replays and `scripts/evidence/` for forward studies and profile backtests. Keep the matching HTML templates beside the study.
- The worker and dashboard call files directly under `scripts/`. The insider planner and weekly seed also import numbered studies. Check callers before moving or editing those dependencies.
- Check [archive/experiments](archive/experiments/README.md) and [archive/strategies](archive/strategies/README.md) before revisiting retired ideas. Follow the [archive guide](archive/README.md) when recording a retirement. Exit-only and retired intraday modules still support reconciliation and replays.
- For a research cycle, read [the experiment log](docs/QUANTLAB_EXPERIMENT_LOG.md) and review saved trials first. Follow its current mandate and append evidence, rejected variants and next decisions. Keep research in simulation unless the user authorizes a paper change.
- For worker tasks, start with [the worker guide](docs/PAPER_WORKER_GUIDE.md). Preserve running services, orders, capital settings and deployments unless the user asks to change them. Keep local credentials in `.env` and preserve `var/`, including the database and dated plans.
- Run `.\.venv\Scripts\python.exe -B -m unittest discover -s tests` for the full suite. Use `.\.venv\Scripts\ruff.exe check scripts tests` for script and test lint. The sample sweep writes to the configured database.
- After each stable update, run the relevant checks, review the staged diff, commit the verified changes and push to the current branch's GitHub upstream (normally `origin/dev`). Confirm the remote commit and report it. Keep unrelated work, credentials, local data and account exports out of commits. Preserve concurrent changes and never force-push. If checks or publishing fail, report what remains unpushed.
