"""027. Supplemental timing factorial. Reuse 026 entirely outside event selection."""

import hashlib
import itertools
import json
from collections import defaultdict, deque
from functools import lru_cache
from unittest.mock import patch

import brokers_026 as base
import numpy as np
import pandas as pd
import signals_027 as signals

OUT = signals.OUT
FEATURES = "dbd66f066e7ef3b68f071faca8149ea15cf05456cebfdfbb9388f2dc7c90e39c"
CONTROLS = {"control": "BD", "legacy": "", "calendar": "P", "flat": "BD"}
VARIANTS = ["".join(c) for n in range(1, 6) for c in itertools.combinations("ABCDE", n)]
LABELS = list(CONTROLS) + VARIANTS
CASES = {
    "base": range(20),
    "slow": range(0, 20, 5),
    "strict": range(0, 20, 5),
    "double": range(0, 20, 5),
}


@lru_cache(maxsize=250000)
def observation(book, opening, sec):
    q = book.at(sec, 5)
    if not q or not opening or not np.isfinite(opening):
        return None
    bid, ask = q
    spread = (ask - bid) / ask
    if spread > 0.002 or not opening * 0.99 <= ask <= opening * 1.01:
        return None
    depth = book.size[book.t.searchsorted(sec, side="right") - 1] * ask
    return ask, spread, depth, base.ex.tick(min(ask * 1.0005, opening * 1.01))


@lru_cache(maxsize=150000)
def entry(book, opening, start, monitor):
    recent = deque(maxlen=3)
    for sec in range(start, 56 if monitor else start + 1):
        q = observation(book, opening, sec)
        if not q or (monitor and q[2] < 1000):
            recent.clear()
            continue
        recent.append(q[0])
        if not monitor or (len(recent) == 3 and max(recent) <= min(recent) * 1.001):
            return sec, q[1], q[3]
    return None


def utility(history):
    return sum(r + 0.5 * min(r, 0) for r in history) / (10 + len(history))


def target(flags, feature, edge):
    votes = int(np.sign(edge)) if "E" in flags else 0
    if feature:
        if "B" in flags:
            votes += feature.environment
        if "C" in flags and feature.insider:
            votes += 1 if feature.conviction >= 2 else -int(feature.only_insider)
        if "D" in flags:
            votes += feature.surprise
    return 750 + 250 * max(-1, min(1, votes))


class Replay(base.Replay):
    def __init__(self, m, label, case, start):
        super().__init__(m, base.BROKERS[0], True, case)
        self.label, self.start = label, start
        self.flags = "" if label in CONTROLS else label
        self.history = defaultdict(lambda: deque(maxlen=30))
        self.cursor = 0
        self.rules = {}

    def comparison(self):
        while self.cursor < len(self.trades):
            trade = self.trades[self.cursor]
            if trade["exit"] >= self.day:
                break
            key = trade["arm"]
            if key == "rotation":
                key = "event_" + self.rules[trade["entry"], trade["symbol"]]
            self.history[key].append(trade["net"] / trade["amount"])
            self.cursor += 1
        arms = {t.arm for t in self.live if t.arm in base.WEEK | base.ref.POOL}
        return sum(utility(self.history[a]) for a in sorted(arms)) / max(1, len(arms))

    def allocate(self):
        m, i = self.m, self.i
        self.reset_shadow()
        sectors = {self.sector(t.ticker) for t in self.live if t.arm == "rotation"}
        occupied = self.closed | {t.ticker for t in self.live}
        if self.pending:
            occupied.add(self.pending[1])
        hurdle = self.comparison() if "E" in self.flags else 0
        choices = []
        plans = m.plans27[CONTROLS.get(self.label, "BD")][i]
        for rank, (r, j, _) in enumerate(plans):
            s = r.symbol
            sector = self.sector(s)
            if s in occupied or sector == "other" or sector in sectors or len(sectors) >= 4:
                continue
            info = entry(
                m.bidask[self.day, "buy", s],
                m.raw_open.get((self.day, s)),
                self.start,
                "A" in self.flags,
            )
            if info is None:
                self.log("rotation", s, "no_signal")
                continue
            sec, spread, limit = info
            edge = (
                utility(self.history["event_" + r.rule]) - spread - hurdle
                if "E" in self.flags
                else 0
            )
            feature = (
                m.features27[self.day, s] if r.rule.startswith("new_") and self.flags else None
            )
            size = 1000 if self.label == "flat" else target(self.flags, feature, edge)
            choices.append((sec, -edge, rank, s, j, size, limit, r.rule))
        # Never rank a later opportunity ahead of an earlier one. Outstanding
        # requests reserve cash and sector capacity through the common expiry.
        for sec, _, _, s, j, size, limit, rule in sorted(choices):
            sector = self.sector(s)
            if s in occupied or sector in sectors or len(sectors) >= 4:
                continue
            self.offset = sec
            sent = self.single("rotation", s, size, j, 16, m.minutes[j] - 15, limit)
            self.offset = 0
            if sent:
                self.rules[self.day, s] = rule
                sectors.add(sector)
                occupied.add(s)


