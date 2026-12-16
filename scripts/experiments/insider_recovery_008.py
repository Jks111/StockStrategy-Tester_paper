"""Offline public-filing experiment. No worker, network trading or run registrations."""
import argparse
import csv
import hashlib
import time
import urllib.request
import zipfile

import numpy as np
import pandas as pd
from weekly_peers_002 import OUT as PAIRS
from weekly_peers_002 import ROOT, load

from quantlab.capital import CAPITAL_USD
from quantlab.data.providers import credentials

OUT = ROOT / "var/experiments/ql-cycle-008"
HASHES = {
    "2025q1": "37f6b4287df129b88acf0782498540640d055b1c893320877e329945b534a8c2",
    "2025q2": "64e7f81328933b1281bd8737961048d76d2ab3d5d1d2d7149a32ec061b0e3ff2",
    "2025q3": "9c57f272b7230500771f661bc1fe181527ed6b76a6f45d23a910c7fc7e9fcfa4",
    "2025q4": "6af26a68f5834eab96dff2c568530d9213638d3e6c9d1256e4f6c9f8af1d2d28",
    "2026q1": "3dcb680593f5829bc951cb0969e858b60fc21a6835b094838218093a849592d6",
    "2026q2": "11f1b2bbbdcbe6347a34437c02d04202fda0eca1dbb023726e4b56504b802e27",
    "2026q3": "a4e6a681cfcfa43a3d9e4ca9cfec1fd26a59d0a01eac7e9f7b5a0122092c90f3",
}
SLOT = 300
CAPACITY = 3
HOLD = 10


def archive(q, fetch):
    path = OUT / (q + "_form345.zip")
    if fetch and not path.exists():
        section = "structureddata" if q < "2026q2" else "datastandardsinnovation"
        url = f"https://www.sec.gov/files/{section}/data/insider-transactions-data-sets/{path.name}"
        req = urllib.request.Request(url, headers={"User-Agent": credentials()["SEC_USER_AGENT"]})
        with urllib.request.urlopen(req, timeout=60) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != HASHES[q]:
            raise ValueError(f"Changed SEC archive {q}")
        path.write_bytes(data)
        time.sleep(1)
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASHES[q]:
        raise ValueError(f"Check SEC archive {q}")
    return path


def read_table(z, file, cols):
    with z.open(file + ".tsv") as f:
        return pd.read_csv(f, sep="\t", quoting=csv.QUOTE_NONE, encoding_errors="replace",
                           dtype=str, keep_default_na=False, usecols=["ACCESSION_NUMBER"] + cols.split())


def original_purchases(path):
    key = "ACCESSION_NUMBER"
    with zipfile.ZipFile(path) as z:
        sub = read_table(z, "SUBMISSION", "DOCUMENT_TYPE FILING_DATE ISSUERTRADINGSYMBOL ISSUERCIK AFF10B5ONE")
        sub = sub[(sub.DOCUMENT_TYPE == "4") & (sub.AFF10B5ONE == "0")].copy()
        own = read_table(z, "REPORTINGOWNER", "RPTOWNERCIK RPTOWNER_RELATIONSHIP")
        own = own[~own[key].duplicated(keep=False) &
                  own.RPTOWNER_RELATIONSHIP.str.contains("Officer|Director", case=False)]
        tx = read_table(z, "NONDERIV_TRANS", "SECURITY_TITLE TRANS_DATE TRANS_CODE TRANS_ACQUIRED_DISP_CD "
                        "TRANS_SHARES TRANS_PRICEPERSHARE DIRECT_INDIRECT_OWNERSHIP EQUITY_SWAP_INVOLVED")
        tx = tx[(tx.TRANS_CODE == "P") & (tx.TRANS_ACQUIRED_DISP_CD == "A") &
                (tx.DIRECT_INDIRECT_OWNERSHIP == "D") & (tx.EQUITY_SWAP_INVOLVED == "0") &
                tx.SECURITY_TITLE.str.contains("common|ordinary", case=False) &
                ~tx.SECURITY_TITLE.str.contains("preferred|option|warrant|unit|phantom", case=False)].copy()
    tx = tx.merge(own, on=key).merge(sub, on=key)
    for col in ("TRANS_DATE", "FILING_DATE"):
        tx[col] = pd.to_datetime(tx[col], format="%d-%b-%Y", errors="coerce")
    price = pd.to_numeric(tx.TRANS_PRICEPERSHARE, errors="coerce")
    qty = pd.to_numeric(tx.TRANS_SHARES, errors="coerce")
    tx["value"] = price * qty
    tx = tx[(price > 0) & (qty > 0) & (tx.TRANS_DATE <= tx.FILING_DATE)].copy()
    tx["ticker"] = tx.ISSUERTRADINGSYMBOL.str.upper().str.strip().str.replace(".", "-", regex=False)
    filings = tx.groupby([key, "FILING_DATE", "ticker", "ISSUERCIK", "RPTOWNERCIK"], as_index=False).value.sum()
    return filings[filings.value >= 100000].rename(columns={key:"accession", "FILING_DATE":"filed"})


