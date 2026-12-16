# Archived experiments

[Archive](../README.md) · [Experiment log](../../docs/QUANTLAB_EXPERIMENT_LOG.md)

## Fast-entry holdout, January to April 2026

The confirmed breakout lost $45.43 and the opening EMA lost $70.97 after modeled costs on consolidated quotes across 62 held-out sessions. Neither justified paper deployment in this study. Keep the replay for comparisons of quote feeds, fills and costs.

[Report](../../docs/research/FAST_ENTRY_HOLDOUT.md) · [Replay](../../scripts/replays/fast_entry_holdout.py) · [Local results](../../var/experiments/fast-entry-2026-jan-apr/)

## Intraday reclaim, May 2026

The original rule produced no trades. The revised rule lost money at all three tested sizes. The [report](../../docs/research/INTRADAY_RECLAIM.md) also covers June validation. The [replay](../../scripts/replays/replay_intraday_reclaim.py) remains available.

The [dated May folder](../../var/experiments/intraday-reclaim-2026-05-01_2026-05-31/) is the retained copy. Use `iex/original/` and `sip/original/` for the original rule. Both ledgers and the bars matched the superseded `intraday-reclaim-2026-may` folder byte for byte. All 60 daily rows per feed matched on the original columns. The dated copy adds the `through` timestamp.

## Legacy paper audit, cycle 006, December 14, 2026

The review separated Friday overnight from all-night exposure and evaluated the fixed profit target and Range Leaders. See the [retirement decisions](../strategies/README.md) before reusing those rules. The audit inputs and trades remain in place because later research, including [cycle 013](../../scripts/experiments/opportunity_013.py), reads them.

[Audit script](../../scripts/experiments/legacy_audit_006.py) · [Local comparison](../../var/experiments/ql-cycle-006/summary.csv) · [Regression tests](../../tests/experiments/test_legacy_audit_006.py)