def load():
    frame = pd.read_csv(signals.check(OUT / "features.csv", FEATURES))
    m, hashes = base.load()
    m.features27 = {(r.day, r.symbol): r for r in frame.itertuples()}
    m.plans27 = {
        key: [
            base.prev.rank_plans(m.events24[i], m.events25[i], key, set())
            for i in range(len(m.dates))
        ]
        for key in sorted(set(CONTROLS.values()))
    }
    return m, hashes


def check_control(metrics):
    saved = (
        pd.read_csv(base.OUT / "summary.csv")
        .query("portfolio=='BD' and case=='base' and broker=='Alpaca'")
        .set_index("period")
    )
    for row in metrics:
        for k, v in row.items():
            if k != "period":
                assert abs(saved.loc[row["period"], k] - v) < 1e-5, (k, v)


def run():
    m, hashes = load()
    paths, weeks = [], []
    logs = defaultdict(list)
    periods = pd.to_datetime(m.dates).to_period("W-FRI").end_time.strftime("%Y-%m-%d")
    # Cache only pure quote fills within this offline process.
    with (
        patch.object(base.ex.Series, "execute", lru_cache(maxsize=200000)(base.ex.Series.execute)),
        patch.object(base.prior, "liquidation", lru_cache(maxsize=100000)(base.prior.liquidation)),
    ):
        for case, starts in CASES.items():
            for start in starts:
                for label in LABELS:
                    d, t, o = Replay(m, label, case, start).run()
                    key = dict(label=label, case=case, second=start)
                    rows = [base.metrics(d, t, o, y) for y in ["2025", "2026", "all"]]
                    if label == "control" and case == "base" and start == 0:
                        check_control(rows)
                    paths.extend(dict(**key, **row) for row in rows)
                    if case == "base":
                        delta = d.equity - d.equity.shift(fill_value=10000)
                        weeks.append(dict(**key, **delta.groupby(periods).sum().to_dict()))
                        if start == 0:
                            for name, frame in [
                                ("daily", d.reset_index()),
                                ("trades", t),
                                ("orders", o),
                            ]:
                                logs[name].append(frame.assign(label=label))
                print(case, start, len(paths) // 3, flush=True)
    hashes["signals"] = json.loads((OUT / "input.json").read_text())
    hashes["results"] = {}
    frames = {name: pd.concat(rows) for name, rows in logs.items()}
    for name, frame in dict(paths=pd.DataFrame(paths), weeks=pd.DataFrame(weeks), **frames).items():
        raw = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
        hashes["results"][name] = hashlib.sha256(raw).hexdigest()
        signals.events.store(OUT / (name + ".csv"), raw)
    signals.events.store(OUT / "manifest.json", json.dumps(hashes, indent=2).encode())


if __name__ == "__main__":
    run()
