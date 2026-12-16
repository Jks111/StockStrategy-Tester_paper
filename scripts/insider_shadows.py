"""Rebuild independent $900 insider comparisons from dated, pre-open plans only."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from quantlab.strategies.insiders import PULLBACK, RECOVERY
from quantlab.worker_insiders import previous, valid

FOLDER = ROOT / "var/portfolio-insiders"
MODES = {
    "selective": "Selective switch",
    "aggressive": "Broader switch",
    "hold": "No switching",
    "recovery": "Recovery alone",
    "original": "Original Pullback",
    "adaptive": "Adaptive extension",
}


def costs(slot, buy, sell):
    return slot * (sell * (1 - 0.0008) / (buy * (1 + 0.0008)) - 1) - 0.02


def step(book, mode, plan, following):
    # Signals must predate the entry. Only the next snapshot supplies execution prices.
    day = plan["entry"]
    if following["signal"] != day:
        raise ValueError(f"Missing closing evidence for {day}")
    portfolio = book["held"]
    quotes = following["prices"]

    def price(t, k):
        value = quotes[t][k][-1]
        if not value > 0:
            raise ValueError("Invalid price")
        return value

    def close(t, px, why):
        p = portfolio.pop(t)
        net = costs(p["slot"], p["buy"], px)
        book["closed"].append(dict(ticker=t, entry=p["entry"], exit=day, reason=why, net=net))
        book["realized"] += net

    queued = book.pop("queue", None)
    candidates = sorted(
        plan["picks"],
        key=lambda p: (mode != "original" and p["strategy"] != RECOVERY, -p["value"], p["ticker"]),
    )
    if queued:
        candidates.insert(0, queued)
    for r in candidates:
        t = r["ticker"]
        if mode == "recovery" and r["strategy"] != RECOVERY or t in portfolio:
            continue
        room = 900 - sum(v["slot"] for v in portfolio.values())
        if len(portfolio) < 3 and room >= 150:
            size = min(
                room,
                450 if mode not in ("original", "recovery") and r["strategy"] == RECOVERY else 300,
            )
            portfolio[t] = dict(entry=day, slot=size, buy=price(t, "open"), age=0, cap=10, pick=r)
            continue
        if mode not in ("selective", "aggressive"):
            continue
        choices = []
        for name, position in portfolio.items():
            older = position["pick"]
            upgrade = older["strategy"] == PULLBACK and r["strategy"] == RECOVERY
            larger = (
                mode == "aggressive"
                and older["strategy"] == r["strategy"]
                and r["value"] >= max(500000, 2 * older["value"])
            )
            relative = plan["prices"][name]["excess3"]
            if (upgrade or larger) and 5 <= position["age"] < 9 and relative < 0:
                choices.append((relative, name))
        if choices:
            victim = min(choices)[1]
            close(victim, price(victim, "open"), "replaced by " + t)
            book["queue"] = r
            break
    for t, p in list(portfolio.items()):
        p["age"] += 1
        if mode == "adaptive" and p["age"] == 9 and p["pick"]["strategy"] == RECOVERY:

            def relative(k):
                def change(n):
                    return quotes[n]["close"][k] / quotes[n]["open"][-9]

                return change(t) - change("SPY")

            if relative(-4) < relative(-1) < -p["pick"]["relative20"] / 2:
                p["cap"] = 12
        if p["age"] >= p["cap"]:
            close(t, price(t, "close"), "time")
    book["net"] = book["realized"] + sum(
        costs(p["slot"], p["buy"], price(t, "close")) for t, p in portfolio.items()
    )
    book["high"] = max(book["high"], book["net"])
    book["drawdown"] = max(book["drawdown"], book["high"] - book["net"])


def rebuild(plans):
    rows = []
    for mode, name in MODES.items():
        book = dict(realized=0.0, net=0.0, drawdown=0.0, high=0.0, held={}, closed=[])
        for a, b in zip(plans, plans[1:]):
            step(book, mode, a, b)
        rows.append(
            dict(mode=mode, name=name, trades=len(book["closed"]), open=len(book["held"]), **book)
        )
    return dict(
        asof=plans[-1]["signal"], start=plans[0]["entry"], sessions=len(plans) - 1, rows=rows
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--through", required=True)
    through = date.fromisoformat(parser.parse_args().through).isoformat()
    plans = []
    gaps = []
    for path in sorted(FOLDER.glob("????-??-??.json")):
        if path.stem > through:
            continue
        plan = json.loads(path.read_text(encoding="utf-8"))
        if not valid(plan, path.stem):
            raise ValueError("Invalid shadow plan")
        if plans and previous(path.stem) != plans[-1]["entry"]:
            # Preserve the last complete segment. Never simulate trades across missing prices.
            gaps.append(path.stem)
            archive = FOLDER / ("segment-" + plans[0]["entry"] + ".json")
            if not archive.exists():
                archive.write_text(json.dumps(rebuild(plans), allow_nan=False), encoding="utf-8")
            plans = []
        plans.append(plan)
    if not plans or plans[-1]["entry"] != through:
        raise ValueError("No current filing plan")
    data = rebuild(plans)
    data["gaps"] = gaps
    tmp = FOLDER / "shadows.tmp"
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    tmp.replace(FOLDER / "shadows.json")


if __name__ == "__main__":
    main()
