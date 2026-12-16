"""Replay moving and fixed exits on one calendar month of saved five-minute bars."""

import argparse
import calendar
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.engine import validate
from quantlab.jobs import Service
from quantlab.storage import Store


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset")
    parser.add_argument("month", help="YYYY-MM")
    args = parser.parse_args()
    start = date.fromisoformat(args.month + "-01")
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    store = Store()
    meta = store.dataset(args.dataset)
    if meta["timeframe"] != "5Min" or meta["source"] != "alpaca" or meta.get("feed") != "sip":
        raise ValueError("Select a real five-minute Alpaca SIP dataset")
    service = Service(store)
    for label, params in [
        ("fixed", {"moving_exits": False}),
        ("moving", {"moving_exits": True}),
        ("trailing stop only", {"fixed_target": True}),
        ("trailing stop and bounce", {"fixed_target": True, "confirm_bounce": True}),
    ]:
        spec = validate(
            {
                "strategy": "sideways_intraday",
                "params": params,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "risk": {
                    "capital": 10000,
                    "position_fraction": 0.10,
                    "max_positions": 10,
                    "spread_bps": 8,
                    "slippage_bps": 4,
                    "commission": 0.01,
                },
                "label": f"Intraday sideways · {args.month} · {label}",
            },
            meta,
        )
        run = store.create_run(spec)
        result = service.run_one(run, raise_errors=True)
        m = result["metrics"]
        counts = Counter(t["entry_time"][:10] for t in result["trades"])
        print(
            spec["label"],
            run,
            {
                k: m[k]
                for k in (
                    "net_return",
                    "end_equity",
                    "costs",
                    "max_drawdown",
                    "trades",
                    "win_rate",
                    "sessions",
                    "drawdown_halt",
                )
            },
            flush=True,
        )
        print("Closed trades by entry date:", sorted(counts.items()), flush=True)


if __name__ == "__main__":
    main()
