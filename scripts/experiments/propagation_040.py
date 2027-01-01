"""040. Offline portfolio replay of five propagation ideas against 032."""

import hashlib
import json
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import capital_030 as reserve
import numpy as np
import pandas as pd
import propagation_inputs_040 as inputs

study = inputs.old.study
prior = study.prior
OUT = inputs.OUT


def wait_for(paths):
    if "--wait" in sys.argv:
        for _ in range(240):
            if all(p.is_file() for p in paths):
                return
            time.sleep(5)
    missing = [p.name for p in paths if not p.is_file()]
    if missing:
        raise FileNotFoundError(missing[:3])


def prepare(m):
    wait_for([OUT / "windows.csv"])
    hashes = json.loads((OUT / "inputs.json").read_text())
    for extra, fn in [(False, inputs.jobs), (True, inputs.extra_jobs)]:
        frame, cache = inputs.quote_plan(extra)
        wait_for([cache / f"{day}-{side}.json.gz" for day, side, _, _ in fn(frame)])
        digest, counts = prior.base.prior.load_books(m, frame, cache, fn)
        hashes[cache.name + "040"] = dict(sha256=digest, updates=counts)
    hashes["bars040"] = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((OUT / "bars").glob("*.json"))
    }
    hashes["calendar_tip"] = inputs.src.cal.TIP
    (OUT / "inputs.json").write_text(json.dumps(hashes, indent=2))
    loc = {day: i for i, day in enumerate(m.dates)}
    m.proposals40 = defaultdict(list)
    tab = pd.read_csv(OUT / "windows.csv")
    assert set(tab.rule) == set("ABCDE") | {"plain"}
    assert (
        (tab.history_end < tab.signal).all()
        and (tab.signal <= tab.day).all()
        and (tab.day <= tab.exit).all()
    )
    for r in tab.itertuples():
        assert pd.Timestamp(r.release) <= inputs.events.session(r.signal)[0] - pd.Timedelta(
            minutes=15
        )
        assert (r.day, "refresh" if r.minute == 30 else "noon", r.symbol) in m.bidask
        assert (r.exit, "sell", r.symbol) in m.bidask
        m.proposals40[loc[r.day]].append((r, loc[r.exit]))
    print("proposals", tab.groupby("rule").size().to_dict(), flush=True)


def select(label, rows):
    if label == "control":
        return []
    choices = [
        (r, j) for r, j in rows if (r.rule == label if label == "plain" else r.rule in label)
    ]
    # Limit a symbol to one attempt per day even if a different rule wants it later.
    seen = set()
    out = []
    for r, j in sorted(choices, key=lambda p: (p[0].minute, p[0].rule, p[0].signal, p[0].symbol)):
        if r.symbol not in seen:
            out.append((r, j))
            seen.add(r.symbol)
    return out


class Trial(prior.Trial):
    def __init__(self, m, label, case, schedule):
        super().__init__(m, "control", case, schedule)
        self.variant = label

    def allocate(self):
        super().allocate()
        proposals = select(self.variant, self.m.proposals40[self.i])
        if not proposals:
            return
        sec = self.schedule[self.i]
        for minute, window in [(30, "refresh"), (150, "noon")]:
            batch = [(r, j) for r, j in proposals if r.minute == minute]
            if not batch:
                continue
            # Earlier orders have filled or expired. Retain simultaneous reservations.
            self.context()
            self.event_cap = 7500
            for r, j in batch:
                s = r.symbol
                room = 6500 - sum(t.amount for t in self.shadow)
                if room < 150:
                    break
                if (
                    s in self.blocked
                    or self.sector(s) == "other"
                    or not np.isfinite(self.m.opens[s][self.i])
                ):
                    self.log("rotation", s, "blocked", rule=r.rule, mode30="propagation")
                    continue
                q = reserve.old.observation(
                    self.m.bidask[self.day, window, s], self.m.raw_open.get((self.day, s)), sec
                )
                if not q:
                    self.log("rotation", s, "no_signal", rule=r.rule, mode30="propagation")
                    continue
                self.offset = sec
                sent = self.single(
                    "rotation",
                    s,
                    prior.base.ex.tick(min(600, room)),
                    j,
                    minute,
                    self.m.minutes[j] - 15,
                    q[3],
                    event_window=window,
                )
                self.offset = 0
                order = self.orders[-1]
                order.update(rule=r.rule, mode30="propagation", signal=r.signal, source=r.source)
                if sent and order["status"] == "filled":
                    self.origins[self.i, s] = 2


