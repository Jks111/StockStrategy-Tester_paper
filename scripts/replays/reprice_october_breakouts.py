"""Reprice the October breakout cohort using SIP quotes and exit-bar trades."""

import csv
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, Decimal
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from quantlab.data.providers import Alpaca, request_json
from quantlab.storage import Store

RUN = "93e68ab00bee4012"
FIVE = timedelta(minutes=5)


def quote(api, symbol, stamp, *, wait_for_book=False):
    start = datetime.fromisoformat(stamp).replace(microsecond=0) - timedelta(minutes=1)
    params = urlencode(dict(feed="sip", start=start.isoformat(), end=stamp, limit=1, sort="desc"))
    rows = request_json(f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes?{params}", api.headers)
    for row in rows.get("quotes") or ():
        if 0 < row["bp"] <= row["ap"] and min(row["bs"], row["as"]) > 0:
            return row
    if not wait_for_book:
        raise ValueError(f"Unusable quote: {symbol} {stamp}")
    # A transient crossed or empty book cannot supply an executable price.
    # Use the first valid update within one second, never the best future price.
    end = datetime.fromisoformat(stamp) + timedelta(seconds=1)
    params = urlencode(dict(feed="sip", start=stamp, end=end.isoformat(), limit=10000, sort="asc"))
    updates = request_json(f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes?{params}", api.headers)
    for row in updates.get("quotes") or ():
        if 0 < row["bp"] <= row["ap"] and min(row["bs"], row["as"]) > 0:
            return row
    raise ValueError(f"Unusable quote: {symbol} {stamp}")


def reprice(trade, api, bars, indices):
    symbol = trade["symbol"]
    series = bars[symbol]
    entry = datetime.fromisoformat(trade["entry_time"])
    index = indices[symbol][entry]
    box = series[index - 13:index - 1]
    high = max(b.high for b in box)
    width = high - min(b.low for b in box)
    stop, target = high - .25 * width, high + width
    stamp = trade["exit_time"]
    reason = trade["exit_reason"]
    if reason not in ("Profit target at open", "Scheduled session exit"):
        expected = target if reason == "Profit target" else stop
        raw_exit = trade["exit_price"] / .9992
        if abs(raw_exit - expected) < 1e-7:
            end = datetime.fromisoformat(stamp)
            begin = end - FIVE
            bar = series[indices[symbol][begin]]
            for tick in api.sip_trades(symbol, begin, end - timedelta(microseconds=1)):
                p = tick["p"]
                if bar.low - 1e-8 <= p <= bar.high + 1e-8 and (p <= stop + 1e-8 or p >= target - 1e-8):
                    stamp = tick["t"]
                    break
            else:
                raise ValueError(f"No matching trigger: {symbol} {begin}")
        elif not (raw_exit < stop and reason.startswith(("Stop", "Protective"))):
            raise ValueError(f"Unexpected exit price: {symbol} {stamp}")
    buy = quote(api, symbol, trade["entry_time"])
    sell = quote(api, symbol, stamp)
    return dict(symbol=symbol, quantity=trade["quantity"], entry=trade["entry_time"], exit=stamp,
                entry_quote=buy["t"], exit_quote=sell["t"], entry_bid=buy["bp"], entry_ask=buy["ap"],
                exit_bid=sell["bp"], exit_ask=sell["ap"], reason=reason)


def report(rows, slip):
    pnl = spread = slippage = 0.
    accrual = defaultdict(Decimal)
    cent = Decimal(".01")
    for r in rows:
        q = float(r["quantity"])
        b, a, bid, ask = (float(r[k]) for k in ("entry_bid", "entry_ask", "exit_bid", "exit_ask"))
        spread += q * (a - b + ask - bid) / 2
        slippage += q * (a + bid) * slip
        sale = q * bid * (1 - slip)
        pnl += sale - q * a * (1 + slip)
        day = r["entry"][:10]
        accrual[day, "SEC"] += Decimal(str(sale)) * Decimal(".0000206")
        accrual[day, "CAT"] += 2 * Decimal(str(q)) * Decimal(".000003")
    fees = float(sum(v.quantize(cent, rounding=ROUND_CEILING) for v in accrual.values()))
    print(len(rows), "per-side slippage", slip, "spread", spread, "slippage", slippage,
          "fees", fees, "net", pnl - fees, "average cost", (fees + spread + slippage) / len(rows))


if __name__ == "__main__":
    store = Store()
    bars = store.load_bars(store.run(RUN)["spec"]["dataset"])
    indices = {s: {datetime.fromisoformat(b.time): i for i, b in enumerate(series)} for s, series in bars.items()}
    api = Alpaca()
    trades = store.result(RUN)["trades"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lambda t: reprice(t, api, bars, indices), trades))
    path = store.root / "runs" / f"{RUN}-sip-repricing.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    for slip in (0, .0004):
        report(rows, slip)
