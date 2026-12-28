# QuantLab project map

[Start QuantLab](../README.md) · [Paper worker guide](PAPER_WORKER_GUIDE.md) · [Experiment log](QUANTLAB_EXPERIMENT_LOG.md)

## Where to work

| Task | Start here | Related tests |
| --- | --- | --- |
| Coordinate desktop and laptop changes | [Development workflow](DEVELOPMENT.md) and [coordination tool](../scripts/coordinate.py) | [Two-clone tests](../tests/test_coordination.py) |
| Change a strategy or register one | [Strategy modules](../src/quantlab/strategies/) and [registry](../src/quantlab/strategies/__init__.py) | [Strategies](../tests/strategies/) |
| Check backtest execution or saved results | [Engine](../src/quantlab/engine.py), [jobs](../src/quantlab/jobs.py), [storage](../src/quantlab/storage.py) | [Core tests](../tests/) |
| Change the dashboard or API | [Dashboard](../src/quantlab/ui/) and [server](../src/quantlab/server.py) | [HTTP tests](../tests/test_http.py) |
| Trace paper decisions | [Paper worker](../src/quantlab/paper_worker.py), [basket](../src/quantlab/paper_basket.py) and the `worker_*.py` modules | [Paper tests](../tests/paper/) |
| Compare weekly entries in simulation | [Data observer](../src/quantlab/weekly_watch.py) and [simulated orders](../src/quantlab/weekly_trial.py) | [Observation tests](../tests/paper/test_weekly_observation.py) and [offline replay](../scripts/replays/weekly_observation_check.py) |
| Follow A(2.5×) + C in shadow mode | [Delayed observer](../src/quantlab/ac_watch.py), [sizing](../src/quantlab/ac_model.py), [calendar](../src/quantlab/ac_calendar.py), [market data](../src/quantlab/ac_data.py) and [signals](../src/quantlab/ac_signals.py) | [Shadow tests](../tests/paper/test_ac_shadow.py) and [local seed](../scripts/seed_ac_shadow.py) |
| Check an import or a public filing | [Data providers](../src/quantlab/data/), [collectors](../scripts/) and [evidence studies](../scripts/evidence/) | [Evidence tests](../tests/evidence/) |
| Reproduce a study | [Experiment log](QUANTLAB_EXPERIMENT_LOG.md), [numbered studies](../scripts/experiments/) and [historical replays](../scripts/replays/) | [Experiment tests](../tests/experiments/) and [strategy tests](../tests/strategies/) |
| Revisit an old idea | [Archived experiments](../archive/experiments/README.md) and [retired paper strategies](../archive/strategies/README.md) | [Archive conventions](../archive/README.md) |

## Paths used by older chats

The December 15, 2026 reorganization kept filenames and experiment IDs intact. In older commands, insert the folder from the table. Paths below start at the repository root.

| Previous location or filename | Current location |
| --- | --- |
| Numbered files in `scripts/`, their HTML templates and `weekly_entry_replay.py` | [scripts/experiments/](../scripts/experiments/) |
| `scripts/replay_*.py`, `evaluate_range_leaders.py`, `fast_entry_holdout.py`, `freeze_spy_timing.py`, `reprice_october_breakouts.py`, `scan_sideways.py`, `september_breakout_baskets.py`, `test_breakout_entry_filter.py` | [scripts/replays/](../scripts/replays/) |
| `scripts/forward_*_test.py` and `backtest_company_profiles.py` | [scripts/evidence/](../scripts/evidence/) |
| Numbered `tests/test_*_NNN.py` files | [tests/experiments/](../tests/experiments/) |
| `tests/test_worker_*.py` and `test_paper_*.py` | [tests/paper/](../tests/paper/) |
| Company, contract, Dataroma, forward study and portfolio insider tests | [tests/evidence/](../tests/evidence/) |
| Strategy, factor and quote replay tests | [tests/strategies/](../tests/strategies/) |
| `RESEARCH_PLATFORM_PLAN.md` and `docs/DAY_TRADING_WORKER_PLAN.md` | [docs/plans/](plans/) |
| Design, validation and database notes under `docs/` | [docs/engineering/](engineering/) |
| Strategy audits and study reports under `docs/` | [docs/research/](research/) |

For example, the former `scripts/opportunity_013.py` is now [scripts/experiments/opportunity_013.py](../scripts/experiments/opportunity_013.py). Run research scripts by file path from the project root. For a test by filename, discovery still searches all test folders.

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_opportunity_013.py"
```

## Paths used by the running app

The [weekly adaptive strategy](../src/quantlab/strategies/weekly_adaptive.py) and [cycle 003](../scripts/experiments/peer_network_003.py) share peer and lag calculations. The [regression tests](../tests/experiments/test_shared_signals.py) preserve the earlier picks and scores. Research-only customer data stays in cycle 003.

The current paper portfolio uses `shared_budget` and `strategy_sizing` in [paper_basket.py](../src/quantlab/paper_basket.py). The former equal-sleeve rules live in [legacy_sizing.py](../src/quantlab/legacy_sizing.py). Saved replays can still import `entry_sizing` and `released_budget` from `paper_basket`.

[Start QuantLab.cmd](<../Start QuantLab.cmd>) and [run.py](../run.py) remain at the root. The [research refresh](../src/quantlab/research_refresh.py) launches `scripts/collect_*.py`. The [insider worker](../src/quantlab/worker_insiders.py) calls these three scripts in order.

1. [Collect public filings](../scripts/collect_portfolio_insiders.py)
2. [Prepare a dated plan](../scripts/prepare_insider_portfolio.py)
3. [Rebuild the comparison portfolios](../scripts/insider_shadows.py)

The planner imports cycles 010 and 011. The [weekly seed](../scripts/seed_weekly_adaptive.py) imports cycles 002, 004 and 005. Changes to these studies can affect paper preparation. [Sample verification](../scripts/verify_sample.py) writes to the configured research database.

Keep generated data in `var/`. The database is `var/research.sqlite`, market files live in `var/market/`, saved app runs in `var/runs/` and study outputs in `var/experiments/`. The weekly and insider paper plans use `var/weekly-paper/` and `var/portfolio-insiders/`. These local files and `.env` stay outside Git.

## Document index

- **Engineering** · [Storage](engineering/DATABASE.md) · [Interface](engineering/DESIGN.md) · [Verification record](engineering/VALIDATION.md)
- **Research** · [Strategy audit](research/STRATEGY_AUDIT.md) · [Forward contracts](research/FORWARD_CONTRACT_TEST.md) · [Fast entry](research/FAST_ENTRY_HOLDOUT.md) · [Intraday patterns](research/INTRADAY_PATTERN_RESEARCH.md) · [Intraday reclaim](research/INTRADAY_RECLAIM.md) · [Sideways ranges](research/SIDEWAYS_RANGE.md)
- **Plans** · [Research platform](plans/RESEARCH_PLATFORM_PLAN.md) · [Day trading worker](plans/DAY_TRADING_WORKER_PLAN.md)