def plain(m):
    rows = []
    curves = {"day": m.dates}
    for case in ("base", "slow", "strict", "double"):
        for second in (0, 5, 10, 15):
            trial = Trial(m, "plain", case, [second] * len(m.days))
            d, t, o = trial.run()
            for year in ("2025", "2026", "all"):
                rows.append(dict(case=case, second=second, **prior.base.metrics(d, t, o, year)))
            if case == "base":
                curves[f"plain/{second}"] = d.equity.to_numpy()
            if case == "base" and second == 0:
                t.to_csv(OUT / "trades-plain.csv", index=False)
                o.to_csv(OUT / "orders-plain.csv", index=False)
    frame = pd.DataFrame(rows)
    assert frame.fallback.max() == 0
    if "--plain-only" in sys.argv:
        pd.testing.assert_frame_equal(
            pd.read_csv(OUT / "plain.csv", dtype={"period": str}), frame, rtol=0, atol=1e-6
        )
    pd.DataFrame(curves).to_csv(OUT / "plain_daily.csv", index=False)
    frame.to_csv(OUT / "plain.csv", index=False)


def compare_plain():
    equity = pd.read_csv(OUT / "daily.csv", index_col="day", parse_dates=True)
    other = pd.read_csv(OUT / "plain_daily.csv", index_col="day", parse_dates=True)
    assert equity.index.equals(other.index) and len(other) == 488
    equity = equity.join(other)
    delta = equity.diff()
    delta.iloc[0] = equity.iloc[0] - 10000
    weekly = delta.groupby(equity.index.to_period("W-FRI")).sum()
    n = len(weekly)
    rng = np.random.default_rng(3801)
    start = rng.integers(n, size=(10000, (n + 3) // 4))
    idx = ((start[:, :, None] + np.arange(4)) % n).reshape(len(start), -1)[:, :n]
    weights = np.array([np.bincount(b, minlength=n) for b in idx])
    stats = prior.paired(weekly, weights, "plain")
    ref = pd.read_csv(OUT / "paths.csv").query("label=='control' and period=='all'")
    peer = pd.read_csv(OUT / "plain.csv").query("period=='all'")
    for case, group in peer.groupby("case"):
        baseline = ref[ref.case == case].set_index("second")
        stats[case] = (group.set_index("second").net - baseline.net).median()
    pd.DataFrame([stats]).to_csv(OUT / "plain_stress.csv", index=False)
    print("simple peer", stats)


def verify_inputs():
    # The historical snapshots are immutable. Never combine older runs with
    # a revised tape or changed candidate universe.
    expected = {
        "inputs.json": "29f1fcdf8f649a45be66b20de7b254d26095c9c9249174d524f39a2c4c97a4c5",
        "windows.csv": "f166f28160494c581c764f615ef88490d67cf69987256388fe2e3b3c353fa72e",
        "plans.csv": "6b81340974ff97e26c0a8cb9c3e614db89120c500561dc0cf4ad42278bc5fef4",
        "beats.csv": "7d1ae9406a04341c4d1bec77745c4829556bb433f321cd5f350f6ec7b51d4cdd",
        "volume.csv": "a0a2964c9fa187991ed63ea94909f4ab0ebfbd61befdfe67bfc495083a746043",
        "intraday.csv": "6cd21c4c7a65db4a7e78da39ead287d19779390687febd7ef471e99a06c397e6",
    }
    for name, digest in expected.items():
        assert hashlib.sha256((OUT / name).read_bytes()).hexdigest() == digest, name


def main():
    platform.uname()
    assert __debug__ and sys.dont_write_bytecode
    assert (Path.cwd() / ".quantlab-mode").read_text().strip() == "development"
    prior.safety.OUT = OUT
    sys.addaudithook(prior.safety.guard)
    with (
        patch.object(prior, "OUT", OUT),
        patch.object(prior, "Trial", Trial),
        patch.object(study, "OUT", OUT),
    ):
        if "--report" not in sys.argv:
            m = prior.prepare()
            prepare(m)
            verify_inputs()
            if "--plain-only" not in sys.argv:
                prior.collect(m)
            plain(m)
        verify_inputs()
        compare_plain()
        study.summarize()
        manifest = OUT / "manifest.json"
        hashes = json.loads(manifest.read_text())
        hashes.pop("037/trades-control.csv", None)
        for script in (Path(__file__), Path(inputs.__file__)):
            hashes[script.name] = hashlib.sha256(script.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(hashes, indent=2))


if __name__ == "__main__":
    main()
