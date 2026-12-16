"""Scan a broad watchlist through a completed session and save a shared-capital simulation."""

import argparse
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.data.providers import Alpaca
from quantlab.engine import validate
from quantlab.jobs import Service
from quantlab.storage import Store
from quantlab.strategies.sideways_range import mobius, range_levels

WATCHLIST = """AAPL MSFT AMZN NVDA GOOGL META AMD INTC QCOM TXN ADI CSCO ORCL IBM HPQ DELL
CRM ADBE AMAT MU LRCX KLAC AVGO JPM BAC C WFC USB PNC TFC GS MS AXP V MA BLK SCHW
CB TRV MET PRU ALL AFL AIG PGR KO PEP KDP PG CL KMB CHD GIS K CAG CPB SJM HRL
MDLZ HSY KR WMT COST TGT HD LOW TJX ROST NKE SBUX MCD YUM CMG DRI DIS CMCSA
VZ T TMUS XOM CVX COP SLB EOG OXY PSX MPC VLO KMI WMB OKE DUK SO AEP EXC ED
D XEL WEC ES PPL ETR PEG JNJ PFE MRK BMY LLY ABBV AMGN GILD ABT MDT BDX CVS
CI UNH HUM ZTS CAT DE HON GE BA RTX LMT NOC GD UPS FDX UNP CSX NSC WM RSG
EMR ITW ETN MMM F GM NEM NUE DOW LYB IP AMT PLD O SPG EQIX""".split()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", required=True, help="Last session to request, YYYY-MM-DD")
    parser.add_argument("--start", default="2023-01-03")
    parser.add_argument("--symbols", nargs="+", default=WATCHLIST)
    args = parser.parse_args()
    start = datetime.fromisoformat(args.start).date()
    api = Alpaca()
    symbols = sorted(set(s.upper() for s in args.symbols))
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=16)
    bars = []
    for i in range(0, len(symbols), 30):
        bars.extend(
            api.history(
                symbols[i : i + 30],
                (start - timedelta(days=60)).isoformat(),
                args.end,
                "1Day",
                "sip",
                cutoff=cutoff,
            )
        )
    series = defaultdict(list)
    for b in sorted(bars, key=lambda x: x.time):
        series[b.symbol].append(b)
    latest = max(b.session for b in bars)
    print(
        "Completed session",
        latest,
        "current symbols",
        sum(rows[-1].session == latest for rows in series.values()),
        "/",
        len(symbols),
    )
    for symbol, rows in sorted(series.items()):
        if rows[-1].session != latest:
            continue
        levels = range_levels(rows)
        hits = mobius(rows)
        if levels or hits == 10:
            print(
                symbol,
                "Mobius",
                hits,
                "/10",
                "close",
                rows[-1].close,
                "range",
                tuple(round(v, 2) for v in levels) if levels else None,
                "lower-quarter",
                bool(levels and rows[-1].close <= levels[0] + 0.25 * (levels[1] - levels[0])),
            )
    store = Store()
    dataset = store.save_bars(
        bars,
        {
            "name": "Sideways stock scan · " + latest,
            "timeframe": "1Day",
            "feed": "sip",
            "source": "alpaca",
            "adjustment": "split",
            "currency": "USD",
        },
    )
    service = Service(store)
    for strategy, params in (
        ("sideways_range", {}),
        ("sideways_range", {"require_mobius": True}),
        ("mean_reversion", {}),
    ):
        spec = validate(
            {
                "strategy": strategy,
                "start": args.start,
                "end": latest,
                "params": params,
                "risk": {
                    "capital": 10000,
                    "position_fraction": 0.10,
                    "max_positions": 10,
                    "spread_bps": 8,
                    "slippage_bps": 4,
                    "commission": 0.01,
                },
                "label": "Broad watchlist · " + strategy + (" · strict Mobius" if params else ""),
            },
            dataset,
        )
        run = store.create_run(spec)
        result = service.run_one(run, raise_errors=True)
        m = result["metrics"]
        print(
            spec["label"],
            run,
            "end equity",
            round(m["end_equity"], 2),
            "trades",
            m["trades"],
            "unique traded",
            len({t["symbol"] for t in result["trades"]}),
            "drawdown",
            round(m["max_drawdown"], 4),
            "win rate",
            m["win_rate"],
        )


if __name__ == "__main__":
    main()
