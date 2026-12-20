"""Exercise the forward observer with the frozen 018 quotes and 019 plans. No downloads."""

import csv
import gzip
import hashlib
import json
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from quantlab.calendars import schedule
from quantlab.paper_basket import STRATEGY_LIMITS, shared_budget
from quantlab.strategies.weekly_peers import ADAPTIVE, FOLLOW, JOINT, MIX
from quantlab.weekly_trial import replay
from quantlab.weekly_watch import snapshot, stamp

ROOT = Path(__file__).resolve().parents[2] / "var" / "experiments"
ARMS = dict(adaptive=ADAPTIVE, followers=FOLLOW, joint=JOINT, mix=MIX)


def inputs():
    source = ROOT / "ql-cycle-019" / "orders.csv"
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != "8aa7cadfeeb35813e8338e1f6de739faa5fcf63b80ac64c122a56019e4cbe231":
        raise ValueError("019 plan ledger changed")
    weeks = defaultdict(lambda: defaultdict(list))
    with source.open(encoding="utf8") as file:
        for r in csv.DictReader(file):
            if r["label"] == "current" and r["arm"] in ARMS:
                weeks[r["day"]][ARMS[r["arm"]]].append(r["symbol"])
    for day, arms in sorted(weeks.items()):
        # Do not let the earlier replay's fill ordering affect priority.
        yield day, {a: sorted(arms[a]) for a in ARMS.values()}


def load(day, feed, names, opening):
    path = ROOT / "ql-cycle-018" / "quotes" / f"{day}-{feed}.json.gz"
    data = json.loads(gzip.decompress(path.read_bytes()))
    assert (data["day"], data["feed"], data["offset"]) == (day, feed, 60)
    factor = 100 if day < "2025-11-03" else 1
    return {
        s: [
            dict(
                at=stamp(t, opening),
                bid=str(b),
                ask=str(a),
                size=str(n * factor),
                bid_size=str(bs * factor),
            )
            for t, b, a, bs, n in data["quotes"][s.replace("-", ".")]
        ]
        for s in names
    }


def session(day, picks):
    opening = schedule("XNYS", int(day[:4]))[day][0]
    names = sorted({s for seq in picks.values() for s in seq})
    iex = load(day, "iex", names, opening)
    raw = json.loads((ROOT / "ql-cycle-014" / "iex" / f"{day}.json").read_bytes())
    bars = {
        s: {
            str(int(stamp(r["t"], opening) // 60)): [str(r["o"]), str(r["c"])]
            for r in raw["bars"].get(s.replace("-", "."), [])
        }
        for s in names
    }
    frames = []
    for second in range(60, 300, 20):
        quotes = {}
        for s in names:
            q = next((q for q in reversed(iex[s]) if q["at"] <= second), None)
            if q:
                quotes[s] = q
        visible = {
            s: {k: v for k, v in series.items() if (int(k) + 1) * 60 <= second}
            for s, series in bars.items()
        }
        frames.append(dict(second=second, quotes=quotes, bars=visible))
    funds = shared_budget(dict(cash=10000, equity=10000), 10, Decimal(0))
    plan = dict(entry=day, signal="archived", picks=picks)
    seed = snapshot(plan, STRATEGY_LIMITS, funds, {}, {}, {}, set(), {})
    return dict(seed=seed, frames=frames), load(day, "sip", names, opening)


def main():
    stats = Counter()
    annual = defaultdict(Counter)
    for day, picks in inputs():
        data, tape = session(day, picks)
        stats["sessions"] += 1
        stats["slots"] += sum(map(len, picks.values()))
        year = annual[day[:4]]
        year["sessions"] += 1
        year["slots"] += sum(map(len, picks.values()))
        for kind, quotes in (("sample", None), ("audit", tape)):
            for mode, result in replay(data, 300, quotes).items():
                stats[kind + "_" + mode] += result["fills"]
                if kind == "audit":
                    year[mode + "_fills"] += result["fills"]
                    year[mode + "_cents"] += result["spent"]
                by_stock, by_arm = Counter(), Counter()
                assert result["reserved"] == 0 and result["available"] >= 0
                for r in result["rows"]:
                    by_stock[r["symbol"]] += r["spent"]
                    by_arm[r["arm"]] += r["spent"]
                    assert 0 <= r["spent"] <= r["amount"] <= 100000
                    if r["spent"]:
                        assert r["decision"] + 1 <= r["fill"] < 300
                        assert Decimal(r["avg"]) <= Decimal(r["limit"]) + Decimal("1e-10")
                assert max(by_stock.values()) <= 200000
                assert all(n <= STRATEGY_LIMITS[a] * 100 for a, n in by_arm.items())
    print(dict(stats))
    for label, totals in sorted(annual.items()):
        print(label, dict(totals))
    assert stats["sessions"] == 100 and stats["slots"] == 2392


if __name__ == "__main__":
    main()
