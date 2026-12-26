"""One-time research import. Only writes the shadow seed, never a paper plan."""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/experiments"))
import weekly_peers_002 as weekly

from quantlab.weekly_watch import encode, write

BASE = ROOT / "var/experiments"
END = "2026-12-11"
SHA = {
    "030/trades": "d36ce3619322efeb35406b127da503b8745616e7a2a547aa4b1c1a9dadcb7b63",
    "030/events": "4aeaa8b5dd115d468dcd68c9c4d10a8beae2f2e298602037507afd33c065a2d5",
    "028/training": "5afa45e0a4b617e3e7fbac7ee71cc2cdee8c1ecee3131cc4e68115a3a544cf4c",
    "031/confidence": "fd1de5ebaed16016176adb14a4af5fd7879545e943bc82903303781a5170ca7e",
}


def frozen(name):
    file = BASE / ("ql-cycle-" + name + ".csv")
    return pd.read_csv(weekly.check(file, SHA[name]))


def seed():
    spy = weekly.load(END)[0].SPY
    up = (spy > spy.rolling(20).mean()).shift()
    events = frozen("030/events").query("label=='control' and case=='base' and second==0")
    groups = {(r.day, r.symbol): ("older", "scheduled")[int(r.group)] for r in events.itertuples()}
    history = {}
    trades = frozen("030/trades").query("label=='control'")
    for r in trades.itertuples():
        arm = groups[r.entry, r.symbol] if r.arm == "rotation" else r.arm
        if arm in {"adaptive", "followers", "mix", "joint", "older", "scheduled"}:
            key = f"{arm}|{int(up.loc[r.entry])}"
            history.setdefault(key, []).append([r.exit, r.net / r.amount])
    for r in frozen("031/confidence").query("day==@END").itertuples():
        rows = history[f"{r.arm}|{int(r.trend)}"]
        window = [v for day, v in rows if day < END][-12:]
        if len(window) != r.n or abs(sum(window) / len(window) - r.mean) > 1e-8:
            raise ValueError("Control return history differs from study 031")
    training = frozen("028/training")
    opportunities = {"older": [], "scheduled": []}
    for (end, _, _, scheduled), value in (
        training.groupby(["exit", "day", "symbol", "scheduled"]).response.mean().items()
    ):
        opportunities[("older", "scheduled")[int(scheduled)]].append([end, value])
    return dict(
        through=END,
        sources=SHA,
        history={k: v[-12:] for k, v in history.items()},
        opportunities={k: v[-20:] for k, v in opportunities.items()},
    )


if __name__ == "__main__":
    path = ROOT / "var/ac-shadow/seed.json"
    payload = encode(seed())
    if path.exists() and json.loads(path.read_bytes()) != json.loads(payload):
        raise ValueError("Existing shadow seed differs")
    if not path.exists():
        write(path, payload)
    print("Validated 031 control histories through", END, hashlib.sha256(payload).hexdigest())
