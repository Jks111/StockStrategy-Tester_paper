from .dataroma import saved
from .paper_basket import BUY_HOLD, PAPER_STRATEGIES
from .recent import incompatibility
from .strategies import catalog, definition

STOCK_STUDY = "dataroma_stock"


def paper_strategies():
    return [definition(key) for key in PAPER_STRATEGIES]


def submit_stock(service, symbol):
    snapshot = saved(service.store.root) or {}
    if not any(row["ticker"] == symbol for row in snapshot.get("ratings", [])):
        raise ValueError("Choose a rated Dataroma stock")
    return service.submit_recent_batch({
        "symbols": [symbol], "strategies": [BUY_HOLD, *(key for key in PAPER_STRATEGIES if key != BUY_HOLD)],
        "period": "1m", "feed": "sip",
    }, study=STOCK_STUDY)


def submit(service, raw):
    snapshot = saved(service.store.root) or {}
    symbols = list(dict.fromkeys(row["ticker"] for row in snapshot.get("ratings", [])))
    if not symbols:
        raise ValueError("No rated Dataroma stocks to compare")
    period, feed = raw.get("period", "4w"), raw.get("feed", "sip")
    strategies = [
        row["id"] for row in catalog()
        if row["id"] != "buy_hold" and any(
            not incompatibility(symbol, row, period, feed) for symbol in symbols
        )
    ]
    return service.submit_recent_batch(
        {"symbols": symbols, "strategies": strategies, "period": period, "feed": feed},
        study="dataroma",
    )


def ranked_results(report):
    results = []
    for symbol in report["symbols"]:
        outcomes = [row for row in report["outcomes"] if row["symbol"] == symbol]
        ranked = []
        for row in outcomes:
            baseline = next(
                (item for item in row.get("comparisons", []) if item["symbol"] == symbol), {}
            )
            if row["status"] == "complete" and row["trades"] and "net_pnl" in baseline:
                ranked.append({
                    "name": row["name"], "strategy": row["strategy"],
                    "run_id": row["run_id"], "trades": row["trades"],
                    "net_pnl": row["net_pnl"], "hold_pnl": baseline["net_pnl"],
                    "excess": round(row["net_pnl"] - baseline["net_pnl"], 2),
                    "start": row["start"], "end": row["end"],
                })
        ranked.sort(key=lambda row: (-row["excess"], -row["net_pnl"], row["name"]))
        results.append({
            "symbol": symbol, "winner": ranked[0] if ranked else None,
            "ranked": len(ranked),
            "beat_hold": sum(row["excess"] > 0 for row in ranked),
            "idle": sum(row["status"] == "complete" and not row["trades"] for row in outcomes),
            "total": len(outcomes),
        })
    return results
