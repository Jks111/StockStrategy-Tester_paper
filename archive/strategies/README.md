# Retired paper strategies

[Archive](../README.md) · [Paper worker guide](../../docs/PAPER_WORKER_GUIDE.md) · [Cycle 006 evidence](../experiments/README.md)

## Exit-only rules, December 14, 2026

The [paper basket](../../src/quantlab/paper_basket.py) lists these IDs in `EXIT_ONLY`. New automatic entries were paused. Keep their modules available for existing positions, saved runs and historical simulations.

| Strategy and source | Reason for the decision |
| --- | --- |
| [overnight](../../src/quantlab/strategies/overnight.py) | Modeled costs outweighed the gains. The separate [Friday rule](../../src/quantlab/strategies/overnight_weekend.py) remains distinct. |
| [profit_target](../../src/quantlab/strategies/profit_target.py) | Large stop losses outweighed frequent small wins. |
| [range_leaders](../../src/quantlab/strategies/range_leaders.py) | The strategy lagged its watchlist comparison and lost money in the 2026 replay. |

## Retired intraday rules, reviewed December 15, 2026

The worker still checks for outstanding orders and holdings under `RETIRED_INTRADAY`. The [registry](../../src/quantlab/strategies/__init__.py) also uses these rules for research.

| Source | Strategy IDs |
| --- | --- |
| [Opening EMA](../../src/quantlab/strategies/opening_ema.py) | `opening_ema` |
| [Day patterns](../../src/quantlab/strategies/day_patterns.py) | `failed_breakdown`, `quiet_pullback`, `compression_break` |
| [Trailing exits](../../src/quantlab/strategies/opening_ema_trailing.py) | `opening_ema_trailing`, `opening_ema_atr_trailing` |
| [Fast dollar exit](../../src/quantlab/strategies/fast_dollar_exit.py) | `fast_dollar_exit` |

For historical context, see [intraday pattern research](../../docs/research/INTRADAY_PATTERN_RESEARCH.md) and the [quote holdout](../../docs/research/FAST_ENTRY_HOLDOUT.md). A paper retirement is specific to automatic entries. Preserve the original IDs when interpreting old orders.
