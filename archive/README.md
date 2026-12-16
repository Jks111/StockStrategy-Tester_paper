# QuantLab archive

[Completed and rejected experiments](experiments/README.md) · [Retired paper strategies](strategies/README.md) · [Project map](../docs/PROJECT_STRUCTURE.md)

Use this archive to find the last decision on an idea before revisiting it. The entries link to the original evidence and any code that still has callers. The paper worker gets its configuration from the application, independently of these records.

## Adding an entry

1. Choose `experiments/` for a study or variant and `strategies/` for an old paper rule. Record the date, experiment or strategy ID, reason for retirement, evidence and any remaining dependencies.
2. Link to the [experiment log](../docs/QUANTLAB_EXPERIMENT_LOG.md), report and reproducible script. Preserve the original experiment and run IDs.
3. If a standalone file has no callers, a dated folder such as `experiments/YYYY-MM-DD-study-name/` can hold it. Check the registry, historical replays, dashboard jobs, paper preparation, exits and tests first. Keep imported modules at their working paths.
4. Keep account data, private exports, datasets and generated results in the local `var/` tree. Use links for local evidence that may be absent from another checkout.

When revisiting an idea, link the new trial to its earlier entry and identify what changed. Previously inspected periods remain exploratory.