def filings(fetch=False):
    data = pd.concat([original_purchases(archive(q, fetch)) for q in HASHES], ignore_index=True)
    data = data[data.filed.between("2025-01-01", "2026-09-30")].drop_duplicates("accession")
    data = data.sort_values(["filed","ticker","value","accession"], ascending=[True,True,False,True])
    data.to_csv(OUT / "purchases.csv", index=False)
    return data


def first_close(days, filed):
    return int(days.searchsorted(filed, side="right"))


def universe(px, dollars, members, i):
    active = members[(members.start <= px.index[i-63]) & (members.end.isna() | (members.end > px.index[i]))]
    names = px.columns.intersection(active.ticker).difference(["SPY", "FOX", "NWS", "GOOG"])
    history = px.iloc[i-63:i+1][names]
    valid = history.gt(0).all() & (dollars.iloc[i-19:i+1][names].median() > 2e7)
    return list(names[valid])


def confirmed(excess, ticker, peers, i):
    return excess.at[excess.index[i], ticker] > 0 and (excess.iloc[i][peers] > 0).sum() >= 5


def candidates(px, dollars, members, events):
    days = px.index
    returns = px.pct_change(fill_method=None)
    excess = returns.sub(returns.SPY, axis=0)
    rel20 = px.pct_change(20, fill_method=None)
    rel20 = rel20.sub(rel20.SPY, axis=0)
    rel3 = px.pct_change(3, fill_method=None)
    rel3 = rel3.sub(rel3.SPY, axis=0)
    risk = returns.rolling(20).std()
    seen, signals, eligibility, pool = {}, [], [], {}
    filed = {s: np.array([first_close(days,d) for d in group.filed])
             for s, group in events.groupby("ticker")}
    for row in events.itertuples():
        t, i = row.ticker, first_close(days, row.filed)
        if t not in px or i - seen.get(t,-100) < 20:
            continue
        if i not in pool:
            pool[i] = universe(px, dollars, members, i)
        if t not in pool[i]:
            continue
        seen[t] = i
        hist = excess.iloc[i-62:i][pool[i]]
        peers = hist.corrwith(hist[t]).drop(t).nlargest(8).index.tolist()
        if len(peers) != 8:
            raise ValueError(f"Peer history unavailable for {t}")
        weak = rel20.iloc[i][t] <= -.03
        turn = next((j for j in range(i,i+5) if confirmed(excess,t,peers,j)), None)
        base = dict(ticker=t, filed=row.filed, value=row.value, accession=row.accession,
                    initial=days[i], relative20=rel20.iloc[i][t], peers=" ".join(peers))
        eligibility.append(dict(**base, confirmed=days[turn] if turn is not None else None))
        rules = {"purchase":i, "pullback":i if weak else None, "peer":turn,
                 "recovery":turn if weak else None, "trend":i if rel20.iloc[i][t] > 0 else None}
        for rule, j in rules.items():
            if j is None:
                continue
            if j not in pool:
                pool[j] = universe(px, dollars, members, j)
            if t not in pool[j]:
                continue
            # Exclude only already observable filings. Never screen out future news.
            names = [s for s in pool[j] if s != t and
                     (s not in filed or not ((filed[s] <= j) & (filed[s] > j-20)).any())]
            distance = sum(((f.iloc[j][names] - f.iloc[j][t]) / scale)**2
                           for f,scale in [(rel20,.05),(rel3,.02),(risk,.01)])
            matches = distance.sort_values(kind="stable").index[:12].tolist()
            signals.append(dict(**base, rule=rule, signal=days[j], matches=" ".join(matches)))
    return pd.DataFrame(eligibility), pd.DataFrame(signals)


def schedule_trades(signals, days, delay=0):
    # Prioritize the largest reported purchase when slots are scarce.
    held, controls, selected = {}, {}, []
    for r in signals.sort_values(["signal","value","ticker"], ascending=[True,False,True]).to_dict("records"):
        start = days.get_loc(r["signal"]) + 1 + delay
        end = start + HOLD - 1
        held = {s:j for s,j in held.items() if j >= start}
        controls = {s:j for s,j in controls.items() if j >= start}
        if len(held) >= CAPACITY or r["ticker"] in held:
            continue
        match = next(s for s in r["matches"].split() if s not in controls)
        held[r["ticker"]] = controls[match] = end
        selected.append(dict(**r, start=start, end=end, entry=days[start], exit=days[end], match=match))
    return selected


def pnl(px, opens, name, start, end, mult):
    buy = opens[name].iloc[start]
    closes = px[name].iloc[start:end+1].to_numpy()
    if not (buy > 0 and np.isfinite(buy) and np.isfinite(closes).all() and (closes > 0).all()):
        raise ValueError(f"Check trade suspension {name} {px.index[start]}")
    slip = .0008 * mult
    fee = .01 * mult
    qty = SLOT / (buy * (1 + slip))
    values = closes * qty - SLOT - fee
    values[-1] -= closes[-1] * qty * slip + fee
    return np.diff(np.r_[0,values]), SLOT + values


