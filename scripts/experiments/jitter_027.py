"""027. Uncached replication and matched daily timing jitter on independent schedules."""

import numpy as np
import pandas as pd
import timing_027 as sim


class DailyTiming(sim.Replay):
    def allocate(self):
        self.start = self.schedule[self.i]
        super().allocate()


def run():
    m, _ = sim.load()
    rows = []
    rng = np.random.default_rng(27028)
    for k in range(-2, 10):
        schedule = (
            [0 if k == -2 else 10] * len(m.dates)
            if k < 0
            else rng.integers(20, size=len(m.dates)).tolist()
        )
        for label in sim.LABELS:
            replay = DailyTiming(m, label, "base", 0)
            replay.schedule = schedule
            d, t, o = replay.run()
            for year in ("2025", "2026", "all"):
                rows.append(dict(label=label, trial=k, **sim.base.metrics(d, t, o, year)))
        print("Schedule", k, flush=True)
    raw = pd.DataFrame(rows).to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
    sim.signals.events.store(sim.OUT / "jitter.csv", raw)


if __name__ == "__main__":
    run()
