"""Post-replay attribution only. Subsequent filings must never enter trading decisions."""

import hashlib
import json
from datetime import timedelta

import events_024 as events
import pandas as pd

OUT = events.OUT


def run():
    manifest = json.loads((OUT / "manifest.json").read_text())
    check = events.ref.weekly.check
    trades = pd.read_csv(check(OUT / "trades.csv", manifest["trades.csv"]))
    orders = pd.read_csv(check(OUT / "orders.csv", manifest["orders.csv"]))
    sectors = {}
    for year, digest in events.ref.SECTORS.items():
        tab = pd.read_csv(check(events.sec.old.PREV / f"{year}-sectors.csv", digest))
        sectors[year] = {r.Symbol.replace(".", "-"): r.CIK for r in tab.itertuples()}
    peers = trades[(trades.arm == "independent") & (trades.source == "B")]
    fills = orders[(orders.rule == "B") & (orders.status == "filled")]
    times = fills.set_index(["label", "day", "symbol", "side"]).second.to_dict()
    rows = []
    for t in peers.itertuples():
        cik = sectors[int(t.entry[:4])][t.ticker]
        raw = (events.sec.CACHE / f"{cik:010d}.json").read_bytes()
        first = events.session(t.entry)[0] + timedelta(
            minutes=16, seconds=times[t.label, t.entry, t.ticker, "buy"]
        )
        last = events.session(t.exit)[1]
        if t.reason == "bid":
            last += timedelta(minutes=-15, seconds=times[t.label, t.exit, t.ticker, "sell"])
        own = sorted(
            r["acceptanceDateTime"]
            for r in json.loads(raw)
            if "2.02" in r["items"].split(",")
            and first <= pd.Timestamp(r["acceptanceDateTime"]) <= last
        )
        rows.append(
            dict(
                label=t.label,
                entry=t.entry,
                ticker=t.ticker,
                exit=t.exit,
                net=t.net,
                own_results=bool(own),
                first_filing=own[0] if own else "",
            )
        )
    frame = pd.DataFrame(rows)
    data = frame.to_csv(index=False, lineterminator="\n", float_format="%.8f").encode()
    events.store(OUT / "peer_attribution.csv", data)
    group = frame[frame.label.isin(["B", "BCD"])]
    print(group.groupby(["label", group.entry.str[:4], "own_results"]).net.agg(["size", "sum"]))
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    run()