def compare(px, opens, trades, mult, case):
    ledger, summaries = [], []
    days = px.index
    for r in trades:
        i,j = r["start"],r["end"]
        strategy, _ = pnl(px,opens,r["ticker"],i,j,mult)
        spy,_ = pnl(px,opens,"SPY",i,j,mult)
        matched,_ = pnl(px,opens,r["match"],i,j,mult)
        ledger.append(dict(**r, case=case, net=strategy.sum(), spy=spy.sum(), matched=matched.sum(),
                           delta=strategy))
    for label in ["2025","2026","all"]:
        subset = [r for r in ledger if label=="all" or str(r["filed"].year)==label]
        if not subset:
            continue
        daily = np.zeros(len(days))
        used = daily.copy()
        for r in subset:
            sl = slice(r["start"],r["end"]+1)
            daily[sl] += r["delta"]
            used[sl] += SLOT
        assert used.max() <= SLOT*CAPACITY
        equity = CAPITAL_USD + np.cumsum(daily)
        assert np.min(equity-used) > 0
        start = days.searchsorted("2026-01-01" if label=="2026" else "2025-01-01")
        stop = max(days.searchsorted("2026-01-01" if label=="2025" else "2026-10-01"),
                   max(r["end"]+1 for r in subset))
        net = daily.sum()
        summaries.append(dict(rule=subset[0]["rule"],case=case,cohort=label,trades=len(subset),
            symbols=len(set(r["ticker"] for r in subset)), active_days=int((used>0).sum()),
            avg_cost=used[start:stop].mean(), peak_cost=used.max(), net=net,
            drawdown=(np.maximum.accumulate(equity)-equity).max(),spy=sum(r["spy"] for r in subset),
            matched=sum(r["matched"] for r in subset), less_best=net-max(r["net"] for r in subset)))
    for r in ledger:
        del r["delta"]
    return ledger, summaries


def sensitivity(px, opens, ledger):
    """Post-selection diagnostics only. Vary controls without changing trades."""
    data = pd.DataFrame([r for r in ledger if r["case"] == "base" and r["rule"] == "pullback"])
    data["ten_control_mean"] = [
        np.mean([pnl(px, opens, s, r.start, r.end, 1)[0].sum() for s in r.matches.split()[:10]])
        for r in data.itertuples()
    ]
    data["month"] = data.entry.dt.to_period("M")
    data.to_csv(OUT/"sensitivity.csv", index=False)
    samples = []
    for year in ("2025","2026","all"):
        part = data if year=="all" else data[data.filed.dt.year == int(year)]
        for col in ("matched","ten_control_mean","spy"):
            months = (part.net - part[col]).groupby(part.month).sum().to_numpy()
            rng = np.random.default_rng(20261214)
            lo,hi = np.quantile(rng.choice(months,(10000,len(months))).sum(axis=1), [.025,.975])
            samples.append(dict(cohort=year, benchmark=col, wins=(part.net>0).sum(),
                                net=part.net.sum(),control=part[col].sum(),excess=months.sum(),
                                low=lo,high=hi,without_top_month=months.sum()-months.max()))
    result = pd.DataFrame(samples).round(2)
    result.to_csv(OUT/"uncertainty.csv",index=False)
    print(result.to_string(index=False))


def run(data):
    px,opens,dollars,members = load("2026-12-11")
    events, signals = candidates(px,dollars,members,data)
    events.to_csv(OUT/"eligible.csv",index=False)
    signals.to_csv(OUT/"signals.csv",index=False)
    pairs = pd.concat([pd.read_csv(PAIRS/f/"trades.csv",parse_dates=["signal"]) for f in ("recent","last")])
    pairs = pairs[pairs.signal.between("2025-01-01","2026-09-30")]
    hits = pairs.merge(events, on="ticker")
    lag = px.index.get_indexer(hits.signal) - px.index.get_indexer(hits.initial)
    hits = hits[(lag>=0)&(lag<20)].drop_duplicates(["signal","ticker"])
    hits.to_csv(OUT/"overlap.csv",index=False)
    print("Eligible",len(events),"distinct issuers",events.ticker.nunique(),"overlap",len(hits),"/",len(pairs))
    ledger, summary = [], []
    for _, group in signals.groupby("rule"):
        for case, mult, delay in [("base",1,0),("double",2,0),("late",1,1)]:
            selected = schedule_trades(group,px.index,delay)
            entries, results = compare(px,opens,selected,mult,case)
            ledger.extend(entries)
            summary.extend(results)
    pd.DataFrame(ledger).to_csv(OUT/"trades.csv",index=False)
    report = pd.DataFrame(summary).round(2)
    report.to_csv(OUT/"summary.csv",index=False)
    print(report[(report.case=="base") | (report.rule=="recovery")].to_string(index=False))
    sensitivity(px, opens, ledger)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    data = filings(args.fetch)
    print("screened filings", len(data))
    run(data)
