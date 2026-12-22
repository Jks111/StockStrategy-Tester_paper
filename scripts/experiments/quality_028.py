"""028. Historical quote features and expanding entry quality estimates, offline only."""

import gzip
import json
from collections import defaultdict

import numpy as np
import pandas as pd
import timing_027 as old

base = old.base
OUT = old.OUT.parents[1] / "ql-cycle-028"
COLS = ["constant", "spread", "imbalance", "from_open", "mid_move", "scheduled", "time"]


def bid_sizes(m):
    # Recover the bid size discarded by study 024's buy-side book. Repeat its
    # source priority, timestamp handling and round-lot conversion exactly.
    sizes = {}
    for study in (base.prior, base.prev):
        frame = pd.read_csv(study.OUT / "signals.csv")
        for day, side, anchor, names in base.prior.tape.jobs(frame):
            if side != "buy":
                continue
            raw = gzip.decompress((study.tape.CACHE / f"{day}-buy.json.gz").read_bytes())
            for name, rows in json.loads(raw)["book"].items():
                s = name.replace(".", "-")
                if (day, s) in sizes:
                    continue
                q = base.ex.Series(
                    [(t, b, a, az, bz) for t, b, a, bz, az in rows],
                    anchor,
                    100 if day < "2025-11-03" else 1,
                )
                book = m.bidask[day, "buy", s]
                assert np.array_equal(q.t, book.t) and np.array_equal(q.ask, book.ask)
                sizes[day, s] = q.size
    return sizes


def features(book, sizes, opening, sec, scheduled):
    obs = old.observation(book, opening, sec)
    if not obs:
        return None
    ask, spread, _, limit = obs
    k = book.t.searchsorted(sec, side="right") - 1
    bs, az = sizes[k], book.size[k]
    prev = book.at(sec - 3, 5)
    move = (book.bid[k] + ask) / sum(prev) - 1 if prev else 0
    return np.array(
        [
            1.0,
            spread / 0.002,
            (bs - az) / (bs + az),
            (ask / opening - 1) * 100,
            np.clip(move * 1000, -1.0, 1.0),
            float(scheduled),
            sec / 55,
        ]
    ), limit


def realized(m, i, j, s, sec, limit):
    # Training labels are independent of the simulated portfolio's decisions.
    # An unfilled hypothetical request has no observed round-trip return.
    broker = base.BROKERS[0]
    day, end = m.dates[i], m.dates[j]
    hit = m.bidask[day, "buy", s].execute(sec + 1, 60, limit, 750)
    if not hit:
        return None
    qty = broker.quantity(750, hit.price)
    sale = base.prior.liquidation(m.bidask[end, "sell", s], qty, "base")
    if not sale:
        return None
    scale = (m.opens[s][j] / m.raw_open[end, s]) / (m.opens[s][i] / m.raw_open[day, s])
    paid = qty * hit.price
    proceeds = qty * sale[0]
    fee = sum(broker.fees(day, paid, qty, False, 0.0008).values())
    fee += sum(broker.fees(end, proceeds, qty, True, 0.0008).values())
    return float(np.clip((proceeds * scale - paid - fee) / paid, -0.10, 0.10))


class Fit:
    def __init__(self):
        self.gram = np.diag([0.0] + [20.0] * (len(COLS) - 1))
        self.rhs = np.zeros(len(COLS))
        self.count = 0
        self.pending = defaultdict(list)

    def update(self, day):
        # A same-day exit is never available to that day's morning decision.
        for samples in self.pending.pop(day - 1, []):
            for x, y in samples:
                self.gram += np.outer(x, x) / len(samples)
                self.rhs += x * y / len(samples)
            self.count += 1
        if self.count < 40:
            return np.zeros(len(COLS))
        return np.linalg.solve(self.gram, self.rhs)


def prepare(m):
    sizes = bid_sizes(m)
    fit = Fit()
    coefficients, training = [], []
    m.predictions = {}
    for i, day in enumerate(m.dates):
        beta = fit.update(i)
        coefficients.append(dict(day=day, count=fit.count, **dict(zip(COLS, beta))))
        for r, j, _ in m.plans27["BD"][i]:
            s = r.symbol
            if s == "SPY":
                continue
            book = m.bidask[day, "buy", s]
            opening = m.raw_open.get((day, s))
            scheduled = r.rule.startswith("new_")
            samples = []
            for sec in range(56):
                obs = features(book, sizes[day, s], opening, sec, scheduled)
                if obs is None:
                    continue
                x, limit = obs
                m.predictions[day, s, sec] = float(x @ beta)
                if sec % 10 == 0:
                    y = realized(m, i, j, s, sec, limit)
                    if y is not None:
                        samples.append((x, y))
                        training.append(
                            dict(
                                day=day,
                                symbol=s,
                                second=sec,
                                exit=m.dates[j],
                                response=y,
                                prediction=float(x @ beta),
                                **dict(zip(COLS, x)),
                            )
                        )
            if samples:
                assert j >= i
                fit.pending[j].append(samples)
    return dict(models=pd.DataFrame(coefficients), training=pd.DataFrame(training))
