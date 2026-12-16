"""Audit 100 weeks before writing the first opt-in paper plan. No API calls."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "experiments"))
import numpy as np
import pandas as pd
from market_environment_005 import HASH, PREVIOUS
from market_switch_004 import inputs
from weekly_peers_002 import ROOT, check, load

from quantlab.strategies.weekly_adaptive import shadow_net, shadows, winner
from quantlab.worker_adaptive import validate
from quantlab.worker_weekly import JOINT, SLOT, START


def seed():
    prior = pd.read_csv(check(PREVIOUS / "weekly.csv", HASH), index_col="week")
    f, _, weekly, trades = inputs()
    px, op, dollars, members = load("2026-12-11")
    history = []
    for week, row in f.iterrows():
        i = px.index.get_loc(pd.Timestamp(row.entry))
        books = shadows(px.iloc[i - 131 : i], dollars.iloc[i - 131 : i], members)
        choice = winner(history[-4:]) if len(history) >= 4 else "pairs"
        np.testing.assert_allclose(prior.at[week, choice], prior.at[week, "recent"], atol=1e-6)
        result = dict(week=week, source="004")
        for arm, picks in books.items():
            batch = trades[(trades.week == week) & (trades.arm == arm)]
            if batch.symbol.tolist() != picks:
                raise ValueError(f"{week} {arm} differs from simulation")
            result[arm] = shadow_net(picks, op.loc[row.entry], px.loc[week], batch.budget.iloc[0])
            np.testing.assert_allclose(result[arm], weekly[arm].at[week, "net"], atol=1e-6)
        history.append(result)
    if len(history) != 100:
        raise ValueError("Expected 100 weeks")
    folder = ROOT / "var/weekly-paper"
    original = json.loads((folder / f"{START}.json").read_text(encoding="utf8"))
    books = shadows(px.tail(131), dollars.tail(131), members)
    if original["picks"][JOINT] != books["pairs"]:
        raise ValueError("Existing plan disagrees with scheduled pair selection")
    return validate(
        dict(
            entry=START,
            signal="2026-12-11",
            source="Dec 11 · 6500676c1304b998",
            slot=float(SLOT),
            history=history[-4:],
            choice=winner(history[-4:]),
            books=books,
        ),
        START,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enable-paper", action="store_true")
    args = parser.parse_args()
    plan = seed()
    print(json.dumps(plan, ensure_ascii=True))
    if args.enable_paper:
        path = ROOT / f"var/weekly-paper/adaptive/{START}.json"
        path.parent.mkdir(exist_ok=True)
        with path.open("x", encoding="utf8") as file:
            json.dump(plan, file, indent=2, allow_nan=False)
